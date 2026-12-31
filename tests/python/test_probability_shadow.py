"""Paired forecast, publication, settlement and historical cut-off controls."""

import json
import math
import sys
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from scripts.analysis.valuation_snapshot import digest
from scripts.diagnostics import probability_model as model
from scripts.diagnostics import probability_shadow as shadow

NOW = datetime(2026, 6, 30, 22, tzinfo=timezone.utc)


def config(symbol="ABC", now=NOW):
    return {
        "symbol": symbol,
        "meta": {"asOf": now.isoformat()},
        "market": {
            "currency": "USD",
            "price": 100,
            "eps": 5,
            "dividendYield": 2,
            "marketDataUpdatedAt": now.isoformat(),
        },
        "model": {
            "preferences": {"horizon": 4.5, "targetCagr": 0.12, "benchmark": {"value": 0.065}}
        },
        "scenarios": [
            {
                "id": case,
                "name": case,
                "macroState": "growth_" + case,
                "prob": p,
                "growth": {"epsCagr": growth},
                "valuation": {"exitPe": multiple},
            }
            for case, p, growth, multiple in [
                ("bull", 0.3, 0.12, 22),
                ("bear", 0.1, -0.05, 14),
                ("base", 0.6, 0.05, 19),
            ]
        ],
    }


def history(symbol="ABC", now=NOW):
    ends = model.dates(now.date())
    return {
        "symbol": symbol,
        "asOf": now.isoformat(),
        "priceBasis": "rawClose",
        "priceBasisVerified": True,
        "epsPointInTimeCertified": True,
        "daily": {
            "bars": [
                {"d": str(d), "c": p}
                for d, p in zip(ends, [100, 110, 99, 80, 95, 90, 93, 99, 100], strict=True)
            ]
        },
        "eps": [{"d": str(d - timedelta(days=8)), "v": 4 + i / 8} for i, d in enumerate(ends)],
    }


def publish(folder, cfg, hist):
    index = {"tickers": [{"symbol": "ABC"}]}
    manifest = {
        "index": digest(index),
        "tickers": {"ABC": {"config": digest(cfg), "history": digest(hist)}},
    }
    (folder / "snapshot").mkdir(parents=True, exist_ok=True)
    for name, value in [
        ("index", index),
        ("ABC", cfg),
        ("ABC.history", hist),
        ("snapshot/manifest", dict(**manifest, revision=digest(manifest))),
    ]:
        (folder / f"{name}.json").write_text(json.dumps(value))


def test_same_payoffs_and_separate_weights():
    cfg, hist = config(), history()
    before = deepcopy((cfg, hist))
    panel = {s: model.prepare(s, config(s), history(s), {}, NOW) for s in ("ABC", "DEF", "VT")}
    panel["ABC"] = model.prepare("ABC", cfg, hist, {}, NOW)
    row = model.forecast("ABC", panel)
    assert row["source"] == "paired EPS and P/E"
    assert row["peers"] == ["DEF"]
    assert row["ownWeight"] == pytest.approx(2 / 3)
    assert model.forecast("VT", panel)["peers"] == []
    assert row["probabilities"]["agent"] == [0.1, 0.6, 0.3]
    assert row["probabilities"]["fixed"] == [0.25, 0.55, 0.2]
    assert row["months"] == 54
    assert row["states"][1] == pytest.approx(0.95 ** (1 / 4.5) * 1.05 * 1.02 - 1)
    assert row["distribution"]["expectedWealth"] == pytest.approx(0.95 * (1.05 * 1.02) ** 4.5)
    for probs in row["probabilities"].values():
        assert min(probs) >= 0 and sum(probs) == pytest.approx(1)
    assert row["distribution"]["q10"] < row["distribution"]["q90"]
    assert row["distribution"]["pBeatTarget"] <= row["distribution"]["pBeatBenchmark"]
    assert model.forecast("ABC", panel) == row
    assert (cfg, hist) == before
    cfg["scenarios"][0]["prob"] = 0.25
    cfg["scenarios"][1]["prob"] = 0.15
    panel["ABC"] = model.prepare("ABC", cfg, hist, {}, NOW)
    redo = model.forecast("ABC", panel)
    assert redo["probabilities"]["agent"] != row["probabilities"]["agent"]
    assert redo["returns"] == row["returns"]
    assert redo["probabilities"]["shadow"] == row["probabilities"]["shadow"]


