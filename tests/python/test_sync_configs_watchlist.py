"""Tests for watchlist support in sync_configs.py.

Watchlist symbols (data/analysis/watchlist.json) are tracked in the analysis
lab without a current position: their configs are normalized and indexed like
holdings but exempt from orphan-config deletion.
"""

import json

import pytest

from scripts.analysis import sync_configs
from scripts.analysis.sync_configs import load_watchlist, main


class TestLoadWatchlist:
    def test_missing_file_returns_empty(self, tmp_path):
        assert load_watchlist(tmp_path / "watchlist.json") == []

    def test_parses_and_normalizes_symbols(self, tmp_path):
        path = tmp_path / "watchlist.json"
        path.write_text(json.dumps({"tickers": ["aehr", " ANET ", ""]}), encoding="utf-8")
        assert load_watchlist(path) == ["AEHR", "ANET"]

    def test_missing_tickers_key_returns_empty(self, tmp_path):
        path = tmp_path / "watchlist.json"
        path.write_text("{}", encoding="utf-8")
        assert load_watchlist(path) == []


class TestMainWatchlistIntegration:
    def test_watchlist_config_survives_and_is_indexed(self, sync_sandbox):
        (sync_sandbox / "watchlist.json").write_text(
            json.dumps({"tickers": ["AEHR"]}), encoding="utf-8"
        )
        main()
        config = json.loads((sync_sandbox / "AEHR.json").read_text(encoding="utf-8"))
        assert config["symbol"] == "AEHR"
        index = json.loads((sync_sandbox / "index.json").read_text(encoding="utf-8"))
        assert [t["symbol"] for t in index["tickers"]] == ["AEHR", "VT"]

    def test_orphan_config_deleted_but_watchlist_kept(self, sync_sandbox):
        (sync_sandbox / "watchlist.json").write_text(
            json.dumps({"tickers": ["AEHR"]}), encoding="utf-8"
        )
        (sync_sandbox / "AEHR.json").write_text(json.dumps({"symbol": "AEHR"}), encoding="utf-8")
        (sync_sandbox / "ORPHAN.json").write_text(
            json.dumps({"symbol": "ORPHAN"}), encoding="utf-8"
        )
        main()
        assert (sync_sandbox / "AEHR.json").exists()
        assert not (sync_sandbox / "ORPHAN.json").exists()

    def test_watchlist_history_uses_local_inputs(self, sync_sandbox):
        (sync_sandbox / "watchlist.json").write_text('{"tickers": ["AEHR"]}', encoding="utf-8")
        (sync_sandbox.parent / "prices.json").write_text(
            '{"AEHR": {"2026-01-02": 12.5}}', encoding="utf-8"
        )
        (sync_sandbox.parent / "eps.json").write_text(
            '{"AEHR": {"points": {"2026-01-02": 0.75}}}', encoding="utf-8"
        )
        main()
        history = json.loads((sync_sandbox / "AEHR.history.json").read_text(encoding="utf-8"))
        assert history["prices"] == [{"d": "2026-01-02", "c": 12.5}]
        assert history["eps"] == [{"d": "2026-01-02", "v": 0.75}]
        assert history["epsPointInTimeCertified"] is False

    def test_no_watchlist_file_behaves_as_before(self, sync_sandbox):
        (sync_sandbox / "ORPHAN.json").write_text(
            json.dumps({"symbol": "ORPHAN"}), encoding="utf-8"
        )
        main()
        assert not (sync_sandbox / "ORPHAN.json").exists()
        index = json.loads((sync_sandbox / "index.json").read_text(encoding="utf-8"))
        assert [t["symbol"] for t in index["tickers"]] == ["VT"]

    def test_event_flags_file_kept_by_orphan_cleanup(self, sync_sandbox):
        # WO-5c Lab surface reads this artifact; without the exemption the
        # nightly sync deletes it as an "orphan config".
        (sync_sandbox / "event_flags.json").write_text(
            json.dumps({"generatedAt": "2026-10-23T00:00:00+00:00", "flags": []}),
            encoding="utf-8",
        )
        main()
        assert (sync_sandbox / "event_flags.json").exists()

    def test_risk_policy_and_alerts_kept_by_orphan_cleanup(self, sync_sandbox):
        (sync_sandbox / "risk_policy.json").write_text(
            json.dumps({"schemaVersion": "1.0.0"}),
            encoding="utf-8",
        )
        (sync_sandbox / "alerts.json").write_text(
            json.dumps({"alerts": []}),
            encoding="utf-8",
        )
        (sync_sandbox / "screener_universe.json").write_text(
            json.dumps({"schemaVersion": "1.0.0", "buckets": {}}),
            encoding="utf-8",
        )
        (sync_sandbox / "screener_public.json").write_text(
            json.dumps({"schemaVersion": "1.0.0", "candidates": []}),
            encoding="utf-8",
        )
        main()
        assert (sync_sandbox / "risk_policy.json").exists()
        assert (sync_sandbox / "alerts.json").exists()
        assert (sync_sandbox / "screener_universe.json").exists()
        assert (sync_sandbox / "screener_public.json").exists()

    @pytest.mark.usefixtures("sync_sandbox")
    def test_build_ticker_history_with_pit_xbrl_eps_and_apply(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            sync_configs,
            "_load_legacy_weekly_prices",
            lambda _sym: [
                {"d": "2025-02-24", "c": 100.0},
                {"d": "2025-03-10", "c": 110.0},
                {"d": "2025-04-14", "c": 120.0},
                {"d": "2025-05-05", "c": 108.0},
            ],
        )
        pit_eps = [
            {"d": "2025-02-20", "v": 5.0},
            {"d": "2025-05-02", "v": 5.4},
        ]
        hist = sync_configs.build_ticker_history("NVDA", ticker=object(), xbrl_eps=pit_eps)
        assert hist["epsPointInTimeCertified"] is True
        assert hist["eps"] == [{"d": "2025-02-20", "v": 5.0}, {"d": "2025-05-02", "v": 5.4}]

        hist_fallback = sync_configs.build_ticker_history("NVDA", ticker=object(), xbrl_eps=None)
        assert hist_fallback["epsPointInTimeCertified"] is False

        market: dict = {}
        changed = sync_configs._apply_xbrl_fundamentals(
            market,
            hist["prices"],
            {
                "pitEps": pit_eps,
                "fcfPerShare": 4.25,
                "sbcAdjustedFcfPerShare": 3.8,
                "fcfConversion": 0.92,
                "netShareChange3y": -0.015,
                "fundamentalStability": {"revenue": 91.2, "netIncome": 87.5, "fcf": 85.0},
            },
        )
        assert changed is True
        assert market["fcfPerShare"] == 4.25
        assert market["historicalMultiples"]["sampleCount"] == 4

        cleared = sync_configs._apply_xbrl_fundamentals(
            market,
            hist["prices"],
            {
                "fcfPerShare": None,
                "sbcAdjustedFcfPerShare": None,
                "fcfConversion": None,
            },
        )
        assert cleared is True
        assert "fcfPerShare" not in market
        assert "sbcAdjustedFcfPerShare" not in market
        assert "fcfConversion" not in market

        adr_market: dict = {
            "marketCap": 1000.0,
            "price": 10.0,  # 100 traded ADSs
            "fcfPerShare": 2.5,
            "sbcAdjustedFcfPerShare": 2.0,
        }
        adr_changed = sync_configs._apply_xbrl_fundamentals(
            adr_market,
            hist["prices"],
            {
                "ttmShares": 400.0,  # 4:1 ordinary shares vs ADSs
                "fcfPerShare": 2.5,
                "sbcAdjustedFcfPerShare": 2.0,
                "fcfConversion": 0.95,
            },
        )
        assert adr_changed is True
        assert "fcfPerShare" not in adr_market
        assert "sbcAdjustedFcfPerShare" not in adr_market
        assert adr_market["fcfConversion"] == 0.95

    def test_main_merges_insider_activity_fail_open(self, sync_sandbox, monkeypatch):
        (sync_sandbox / "watchlist.json").write_text(
            json.dumps({"tickers": ["AEHR"]}), encoding="utf-8"
        )
        sample_insider = {
            "asOf": "2026-12-14",
            "buys90d": 2,
            "sells90d": 0,
            "netShares90d": 5000.0,
            "clusterBuys90d": 2,
            "clusterBuySignal": True,
            "buys365d": 2,
            "sells365d": 0,
            "netShares365d": 5000.0,
        }
        monkeypatch.setattr(
            sync_configs,
            "fetch_insider_activity",
            lambda sym: sample_insider if sym == "AEHR" else None,
        )
        main()
        aehr_cfg = json.loads((sync_sandbox / "AEHR.json").read_text(encoding="utf-8"))
        vt_cfg = json.loads((sync_sandbox / "VT.json").read_text(encoding="utf-8"))
        assert aehr_cfg["market"]["insiderActivity"] == sample_insider
        assert "insiderActivity" not in vt_cfg["market"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
