"""Tests for the autouse outbound network guard in tests/python/conftest.py."""

import socket

import pytest


def test_blocks_outbound_create_connection() -> None:
    with pytest.raises(RuntimeError, match="Blocked outbound network call"):
        socket.create_connection(("example.com", 80), timeout=0.01)


def test_blocks_outbound_socket_connect() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(RuntimeError, match="Blocked outbound network call"):
            sock.connect(("198.51.100.1", 80))
        with pytest.raises(RuntimeError, match="Blocked outbound network call"):
            sock.connect_ex(("198.51.100.1", 80))


def test_allows_localhost_socket() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        _, port = server.getsockname()
        with socket.create_connection(("127.0.0.1", port), timeout=1.0) as client:
            conn, _ = server.accept()
            conn.close()
            assert client.getsockname()[0] == "127.0.0.1"


@pytest.mark.network
def test_network_marker_bypasses_guard() -> None:
    assert socket.create_connection.__module__ == "socket"