def test_unknown_families_do_not_form_a_peer_group():
    unknown = dict(source="price only", family=None)
    panel = dict(ABC=unknown, DEF=unknown, GHI=dict(unknown, family="growth"), VT=unknown)
    assert model._pool("ABC", panel) == ["DEF", "GHI"]


def test_matched_draws_and_cash():
    cfg, hist = config(), history()
    cfg["market"]["netCashPerShare"] = 50
    cfg["model"]["preferences"]["cashHaircut"] = 0.2
    cfg["scenarios"][2]["valuation"]["exitCashPerShare"] = 3
    data = model.prepare("ABC", cfg, hist, {}, NOW)
    assert data["cashShare"] == pytest.approx(3 / (95 * 1.05**4.5 + 3))
    assert np.allclose(data["earnings"] + data["revaluation"], data["moves"])
    factor, weight = model._shocks({"ABC": data}, ["ABC"], np.arange(8).reshape(-1, 1))
    moves = np.exp(data["moves"])
    assert weight == 1 and np.allclose(factor, moves / moves.mean())
    assert model.forecast("ABC", {"ABC": data})["returns"][0] > (0.03 * 1.02**4.5) ** (1 / 4.5) - 1
    price = model.prepare("ABC", cfg, dict(hist, epsPointInTimeCertified=False), {}, NOW)
    assert price["source"] == "price only"
    assert (
        model.forecast("ABC", {"ABC": price})["returns"]
        != model.forecast("ABC", {"ABC": data})["returns"]
    )
    hist["eps"][4]["v"] = -1
    assert model.prepare("ABC", cfg, hist, {}, NOW)["source"] == "price only"


def test_no_future_or_bad_data():
    cfg, h = config(), history()
    ends = model.dates(NOW.date())
    assert ends[-1] == date(2026, 5, 29)
    h["eps"].append({"d": str(ends[-1]), "v": 1e6})
    assert model._reported(h, ends)[-1] == 5
    h["eps"].append(h["eps"][0])
    with pytest.raises(ValueError, match="Ambiguous"):
        model.prepare("ABC", cfg, h, {}, NOW)
    for bad in [
        dict(history(), asOf="2030-10-01T00:00:00Z"),
        dict(history(), priceBasisVerified=False),
    ]:
        with pytest.raises(ValueError, match="Unverified"):
            model.prepare("ABC", cfg, bad, {}, NOW)
    with pytest.raises(ValueError, match="Missing quarter"):
        model.prepare("ABC", cfg, None, {}, NOW)
    with pytest.raises(ValueError, match="Flat"):
        model.prepare("ABC", cfg, None, {str(d): 1 for d in ends}, NOW)
    with pytest.raises(ValueError, match="adjusted"):
        model.prepare("XX", config("XX"), None, {}, NOW)
    cfg["scenarios"][0]["valuation"]["exitPe"] = 1
    with pytest.raises(ValueError, match="Unordered"):
        model.prepare("ABC", cfg, history(), {}, NOW)
    with pytest.raises(ValueError, match="future config"):
        model.prepare("ABC", cfg, history(), {}, NOW - timedelta(days=1))


def test_held_and_retired_stay_visible():
    retired = config("OLD")
    for s in retired["scenarios"]:
        s["name"] = "RETIRED"
    held = dict(config("STOP"), refresh={"eventHold": True})
    plan = shadow._build(
        {"OLD": retired, "STOP": held, "ABC": config()}, {"ABC": history()}, {}, NOW, "id"
    )
    assert plan["excluded"] == {"OLD": "Retired scenarios", "STOP": "Event hold"}
    assert list(plan["rows"]) == ["ABC"]
    assert plan["rows"]["ABC"]["peers"] == []
    assert plan["rows"]["ABC"]["start"] == "2026-07-01"


