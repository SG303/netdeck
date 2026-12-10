"""Real probes against loopback. On Windows this exercises the ICMP API."""

import asyncio
import socket
import sys

import pytest

from netdeck.modules.ping import probe


def test_icmp_ipv4_loopback():
    assert probe.icmp_probe("127.0.0.1", 1.0) is not None


def test_icmp_unreachable_test_net():
    assert probe.icmp_probe("192.0.2.1", 0.5) is None


def _has_ipv6_loopback() -> bool:
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.bind(("::1", 0))
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _has_ipv6_loopback(), reason="no IPv6 loopback")
def test_icmp_ipv6_loopback():
    if sys.platform != "win32" and probe.icmp_probe("::1", 1.0) is None:
        pytest.skip("ICMPv6 not permitted for this user")
    assert probe.icmp_probe("::1", 1.0) is not None


def test_tcp_open_and_closed_port():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    try:
        assert asyncio.run(probe.tcp_probe("127.0.0.1", port, 1.0)) is not None
    finally:
        server.close()
    assert asyncio.run(probe.tcp_probe("127.0.0.1", port, 1.0)) is None
