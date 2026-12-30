"""Synthetics for the joint EPS and multiple experiment."""

import json
import sys

import pytest

from scripts.analysis import joint_shadow as model


def sample(symbol="test", year=2020, **changes):
    return dict(
        dict(
            symbol=symbol,
            id=symbol,
            close=f"{year}-12-14",
            form="10-Q",
            accession="source",
            end=f"{year}-09-30",
            filed=f"{year}-11-04",
            panel="cohort",
            account=f"{year}-03-01",
            eps=2.0,
            price=60.0,
            weekly=20.0,
            count=52,
            sector="a",
            sales=0.1,
            quality=0.2,
            epsGrowth=None,
            lastBreak="",
            previousEnd="2019-12-31",
            previousFiling="2020-03-01",
            quote="2020-12-09",
            fy1="2020-12-31",
            fy2="2021-12-31",
            n=5,
            e1=2,
            e2=4,
            annual0=1,
            provider0=2,
            h=5,
        ),
        **changes,
    )


def peers(n):
    rows = []
    for i in range(n):
        rows.extend([sample(str(i), 2014), sample(str(i), 2018, eps=2 * (1 + i % 3), price=40.0)])
    return rows


@pytest.mark.parametrize(
    "changes",
    [
        dict(accession=""),
        dict(filed="2020-12-14"),
        dict(price=-1),
        dict(lastBreak="2020-10-01"),
        dict(weekly=1),
        dict(count=25),
        dict(account=None),
        dict(eps=0),
        dict(quote="2020-11-30"),
        dict(fy2="2021-06-30"),
        dict(h=6),
        dict(fy1="2023-01-01", fy2="2024-01-01", previousEnd="2022-01-01"),
        dict(provider0=0),
        dict(sales=float("nan")),
        dict(e1=-1),
    ],
)
def test_bad_issue(changes):
    with pytest.raises(ValueError):
        model.forecast(sample(**changes), {})


def test_basis_and_fallback():
    z = model.forecast(sample(), model.history(peers(19)))
    assert z["anchor"] == pytest.approx(2 * 1.3**3)
    assert z["fallback"] and z["paired"] == z["weekly"] == z["independent"]
    assert z["spot"] == pytest.approx(z["weekly"] * 1.5)
    assert "jointBand" not in z
    assert model.forecast(sample(h=2), {})["anchor"] == 2
    assert model.forecast(sample(e1=8), {})["anchor"] == pytest.approx(2 * 0.85**3)


def test_dependence_and_units():
    rows = peers(30)
    a = model.forecast(sample(), model.history(rows))
    # Peer terminal prices are identical while their earnings and multiples move inversely.
    assert not a["fallback"]
    assert a["jointBand"] == pytest.approx([a["paired"]] * 3)
    assert a["independentBand"][0] < a["paired"] < a["independentBand"][2]
    # A slope of -1 offsets the gap from the peers' median twofold EPS growth.
    assert a["response"] == pytest.approx(2 * 2 * 20)
    capped = model.forecast(sample(e2=12), model.history(rows))
    assert capped["response"] == pytest.approx(capped["weekly"] * 0.5)
    b = model.forecast(sample(eps=1, price=30, annual0=0.5), model.history(rows))
    for k in ("paired", "independent", "weekly", "spot", "mix", "response", "peOnly", "epsOnly"):
        assert a[k] == pytest.approx(2 * b[k])


def test_library_isolation():
    rows = peers(44)
    a = model.forecast(sample(), model.history(rows))
    assert len(a["peers"]) == 40
    for symbol in ("test", "same", "loss", "broken"):
        rows.append(sample(symbol, 2016 if symbol == "same" else 2014))
    rows.extend(
        [
            sample("test", 2018),
            sample("same", 2020),
            sample("loss", 2018, eps=-1),
            sample("broken", 2018, lastBreak="2017-05-04"),
            sample("0", 2015),
            sample("0", 2019),
        ]
    )
    b = model.forecast(sample(), model.history(rows[::-1]))
    assert a == b
    assert len({p[0] for p in b["peers"]}) == 40
    with pytest.raises(ValueError):
        model.history([sample(panel="reserve")])
    with pytest.raises(ValueError):
        model.history([sample(), sample()])
    assert model._slope([1.0, 1.0], [2.0, 4.0]) == 0.0


def test_cli(monkeypatch, tmp_path, capsys):
    lib = tmp_path / "library.json"
    cases = tmp_path / "cases.json"
    lib.write_text(json.dumps(peers(20)))
    cases.write_text(json.dumps([sample()]))
    monkeypatch.setattr(sys, "argv", ["run", str(lib), str(cases)])
    model.main()
    assert len(json.loads(capsys.readouterr().out)[0]["peers"]) == 20
    cases.write_text(json.dumps([sample(), sample()]))
    with pytest.raises(ValueError, match="duplicate"):
        model.main()


def test_calendar_distance_to_fiscal_target():
    rows = peers(20)
    rows.extend(sample(str(i), 2013) for i in range(20))
    library = model.history(rows)
    rows.extend(sample(str(i), year) for year in (2015, 2016, 2017) for i in range(20))
    for h in model.HORIZONS:
        # December 2020 to FY2 ending December 2021 is one annual interval.
        r = sample(h=h)
        selected = model.forecast(r, model.history(rows))["peers"]
        assert len(selected) == 20
        assert all(int(b[:4]) - int(a[:4]) == h - 1 for _, a, b in selected)
    # A February year end can be almost two years from the April signal.
    later = sample(
        close="2020-04-14",
        quote="2020-04-10",
        end="2019-12-31",
        filed="2020-03-01",
        previousEnd="2020-02-29",
        previousFiling="2020-04-01",
        fy1="2021-02-28",
        fy2="2022-02-28",
    )
    assert model.forecast(later, library)["peers"][0][1] == "2013-12-14"