def test_classification_and_analytic_scores():
    edges = [-0.05, 0.1]
    assert model._mass(np.array([-0.2, -0.05, 0.1, 0.2]), edges) == [0.25, 0.5, 0.25]
    row = {
        "boundaries": edges,
        "states": [-0.2, 0, 0.2],
        "probabilities": {"agent": [0.25, 0.5, 0.25]},
        "returns": [-0.2, 0, 0, 0.2],
        "distribution": {"pLoss": 0.25},
    }
    for realized in [-1, -0.05, 0, 0.1, 0.5]:
        result = model.score(row, realized)
        assert result["continuous"]["crps"] == pytest.approx(result["scores"]["agent"]["crps"])
        if realized in edges:
            assert result["outcome"] == "base"
    loss = model.score(row, -1)["scores"]["agent"]
    assert loss["brier"] == pytest.approx(0.75**2 + 0.5**2 + 0.25**2)
    assert loss["lossBrier"] == 0.75**2


def test_sealed_plans_exact_sessions_and_missing_outcomes(tmp_path):
    folder, state = tmp_path / "publication", tmp_path / "state"
    publish(folder, config(), history())
    before = {p: p.read_bytes() for p in folder.rglob("*.json")}

    def forbidden(*args):
        pytest.fail("Premature or duplicate download")

    report = shadow.run(folder, state, lambda: NOW, forbidden)
    assert report["researchOnly"] and report["summary"]["54"]["pending"] == 1
    assert before == {p: p.read_bytes() for p in folder.rglob("*.json")}
    row = report["plans"][0]["rows"]["ABC"]
    assert "returns" not in row
    assert shadow._read(state / "plans/2026-06.json")["snapshot"]["rows"]["ABC"]["returns"]
    publish(folder, dict(config(), refresh={"eventHold": True}), history())
    assert shadow.run(folder, state, lambda: NOW, forbidden)["plans"] == report["plans"]
    end = datetime.fromisoformat(row["end"]).replace(tzinfo=timezone.utc)
    assert shadow.run(folder, state, lambda: end, forbidden)["summary"]["54"]["pending"] == 1
    future = end + timedelta(days=1)
    gap = shadow.run(
        folder, state, lambda: future, lambda s, a, b: {a: 10, b - timedelta(days=1): 9}
    )
    assert gap["summary"]["54"]["gaps"] == 1
    assert gap["summary"]["54"]["disjointMean"] is None
    settled = shadow.run(folder, state, lambda: future, lambda s, a, b: {a: 10, b: 0})
    assert settled["summary"]["54"]["scored"] == 1
    assert settled["plans"][0]["rows"]["ABC"]["realized"] == -1
    assert shadow.run(folder, state, lambda: future, forbidden) == settled
    score = next((state / "scores").glob("*.json"))
    bad = json.loads(score.read_text())
    bad["snapshot"]["symbol"] = "OTHER"
    score.write_text(json.dumps(bad))
    assert shadow.run(folder, state, lambda: future, forbidden)["summary"]["54"]["gaps"] == 1
    with pytest.raises(ValueError, match="registration"):
        shadow.run(folder, state, lambda: NOW - timedelta(days=1), forbidden)


def test_snapshot_guards_and_time(tmp_path):
    publish(tmp_path, config(), history())
    (tmp_path / "ABC.json").write_text("{}")
    with pytest.raises(ValueError, match="Unpublished"):
        shadow._publication(tmp_path)
    (tmp_path / "index.json").write_text("{}")
    with pytest.raises(ValueError, match="index"):
        shadow._publication(tmp_path)
    with pytest.raises(ValueError, match="duplicate"):
        shadow._symbols({"tickers": [{"symbol": "A"}] * 2})
    publish(tmp_path, config(), history())
    moments = iter([NOW, NOW + timedelta(days=1)])
    with pytest.raises(ValueError, match="day changed"):
        shadow.run(tmp_path, tmp_path / "state", lambda: next(moments))


