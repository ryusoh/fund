"""Decision replay is a dated estimate. Recorded valuation history never enters its inputs."""

import json
from datetime import date, timedelta

import pytest

from scripts.analysis import decision_replay as replay

DAY = replay.START
D = str(DAY)
QUOTE = dict(
    observed="2021-05-02",
    committed="2021-05-03",
    ends=["2021-12-31", "2022-12-31"],
    analysts=5,
    first=1,
    second=2,
    prior=1,
    commit="archive",
)


def panel(**options):
    return (
        dict(symbol="ABC", quotes=[QUOTE], splits=[], eps=[], dividends={}, prices={D: 10})
        | options
    )


def test_only_open_known_vintages_and_past_multiples():
    sample = panel()
    series, rows = replay.reconstruct(sample)
    point = rows[0]
    assert point["source"] == "consensus" and point["multiple"] == 20
    assert point["terminal"] == pytest.approx(
        2 * 1.21 * 1.12 * 1.03 ** (3 - (date(2022, 12, 31) - DAY).days / 365.2425)
    )
    assert point["fair"] == round(point["terminal"] * 20 / 1.065**5, 4)
    assert series["rows"][0]["strongBuy"] < point["buy"] < point["fair"] < point["sell"]
    later = panel(
        quotes=[QUOTE, dict(QUOTE, committed=D, second=999)],
        prices={D: 10, "2021-05-07": 12, "2021-05-12": 50},
        eps=[dict(d=D, v=100)],
        dividends={"2021-05-06": 10},
    )
    update, other = replay.reconstruct(later)
    assert point == other[0]
    assert update["weeks"] == [["2021-05-07", 12]]
    assert other[1]["source"] == "filed" and other[1]["fair"] == round(
        (100 * 1.03**5 * 20 + 50) / 1.065**5, 4
    )
    ratios = [(DAY - timedelta(weeks=i), 80) for i in range(1, 13)]
    assert replay._multiple(ratios + [(DAY, 1)], DAY) == 32.5
    assert replay._multiple(ratios[1:] + [(DAY, 1)], DAY) == 20


@pytest.mark.parametrize(
    "change",
    [
        dict(ends=[D, "2022-12-31"]),
        dict(ends=["2021-12-31", "2023-12-31"]),
        dict(analysts=0),
        dict(second=-1),
        dict(observed="2021-04-27"),
        dict(committed=D),
    ],
)
def test_bad_quote_never_becomes_an_observation(change):
    assert not replay.reconstruct(panel(quotes=[QUOTE | change]))[1]


def test_bridges_and_gaps():
    assert not replay.reconstruct(panel(splits=["2021-05-03"]))[1]
    assert not replay.reconstruct(panel(quotes=[], eps=[dict(d="2019-01-01", v=1)]))[1]
    sample = panel(quotes=[dict(QUOTE, analysts=2, first=-1)])
    assert replay.reconstruct(sample)[1][0]["source"] == "thin"
    sample["eps"] = [dict(d="2020-04-05", v=1), dict(d="2021-04-05", v=1.2)]
    value = replay.reconstruct(sample)[1][0]
    assert value["source"] == "filed"
    assert value["terminal"] == pytest.approx(replay._fade(1.2, 0.2, 5))
    assert not replay.reconstruct(panel(symbol="VT"))[1]
    fund = panel(
        symbol="VT",
        dividends={"2021-02-03": 1},
        prices={str(DAY + i * replay.WEEK): 40 for i in range(13)},
    )
    assert replay.reconstruct(fund)[1][-1]["multiple"] == 40
    with pytest.raises(ValueError, match="raw closes"):
        replay.reconstruct(panel(prices={D: 0}))


@pytest.fixture
def folder(tmp_path):
    folder = tmp_path / "data/analysis"
    folder.mkdir(parents=True)
    (folder.parent / "holdings_details.json").write_text("{}")
    (folder / "watchlist.json").write_text('{"tickers":["ABC"]}')
    (tmp_path / "valuation").mkdir()
    (tmp_path / "valuation/replay_policy.json").write_text("{}")
    return folder


def history(symbol):
    return json.dumps(
        dict(
            symbol=symbol,
            priceBasis="rawClose",
            priceBasisVerified=True,
            valuationHistory=[dict(d=str(DAY + replay.WEEK))],
            daily=dict(bars=[dict(d=D, c=10)]),
        )
    )


def test_publish_is_separate_and_rejects_wrong_units(tmp_path, folder):
    recorded = folder / "ABC.history.json"
    original = history("ABC")
    recorded.write_text(original)
    input_file = tmp_path / "ABC.json"
    input_file.write_text(json.dumps(panel(prices={D: 100})))
    with pytest.raises(ValueError, match="share basis"):
        replay.publish(tmp_path, folder)
    assert not (folder / "replay").exists()
    input_file.write_text(json.dumps(panel()))
    replay.publish(tmp_path, folder)
    assert recorded.read_text() == original
    assert json.loads((folder / "replay/ABC.json").read_text()) == replay.reconstruct(panel())[0]


def test_scoped_publish_and_no_partial_batch(tmp_path, folder):
    (folder / "watchlist.json").write_text('{"tickers":["ABC","NEW.A"]}')
    (tmp_path / "NEW.A.json").write_text(json.dumps(panel(symbol="NEW.A")))
    (folder / "NEW.A.history.json").write_text(history("NEW.A"))
    with pytest.raises(ValueError, match="unregistered"):
        replay.publish(tmp_path, folder, "NEW")
    with pytest.raises(FileNotFoundError, match="ABC.history"):
        replay.publish(tmp_path, folder)
    replay.publish(tmp_path, folder, "NEW.A")
    target = folder / "replay/NEW.A.json"
    assert json.loads(target.read_text())["symbol"] == "NEW.A"
    (folder / "ABC.history.json").write_text(history("ABC"))
    (tmp_path / "ABC.json").write_text(json.dumps(panel()))
    (tmp_path / "NEW.A.json").write_text(json.dumps(panel(symbol="NEW.A", quotes=[])))
    with pytest.raises(ValueError, match="NEW.A: no replay rows"):
        replay.publish(tmp_path, folder)
    assert not (folder / "replay/ABC.json").exists()
    assert json.loads(target.read_text())["rows"]


def test_methods_and_explicit_absence(tmp_path, folder):
    (folder / "watchlist.json").write_text('{"tickers":["ABC","ETF","IPO"]}')
    (tmp_path / "valuation/replay_policy.json").write_text(
        json.dumps(
            dict(
                ABC=dict(method="annual"),
                ETF=dict(method="fund"),
                IPO=dict(unavailable="No vintages"),
            )
        )
    )
    annual = panel(quotes=[], eps=[dict(d="2020-06-01", v=1)])
    assert not replay.reconstruct(annual)[1]
    (tmp_path / "ABC.json").write_text(json.dumps(annual))
    for symbol in ("ABC", "ETF"):
        (folder / f"{symbol}.history.json").write_text(history(symbol))
    with pytest.raises(FileNotFoundError, match="ETF.json"):
        replay.publish(tmp_path, folder)
    (tmp_path / "ETF.json").write_text(json.dumps(panel(symbol="ETF", dividends={"2021-02-03": 1})))
    replay.publish(tmp_path, folder)
    for symbol, source in (("ABC", "filed"), ("ETF", "fund")):
        assert (
            json.loads((folder / f"replay/{symbol}.json").read_text())["rows"][0]["source"]
            == source
        )
    assert not (folder / "replay/IPO.json").exists()
    with pytest.raises(ValueError, match="remove unavailable"):
        replay.publish(tmp_path, folder, "IPO")
