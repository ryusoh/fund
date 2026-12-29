"""Fixed ANET research vintages and independently calculated economic controls."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.analysis import anet_model as model
from scripts.analysis import anet_pilot as pilot
from scripts.commands import financial


def test_first_filings_and_split_units(tmp_path):
    rows = model.quarters()
    assert len(rows) == 47
    assert rows[0]["shares"] == 70722000 * 16
    assert rows[27]["shares"] == 319238000 * 4
    assert rows[39]["shares"] == 1281077000
    assert rows[39]["revenue"] == 7003146000 - 5072710000
    assert rows[-1]["cash"] == 14359000000
    assert rows[-1]["revenue"] == 3657600000
    with pytest.raises(ValueError, match="future"):
        model.packet(rows[-20:], rows[-2]["filed"])
    bad = tmp_path / "bad.csv"
    bad.write_text("tamper")
    for reader in (model.quarters, pilot.market):
        with pytest.raises(ValueError):
            reader(bad)


def test_walk_forward_excludes_future_and_concurrent_settlements():
    rows = model.quarters()
    issued = pilot.forecast(rows)
    assert len(issued) == 56
    for stop in range(20, len(rows) + 1):
        assert pilot.forecast(rows[:stop]) == issued[: 2 * (stop - 19)]
    for f in issued:
        settled = pilot.resolve(rows[: f["index"] - 1], issued[: 2 * (f["index"] - 20)])
        prior = [r for r in settled if r["horizon"] == f["horizon"]]
        assert len(prior) == f["calibration"]["n"]
        assert all(r["settled"] < f["filed"] for r in prior)
    assert pilot.calibration([-2, 0, 1, 2], 0) == dict(
        n=4, shift=0.25, radius=2, probabilities=[2 / 7, 3 / 7, 2 / 7]
    )


def test_operating_cash_and_reverse():
    rows = model.quarters()
    p = model.packet(rows[-20:], rows[-1]["filed"])
    levels = model.path(model.operating(p))
    v = model.valuation(p, levels)
    assert len(v) == 8
    assert v[1]["sales"] == pytest.approx(16218789368.94)
    assert v[1]["margin"] == pytest.approx(0.45719620)
    assert v[-1]["sales"] / v[-2]["sales"] == pytest.approx(1.03)
    cash = rows[-1]["cash"]
    shares = rows[-1]["shares"]
    for before, after in zip(v[:-1], v[1:], strict=True):
        cash += after["sales"] * after["margin"] * 0.79 - (after["sales"] - before["sales"]) / 2
        assert after["cash"] == pytest.approx(cash)
        assert before["enterprise"] * 1.1 == pytest.approx(after["enterprise"] + after["flow"])
    net = v[-1]["sales"] * v[-1]["margin"] * 0.79
    assert v[-1]["value"] == pytest.approx((cash + net * 1.03 * 0.88 / 0.07) / shares)
    assert model.valuation(p, levels, 0.11)[0]["value"] < v[0]["value"]
    assert model.valuation(p, levels, roic=0.40)[0]["value"] > v[0]["value"]
    assert model.reverse(p, levels, 1e6, 0.12) is None
    for t in pilot.sensitivities(p, levels, 234.69):
        rate = t["implied"]
        alt = [
            dict(sales=v[0]["sales"] * (1 + rate) ** i, margin=row["margin"])
            for i, row in enumerate(levels, 1)
        ]
        result = model.valuation(p, alt, t["rate"] / 100, t["roic"] / 100)
        assert result[-1]["value"] == pytest.approx(234.69 * 1.12**7)
    with pytest.raises(ValueError, match="terminal"):
        model.terminal_factor(0.03, 0.03, 0.25)
    with pytest.raises(ValueError, match="terminal"):
        model.terminal_factor(0.10, 0.03, 0.02)
    with pytest.raises(ValueError, match="Financing"):
        model.valuation(p, [dict(sales=1e12, margin=0.01)] * 7)


def test_paired_outcomes_and_archived_comparison():
    r = pilot.evaluate(model.quarters(), pilot.market())
    assert len(r["scores"]) == 44
    for h, n, primary, control in (("1", 24, 1.809272, 1.564888), ("2", 20, 3.752343, 2.926126)):
        stats = r["results"][h]["all"]
        assert stats["n"] == n
        assert stats["pilot"]["mae"] == pytest.approx(primary)
        assert stats["existing"]["mae"] == pytest.approx(control)
        assert stats["calibration"]["raw"] < stats["calibration"]["corrected"]
        assert stats["calibration"]["n"] == n - 4 * int(h) - 4
    assert r["archive"]["existing"] == pytest.approx(2.63 * 1.21)
    assert r["archive"]["reported"] == 3.73
    assert r["archive"]["pilot"] == pytest.approx(3.373462)
    assert r["archive"]["close"] == 197.29
    assert r["archive"]["ray"] == pytest.approx(144.53167)
    assert r["results"]["1"]["december"]["n"] == 6
    assert r["results"]["1"]["recent"]["n"] == 12


def test_private_report_and_command(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    pilot.main()
    directory = tmp_path / "scratch/anet-pilot"
    data = json.loads((directory / "study.json").read_text())
    html = (directory / "index.html").read_text()
    assert "PILOT_DATA" not in html
    assert json.loads(html.split('type="application/json">')[1].split('</script>')[0]) == data
    assert len(data["tests"]) == 15
    parser = argparse.ArgumentParser()
    financial.add_parser(parser.add_subparsers())
    args = parser.parse_args(["anet-pilot"])
    with patch.object(financial.subprocess, "run") as run:
        args.func(args)
        assert run.call_args.args[0][-2:] == ["-m", "scripts.analysis.anet_pilot"]
        assert run.call_args.kwargs["check"]