def test_replay_point_in_time_and_disjoint_windows(monkeypatch):
    epoch = int(NOW.timestamp())
    providers = {str(d): 100 + i**2 for i, d in enumerate(model.dates(NOW.date()))}
    outcomes = {"2026-07-01": 100, "2026-10-01": 110}

    def git(*args):
        if args[0] == "log":
            return f"next {epoch+86400*150}\nold {epoch}\nolder {epoch-60}"
        if args[0] == "ls-tree":
            return "ABC.json"
        return json.dumps(
            {
                "old:data/analysis/index.json": {"tickers": [{"symbol": "ABC"}]},
                "old:data/analysis/ABC.json": config(),
                "old:data/historical_prices.json": {"ABC": providers},
                "HEAD:data/historical_prices.json": {"ABC": outcomes},
            }[args[1]]
        )

    monkeypatch.setattr(shadow, "_git", git)
    today = date(2026, 10, 2)
    report = shadow.replay(today)
    assert report["reconstructed"]["summary"]["54"]["pending"] == 1
    proxy = report["threeMonthProxy"]["origins"][0]
    row = proxy["rows"]["ABC"]
    assert row["realized"] == pytest.approx(1.1**4 - 1)
    assert row["source"] == "archived adjusted" and row["months"] == 54 and row["scoredMonths"] == 3
    assert proxy["origin"] == "old" and proxy["proxy"]
    outcomes["2026-10-01"] = 50
    again = shadow.replay(today)["threeMonthProxy"]["origins"][0]["rows"]["ABC"]
    assert again["probabilities"] == row["probabilities"] and again["outcome"] == "bear"
    overlap = deepcopy(proxy)
    overlap["rows"]["ABC"]["start"] = "2026-08-03"
    summary = shadow._summary([overlap, proxy])["3"]
    assert summary["laterStarts"][0]["start"] == "2026-08-03"
    assert summary["scored"] == 2 and len(summary["disjoint"]) == 1
    assert math.isclose(summary["disjointMean"]["agent"]["brier"], row["scores"]["agent"]["brier"])


def test_holiday_shared_entry_counts_first_forecast_per_issuer():
    first = dict(
        start="2027-01-04",
        end="2032-01-05",
        scoredMonths=60,
        status="scored",
        scores={"agent": {"brier": 0.2}},
        continuous={"crps": 0.5},
    )
    later = dict(first, scores={"agent": {"brier": 0.8}})
    december = {"asOf": "2026-12-31", "rows": {"ABC": first}}
    january = {"asOf": "2027-01-01", "rows": {"ABC": later, "DEF": later}}
    report = shadow._summary([january, december])["60"]
    assert report["scored"] == report["disjoint"][0]["count"] == 2
    assert report["disjointMean"]["agent"]["brier"] == 0.5
    assert report["byIssuer"]["ABC"]["agent"]["brier"] == 0.2
    assert january["rows"]["ABC"] == later


