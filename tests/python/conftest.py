"""Shared pytest fixtures for Python unit tests."""

from __future__ import annotations

import socket
from typing import Any

import pytest

_LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", ""})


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
