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


def test_publish_is_separate_and_rejects_wrong_units(tmp_path):
    recorded = tmp_path / "ABC.history.json"
    original = json.dumps(
        dict(
            symbol="ABC",
            priceBasis="rawClose",
            priceBasisVerified=True,
            valuationHistory=[dict(d=D)],
            daily=dict(bars=[dict(d=D, c=10)]),
        )
    )
    recorded.write_text(original)
    input_file = tmp_path / "ABC.json"
    input_file.write_text(json.dumps(panel(prices={D: 100})))
    with pytest.raises(ValueError, match="share basis"):
        replay.publish(tmp_path, tmp_path)
    assert not (tmp_path / "replay").exists()
    input_file.write_text(json.dumps(panel()))
    replay.publish(tmp_path, tmp_path)
    assert recorded.read_text() == original
    assert json.loads((tmp_path / "replay/ABC.json").read_text()) == replay.reconstruct(panel())[0]