@pytest.mark.parametrize("args", [[], ["--replay"]])
def test_private_cli(args, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(shadow, "STATE", tmp_path)
    monkeypatch.setattr(shadow, "run", lambda *args, **kwargs: {"researchOnly": True})
    monkeypatch.setattr(shadow, "replay", lambda today: {"researchOnly": True})
    monkeypatch.setattr(sys, "argv", ["shadow", *args])
    shadow.main()
    result = json.loads(capsys.readouterr().out)
    assert result["researchOnly"]
    assert ("priceBenchmarks" in result) == (not args)
    if args:
        assert "volatilityTail" not in result
    else:
        assert set(result["volatilityTail"]) == {"60", "72", "84"}


def test_price_controls_change_only_mean_wealth():
    panel = {s: model.prepare(s, config(s), history(s), {}, NOW) for s in ("ABC", "DEF", "VT")}
    panel["DEF"]["source"] = "price only"
    panel["DEF"]["family"] = "other"
    result = model.price_forecast("ABC", panel)
    assert result["peers"] == ["DEF"] and result["ownWeight"] == pytest.approx(2 / 3)
    assert model.price_forecast("VT", panel)["peers"] == []
    assert result["months"] == 54
    assert result["meanWealthRatio"] == pytest.approx(1, abs=0.025)
    a, b = result["benchmarks"].values()
    assert a["annualRate"] == 0.065 and b["annualRate"] == 0.12
    for case in (a, b):
        assert case["expectedWealth"] == pytest.approx((1 + case["annualRate"]) ** 4.5)
    for field in ("q10", "median", "q90"):
        assert (1 + b[field]) / (1 + a[field]) == pytest.approx(1.12 / 1.065)
    assert b["pLoss"] <= a["pLoss"]
    for row in panel.values():
        row.update(
            states=[-0.5, 0.5, 2.0],
            cashShare=0.8,
            dividend=0.12,
            agent=[0, 0, 1],
            earnings=row["moves"] * 5,
        )
    assert model.price_forecast("ABC", panel) == result


def test_common_price_paths_and_frozen_settlement(tmp_path, monkeypatch):
    folder = tmp_path / "data/analysis"
    publish(folder, config(), history())
    state = tmp_path / "shadow" / model.PRICE_VERSION

    def forbidden(*args):
        pytest.fail("Unexpected quote request")

    def execute(day, provider=forbidden):
        return shadow.run(folder, state, lambda: day, provider, price_only=True)

    report = execute(NOW)
    item = report["plans"][0]["rows"]["ABC"]
    assert item["status"] == "pending" and "priceFactors" not in item
    path = state / "plans/2026-06.json"
    snapshot = path.read_bytes()
    frozen = shadow._read(path)["snapshot"]
    assert frozen["version"] == model.PRICE_VERSION
    draws = np.array(frozen["rows"]["ABC"]["priceFactors"])
    q = np.random.default_rng(model.SEED).integers(8, size=(18, model.PATHS))
    changes = np.diff(np.log([b["c"] for b in history()["daily"]["bars"]]))
    expected = np.sort(np.prod(np.exp(changes[q]) / np.exp(changes).mean(), axis=0) ** (1 / 4.5))
    assert np.allclose(draws, expected)
    with pytest.raises(ValueError, match="registration"):
        shadow.run(folder, state, lambda: NOW, forbidden)
    monkeypatch.setattr(model, "PRICE_RATES", {"different": 0.8})
    future = NOW.replace(year=2032)
    publish(folder, dict(config(), refresh={"eventHold": True}), history())
    assert execute(future, lambda *_: {})["summary"]["54"]["gaps"] == 1
    settled = execute(future, lambda s, a, b: {a: 100, b: 0})
    assert settled == execute(future)
    assert snapshot == path.read_bytes()
    scores = settled["summary"]["54"]["disjointMean"]
    assert set(scores) == {"price065", "price12"}
    for k, rate in (("price065", 0.065), ("price12", 0.12)):
        xs = draws * (1 + rate) - 1
        loss = float(np.mean(xs < 0))
        assert scores[k]["lossBrier"] == pytest.approx((1 - loss) ** 2)
        assert scores[k]["loss"] == 1 and scores[k]["coverage"] == 0
        # At a total loss, empirical CRPS equals the mean minimum of two gross draws.
        weights = 2 * (len(xs) - np.arange(len(xs))) - 1
        assert scores[k]["crps"] == pytest.approx(float((weights @ (xs + 1)) / len(xs) ** 2))
        assert scores[k]["intervalScore"] == pytest.approx(
            xs[9000] - xs[1000] + 10 * (1 + xs[1000])
        )


@pytest.mark.parametrize("months", [60, 72, 84])
def test_tail_by_volatility_uses_matched_controls_and_preserves_wealth(months):
    panel = {}
    for s, scale in [("ABC", 0.5), ("DEF", 1), ("GHI", 2)]:
        panel[s] = model.prepare(s, config(s), history(s), {}, NOW)
        panel[s]["moves"] *= scale
    for group, s in enumerate(panel, 1):
        row = model.price_forecast(s, panel, tail_months=months)
        native = model.price_forecast(s, {**panel, s: dict(panel[s], months=months)})
        assert row["priceFactors"] == native["priceFactors"]
        assert row["months"] == months and panel[s]["months"] == 54
        meta = row["calibration"]
        assert meta["configuredMonths"] == 54 and meta["tercile"] == group
        stretch = model.TAIL_SCALES[months][group - 1]
        assert meta["scale"] == stretch
        for key, control in native["benchmarks"].items():
            assert row["benchmarks"][key].items() >= control.items()
        x = 1.12 * np.array(row["priceFactors"])
        y = np.array(row["tailGross"])
        assert np.all(np.diff(y) >= 0)
        assert np.array_equal(y[2500:7500], x[2500:7500])
        assert y[1000] == pytest.approx(x[2500] * (x[1000] / x[2500]) ** stretch)
        assert y[0] / x[0] == pytest.approx(y[1000] / x[1000])
        assert (y ** (months / 12)).mean() == pytest.approx((x ** (months / 12)).mean(), rel=1e-12)
        if stretch == 1:
            assert np.array_equal(y, x)
        else:
            assert y[1000] < x[1000] and y[-1] > x[-1]
    panel["ABC"]["moves"] = panel["DEF"]["moves"]
    tied = model.price_forecast("DEF", panel, tail_months=months)
    assert tied["calibration"]["rank"] == 1.5 and tied["calibration"]["tercile"] == 2


def test_tail_cutoff_horizon_and_degenerate_upside():
    with pytest.raises(ValueError, match="dispersion"):
        model._stretch(np.minimum(np.arange(1.0, 41.0), 25.0), 5, 2)
    with pytest.raises(ValueError, match="prospective"):
        shadow._build({}, {}, {}, NOW, "old", tail_months=60)
    with pytest.raises(ValueError, match="horizon"):
        shadow._build({}, {}, {}, NOW, "old", tail_months=48)


def test_tail_registration_scores_frozen_draws_together(tmp_path, monkeypatch):
    now = NOW.replace(month=12, day=31)
    folder, state = tmp_path / "publication", tmp_path / "study"
    publish(folder, config(now=now), history(now=now))

    def execute(day, provider=None):
        return shadow.run(folder, state, lambda: day, provider, tail_months=60)

    report = execute(now)
    item = report["plans"][0]["rows"]["ABC"]
    assert (
        item["status"] == "pending"
        and item["start"] == "2027-01-04"
        and item["end"] == "2032-01-05"
    )
    assert item["scoredMonths"] == 60 and "tailGross" not in item and "priceFactors" not in item
    assert set(item["benchmarks"]) == {"price065", "price12", "volTail"}
    plan = state / "plans/2026-12.json"
    original = plan.read_bytes()
    frozen = json.loads(original)["snapshot"]["rows"]["ABC"]
    assert execute(now) == report
    with pytest.raises(ValueError, match="registration"):
        shadow.run(folder, state, lambda: now, tail_months=84)
    publish(folder, dict(config(), refresh={"eventHold": True}), history(now=now))
    future = now.replace(year=2032)
    monkeypatch.setattr(model, "TAIL_SCALES", {60: (1, 1, 1)})
    monkeypatch.setattr(model, "PRICE_RATES", {"price12": 0.9})
    assert execute(future, lambda s, a, b: {a: 100})["summary"]["60"]["gaps"] == 1
    calls = []

    def quote(s, a, b):
        calls.append((s, str(a), str(b)))
        return {a: 100, b: 0}

    settled = execute(future, quote)
    assert calls == [("ABC", item["start"], item["end"])]
    assert settled == execute(future) and plan.read_bytes() == original
    scores = settled["summary"]["60"]["disjointMean"]
    for key, case in item["benchmarks"].items():
        gross = (
            np.array(frozen["tailGross"])
            if key == "volTail"
            else np.array(frozen["priceFactors"]) * (1 + case["annualRate"])
        )
        n = len(gross)
        weights = 2 * (n - np.arange(n)) - 1
        score = scores[key]
        assert score["crps"] == pytest.approx(float(weights @ gross) / n**2)
        assert score["breach"] == score["severe"] == 1
        assert score["pin10"] == pytest.approx(0.9 * gross[n // 10])
        assert score["pSevere"] == pytest.approx(np.mean(gross <= 0.2**0.2))
        assert score["severeBrier"] == pytest.approx((1 - score["pSevere"]) ** 2)
        assert score["lossBrier"] == pytest.approx((1 - np.mean(gross < 1)) ** 2)
