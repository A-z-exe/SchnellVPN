"""Desktop DNS fix: OS-resolver lookup and address pinning.

1.7.9 rebuilt Xray's DNS from a hardcoded 1.1.1.1/8.8.8.8 list, and those
resolvers answer NXDOMAIN for some ccTLDs (.ir) while the OS resolver used by
v2rayN has the record. These tests lock in the fix: ask the OS first, pin the
resulting IPv4 in the outbound, and never pin something unsafe or something
that would break TLS name verification.
"""

from __future__ import annotations

import json
import socket
import time

from schnellvpn.core.config import build_config, build_delay_probe_config
from schnellvpn.core.netprobe import resolve_ipv4

UUID = "11111111-2222-3333-4444-555555555555"


def _json_outbound(address: str, server_name: str | None) -> str:
    tls: dict[str, str] = {}
    if server_name:
        tls["serverName"] = server_name
    return json.dumps(
        {
            "protocol": "vless",
            "settings": {
                "vnext": [
                    {
                        "address": address,
                        "port": 443,
                        "users": [{"id": UUID, "encryption": "none"}],
                    }
                ]
            },
            "streamSettings": {"network": "tcp", "security": "tls", "tlsSettings": tls},
        }
    )


def test_resolver_skips_ip_literals_and_empty_hosts(monkeypatch):
    def boom(*args, **kwargs):  # pragma: no cover - must not be called
        raise AssertionError("getaddrinfo must not run for an IP literal")

    monkeypatch.setattr(socket, "getaddrinfo", boom)
    assert resolve_ipv4("") is None
    assert resolve_ipv4("93.184.216.34") is None


def test_resolver_returns_first_ipv4(monkeypatch):
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))],
    )
    assert resolve_ipv4("colourpalette.chapjavan.ir") == "93.184.216.34"


def test_resolver_swallows_errors(monkeypatch):
    def fail(*args, **kwargs):
        raise socket.gaierror("no such host")

    monkeypatch.setattr(socket, "getaddrinfo", fail)
    assert resolve_ipv4("missing.example") is None


def test_resolver_gives_up_at_the_timeout(monkeypatch):
    def slow(*args, **kwargs):
        time.sleep(0.4)
        return []

    monkeypatch.setattr(socket, "getaddrinfo", slow)
    started = time.monotonic()
    assert resolve_ipv4("slow.example", timeout=0.05) is None
    # The daemon thread may keep sleeping, but the caller must not.
    assert time.monotonic() - started < 0.3


def test_pin_is_skipped_when_tls_has_no_server_name():
    # A JSON outbound that relies on the domain address as SNI: replacing the
    # address with an IP would make the certificate check fail.
    link = _json_outbound("example.com", server_name=None)
    config = build_config(link, resolved_address="93.184.216.34")
    assert config["outbounds"][0]["settings"]["vnext"][0]["address"] == "example.com"


def test_pin_is_applied_when_tls_keeps_a_server_name():
    link = _json_outbound("example.com", server_name="example.com")
    config = build_config(link, resolved_address="93.184.216.34")
    outbound = config["outbounds"][0]
    assert outbound["settings"]["vnext"][0]["address"] == "93.184.216.34"
    assert outbound["streamSettings"]["tlsSettings"]["serverName"] == "example.com"


def test_delay_probe_uses_the_same_safety_rules():
    link = _json_outbound("example.com", server_name="example.com")
    config, ports = build_delay_probe_config(
        [link], 22000, resolved_hosts={"example.com": "10.10.34.34"}
    )
    assert ports == [22000]
    # A private address is an ISP block page, not the node.
    assert config["outbounds"][0]["settings"]["vnext"][0]["address"] == "example.com"
