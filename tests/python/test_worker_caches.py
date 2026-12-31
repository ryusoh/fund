"""Regression coverage for filing caches shared accidentally during collection."""

import os
import runpy
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest_configure = runpy.run_path(str(Path(__file__).with_name("conftest.py")))["pytest_configure"]
_CACHE_KEYS = ("EDGAR_LOCAL_DATA_DIR", "FILINGS_WORKSPACE")


def test_workers_do_not_inherit_controller_caches(monkeypatch):
    for key in _CACHE_KEYS:
        monkeypatch.delenv(key, raising=False)
    with ExitStack() as stack:
        controller = SimpleNamespace(
            option=SimpleNamespace(dist="loadfile", tx=["popen"]), add_cleanup=stack.callback
        )
        pytest_configure(controller)
        assert all(key not in os.environ for key in _CACHE_KEYS)
        paths = []
        for _ in range(2):
            with ExitStack() as worker:
                config = SimpleNamespace(
                    option=controller.option, workerinput={}, add_cleanup=worker.callback
                )
                pytest_configure(config)
                paths.append(tuple(os.environ[key] for key in _CACHE_KEYS))
            assert all(key not in os.environ for key in _CACHE_KEYS)
        assert all(first != second for first, second in zip(*paths, strict=True))


@pytest.mark.parametrize(
    "options",
    [
        SimpleNamespace(),
        SimpleNamespace(dist="no"),
        SimpleNamespace(dist="loadfile", tx=[]),
        SimpleNamespace(dist="loadfile", tx=["popen"], collectonly=True),
    ],
)
def test_serial_cache_defaults_preserve_explicit_workspace(monkeypatch, tmp_path, options):
    monkeypatch.delenv("EDGAR_LOCAL_DATA_DIR", raising=False)
    monkeypatch.setenv("FILINGS_WORKSPACE", str(tmp_path))
    with ExitStack() as stack:
        pytest_configure(SimpleNamespace(option=options, add_cleanup=stack.callback))
        assert os.environ["EDGAR_LOCAL_DATA_DIR"]
        assert os.environ["FILINGS_WORKSPACE"] == str(tmp_path)
    assert "EDGAR_LOCAL_DATA_DIR" not in os.environ
