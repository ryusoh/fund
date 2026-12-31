"""Shared pytest fixtures for Python unit tests."""

from __future__ import annotations

import json
import os
import socket
import tempfile
from pathlib import Path
from typing import Any

import pytest

_LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", ""})


def pytest_configure(config: pytest.Config) -> None:
    """Give each worker private filing caches before third-party imports at collection."""
    # Workers inherit the controller environment before running this hook themselves.
    if (
        not hasattr(config, "workerinput")
        and getattr(config.option, "dist", "no") != "no"
        and getattr(config.option, "tx", None)
        and not getattr(config.option, "collectonly", False)
    ):
        return
    root = tempfile.TemporaryDirectory(prefix="fund-pytest-")
    config.add_cleanup(root.cleanup)
    env = pytest.MonkeyPatch()
    config.add_cleanup(env.undo)
    for name in ("EDGAR_LOCAL_DATA_DIR", "FILINGS_WORKSPACE"):
        if not os.environ.get(name):
            env.setenv(name, str(Path(root.name) / name))


def _is_local_address(addr: object) -> bool:
    if isinstance(addr, (str, bytes)):
        return True
    if isinstance(addr, tuple) and len(addr) > 0:
        return str(addr[0]) in _LOCAL_HOSTS
    return False


@pytest.fixture(autouse=True)
def _block_outbound_network(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Block non-localhost outbound sockets unless test carries @pytest.mark.network."""
    if request.node.get_closest_marker("network") is not None:
        return

    orig_connect = socket.socket.connect
    orig_connect_ex = socket.socket.connect_ex
    orig_create_connection = socket.create_connection

    def _guarded_connect(self: socket.socket, address: Any) -> None:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_local_address(address):
            raise RuntimeError(f"Blocked outbound network call in unit test: {address!r}")
        orig_connect(self, address)

    def _guarded_connect_ex(self: socket.socket, address: Any) -> int:
        if self.family in (socket.AF_INET, socket.AF_INET6) and not _is_local_address(address):
            raise RuntimeError(f"Blocked outbound network call in unit test: {address!r}")
        return int(orig_connect_ex(self, address))

    def _guarded_create_connection(
        address: tuple[str | None, int], *args: Any, **kwargs: Any
    ) -> socket.socket:
        if not _is_local_address(address):
            raise RuntimeError(f"Blocked outbound network call in unit test: {address!r}")
        return orig_create_connection(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", _guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", _guarded_connect_ex)
    monkeypatch.setattr(socket, "create_connection", _guarded_create_connection)


@pytest.fixture()
def offline_treasury(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "scripts.analysis.rate_sensitivity.load_rates",
        lambda today, source: {
            "date": today.isoformat(),
            "cash": 0.04,
            "ten": 0.05,
            "twenty": 0.055,
            "source": "CSV",
        },
    )


@pytest.fixture()
def sync_sandbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, offline_treasury: None) -> Path:
    """Keep ticker sync tests on local inputs, including weekly history and filings."""
    from scripts.analysis import sync_configs

    data_dir = tmp_path / "data"
    analysis = data_dir / "analysis"
    analysis.mkdir(parents=True)
    fund = data_dir / "fund_data.json"
    holdings = data_dir / "holdings_details.json"
    fund.write_text("{}", encoding="utf-8")
    holdings.write_text(
        json.dumps({"VT": {"shares": "100.0", "average_price": "50.0"}}), encoding="utf-8"
    )
    monkeypatch.setattr(sync_configs, "FUND_FILE", fund)
    monkeypatch.setattr(sync_configs, "HOLDINGS_FILE", holdings)
    monkeypatch.setattr(sync_configs, "ANALYSIS_DIR", analysis)
    monkeypatch.setattr(sync_configs, "INDEX_FILE", analysis / "index.json")
    monkeypatch.setattr(sync_configs, "WATCHLIST_FILE", analysis / "watchlist.json")
    monkeypatch.setattr(sync_configs, "HISTORICAL_PRICES_FILE", data_dir / "prices.json")
    monkeypatch.setattr(sync_configs, "EPS_CACHE_FILE", data_dir / "eps.json")
    monkeypatch.setattr(sync_configs, "FX_FILE", data_dir / "fx_data.json")
    monkeypatch.setattr(sync_configs, "fetch_market_metadata", lambda symbol: {})
    monkeypatch.setattr(sync_configs, "fetch_xbrl_fundamentals", lambda symbol: None)
    monkeypatch.setattr(sync_configs, "fetch_insider_activity", lambda symbol: None)
    monkeypatch.setattr(sync_configs, "yf", None)
    return analysis
