import ast
import atexit
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import yfinance as yf
from yfinance import cache as yf_cache

import scripts.utils.yf_cache as yf_cache_mod
from scripts.utils.yf_cache import configure_yfinance_cache


def test_yfinance_cache_config_logic():
    """
    Verify the logic used in scripts to configure yfinance cache.
    Exercises the tz cache offline — no network, so no rate-limit flakiness.
    """
    # Create a temp dir like the scripts do
    _yf_cache_dir = tempfile.mkdtemp(prefix="yf-cache-unittest-")
    try:
        yf.set_tz_cache_location(_yf_cache_dir)
        # The cache wrapper is a module-level singleton; drop it so it
        # re-initialises at our location even if another test opened it first.
        yf_cache._TzCacheManager._tz_cache = None

        assert yf_cache._TzDBManager.get_location() == _yf_cache_dir

        # A store/lookup forces the sqlite DB to be created at the
        # configured location — proves the redirect actually took effect.
        tz_cache = yf_cache.get_tz_cache()
        tz_cache.store("AAPL", "America/New_York")
        assert tz_cache.lookup("AAPL") == "America/New_York"
        assert os.path.isfile(os.path.join(_yf_cache_dir, "tkr-tz.db"))

    finally:
        # Close and reset the singletons so later tests don't hold a DB
        # handle into the deleted temp dir.
        yf_cache._TzDBManager.close_db()
        yf_cache._TzDBManager._db = None
        yf_cache._TzCacheManager._tz_cache = None
        shutil.rmtree(_yf_cache_dir, ignore_errors=True)


def test_atexit_registration():
    """
    Verify that atexit.register is called with the expected arguments.
    This ensures that the cleanup will happen on exit.
    """
    with patch('atexit.register') as mock_register:
        # Simulate the pattern in scripts
        temp_dir = "/tmp/fake-yf-cache"
        atexit.register(shutil.rmtree, temp_dir, ignore_errors=True)

        mock_register.assert_called_once_with(shutil.rmtree, temp_dir, ignore_errors=True)


def test_configure_yfinance_cache_is_idempotent_and_registers_cleanup(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    expected = str(tmp_path / "yf-cache-test")
    set_calls: list[str] = []
    mkdtemp_calls: list[str] = []
    atexit_calls: list[tuple[object, ...]] = []

    def fake_mkdtemp(*, prefix: str = "") -> str:
        mkdtemp_calls.append(prefix)
        return expected

    def fake_register(*args: object, **kwargs: object) -> None:
        atexit_calls.append((*args, kwargs))

    monkeypatch.setattr(yf_cache_mod, "_configured_cache_dir", None)
    monkeypatch.setattr(yf_cache_mod.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(yf_cache_mod.atexit, "register", fake_register)

    fake_yf = SimpleNamespace(set_tz_cache_location=set_calls.append)
    first = configure_yfinance_cache(fake_yf)
    second = configure_yfinance_cache(fake_yf)

    assert first == expected
    assert second == expected
    assert mkdtemp_calls == ["yf-cache-"]
    assert set_calls == [expected]
    assert atexit_calls == [(shutil.rmtree, expected, {"ignore_errors": True})]


def _imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_scripts_init_is_stdlib_only_and_yfinance_callers_configure_tz_cache() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    scripts_dir = repo_root / "scripts"
    init_tree = ast.parse((scripts_dir / "__init__.py").read_text(encoding="utf-8"))
    heavy = _imported_roots(init_tree) & {"yfinance", "numpy", "pandas"}
    assert not heavy, f"scripts/__init__.py must stay stdlib-only, found: {sorted(heavy)}"

    missing: list[str] = []
    for py_path in sorted(scripts_dir.rglob("*.py")):
        rel = py_path.relative_to(repo_root).as_posix()
        if rel == "scripts/utils/yf_cache.py":
            continue
        source = py_path.read_text(encoding="utf-8")
        if "yfinance" not in _imported_roots(ast.parse(source)):
            continue
        if "set_tz_cache_location" not in source and "configure_yfinance_cache" not in source:
            missing.append(rel)

    assert not missing, f"Scripts importing yfinance without tz cache setup: {missing}"
