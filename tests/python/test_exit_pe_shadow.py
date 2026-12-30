"""The P/E pilot isolates issuance, training, settlement and judgment."""

import json
import sys

import pytest

from scripts.analysis import exit_pe_shadow as pe


def sample(y=2012, i=0, **changes):
    p = 18 + i + (y - 2012) * 2
    r = dict(
        symbol=f"S{i}",
        year=y,
        close=f"{y}-12-14",
        end=f"{y}-09-30",
        filed=f"{y}-11-05",
        accession="x",
        macro=f"{y}-12-12",
        account=f"{y}-03-01",
        panel="cohort" if i < 32 else "reserve",
        sector="tools",
        price=2 * p,
        eps=2,
        pe=p,
        count=100,
        weekly=17 + i,
        short=11,
        normal=19 + i,
        sales=i / 100,
        epsGrowth=0.05,
        quality=0.15,
        persistence=0.1 + i / 500,
        rate=3.0,
        inflation=2.0,
    )
    return {**r, **changes}


def analyst(**changes):
    return dict(
        dict(
            symbol="S0",
            year=2012,
            h=5,
            reference=17,
            G=18,
            reconstruction=16,
            bear=10,
            bull=22,
            reason="earnings",
            challenge="premium",
        ),
        **changes,
    )


@pytest.mark.parametrize(
    "changes",
    [
        dict(close="2012-12-15"),
        dict(filed="2012-12-14"),
        dict(account=None),
        dict(macro=None),
        dict(rate=float("nan")),
        dict(account="2013-01-01"),
        dict(price=-1),
        dict(pe=3),
        dict(eps=0),
        dict(normal=300),
        dict(count=25),
        dict(panel="other"),
    ],
)
def test_rejection(changes):
    with pytest.raises(ValueError):
        pe.walk([sample(**changes)], [])


@pytest.mark.parametrize(
    "entries", [[analyst(), analyst()], [analyst(h=2)], [analyst(reference=19)], [analyst(G=0)]]
)
def test_blind(entries):
    with pytest.raises(ValueError):
        pe.walk([sample()], entries)


def test_timing():
    rows = [sample(y, i) for y in range(2012, 2020) for i in range(34)]

    def forecasts(data):
        return [r for r in pe.walk(data, []) if r["symbol"] == "S0" and r["h"] == 1]

    a = forecasts(rows)
    assert a[0]["fallback"] == "BCDEF" and a[0]["A"] == 17
    assert a[1]["training"] == 0 and a[2]["training"] == 32
    assert a[3]["training"] == 64 and a[3]["fallback"] == ""
    assert a[3]["F"] != a[3]["weekly"]
    assert a == forecasts([r for r in rows if r["panel"] == "cohort"])
    assert a[:-2] == forecasts(rows[:-34])[:-1]
    assert a[-1]["status"] == "pending"
    with pytest.raises(ValueError, match="duplicate"):
        pe.walk([*rows, rows[0]], [])


def test_gaps():
    rows = pe.walk(
        [
            sample(2012, quality=None, sales=None),
            sample(2015, lastBreak="2014-01-01"),
            sample(2017, eps=-1, pe=None),
            sample(2019, pe=500, price=1000),
        ],
        [],
    )
    assert [p["status"] for p in rows[:4]] == [
        "missing",
        "corporate action",
        "loss or zero",
        "scored",
    ]
    assert rows[3]["actual"] == 500
    assert list(rows[0]["features"]) == ["E"]


def test_cli(monkeypatch, tmp_path, capsys):
    panel = tmp_path / "panel.json"
    agents = tmp_path / "agents.json"
    panel.write_text(json.dumps([sample(), sample(2017)]))
    agents.write_text(json.dumps([analyst()]))
    monkeypatch.setattr(sys, "argv", ["run", str(panel), "--agents", str(agents)])
    pe.main()
    rows = json.loads(capsys.readouterr().out)
    assert rows[2]["G"] == 18 and rows[2]["reconstruction"] == 16 and rows[2]["actual"] == 28
    assert "G" not in rows[0]


def test_tracked_issuer_without_cohort_anchor():
    tracked = sample(panel="tracked")
    thin = sample(i=1, count=8, weekly=None)
    rows = pe.walk([tracked, thin], [analyst()])
    assert [row["h"] for row in rows] == [1, 3, 5, 7]
    assert rows[2]["G"] == 18
    assert all("E" not in row["features"] and "E" in row["fallback"] for row in rows)


@pytest.mark.parametrize("field", ["rate", "inflation"])
def test_missing_macro_before_and_after_fit(field):
    inputs = [sample(y, i) for y in range(2012, 2017) for i in range(32)]
    inputs[0][field] = None
    inputs[-1][field] = None
    rows = [r for r in pe.walk(inputs, []) if r["h"] == 1]
    assert "E" not in rows[0]["features"]
    assert rows[-1]["fallback"] == "E"
    assert rows[-1]["E"] == rows[-1]["weekly"]
    assert rows[-2]["fallback"] == ""
    assert 0 < rows[-2]["E"] < rows[-2]["weekly"] * 2.71
