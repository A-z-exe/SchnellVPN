"""Resilient bootstrap DNS: DoH over IP literals plus a last-known-good cache."""

from __future__ import annotations

import json
import time
import urllib.request

from schnellvpn.core import bootstrap_dns as bd


def _write_cache(path, entries):
    path.write_text(json.dumps(entries), encoding="utf-8")


def test_valid_public_ipv4_accepts_only_global_unicast():
    assert bd.valid_public_ipv4("1.1.1.1") == "1.1.1.1"
    assert bd.valid_public_ipv4(" 8.8.8.8 ") == "8.8.8.8"
    for bad in (
        "10.10.34.34",
        "127.0.0.1",
        "192.168.1.10",
        "172.16.0.1",
        "169.254.1.1",
        "100.64.0.1",
        "0.0.0.0",
        "224.0.0.1",
        "999.1.1.1",
        "example.com",
        "",
        None,
    ):
        assert bd.valid_public_ipv4(bad) is None, bad


def test_parse_doh_answers_picks_first_global_a_record():
    payload = json.dumps(
        {
            "Status": 0,
            "Answer": [
                {"name": "node.example", "type": 5, "data": "cdn.example"},
                {"name": "cdn.example", "type": 1, "data": "10.10.34.34"},
                {"name": "cdn.example", "type": 28, "data": "2001:db8::1"},
                {"name": "cdn.example", "type": 1, "data": "45.33.32.156"},
                {"name": "cdn.example", "type": 1, "data": "93.184.216.34"},
            ],
        }
    )
    assert bd.parse_doh_answers(payload) == "45.33.32.156"
    assert bd.parse_doh_answers('{"Answer": "nope"}') is None
    assert bd.parse_doh_answers("not json") is None
    assert bd.parse_doh_answers("[]") is None


def test_ip_literal_is_not_resolved(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"

    def fail(*_args, **_kwargs):
        raise AssertionError("must not resolve an IP literal")

    monkeypatch.setattr(bd, "_doh_lookup", fail)
    monkeypatch.setattr(bd, "resolve_ipv4", fail)
    assert bd.resolve_ipv4_resilient("203.0.113.5", cache_path=cache) is None


def test_fresh_cache_answers_without_network(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"
    _write_cache(cache, {"node.example": {"ip": "45.33.32.156", "ts": time.time()}})

    def fail(*_args, **_kwargs):
        raise AssertionError("fresh cache must avoid network")

    monkeypatch.setattr(bd, "_doh_lookup", fail)
    monkeypatch.setattr(bd, "resolve_ipv4", fail)
    assert bd.resolve_ipv4_resilient("node.example", cache_path=cache) == "45.33.32.156"


def test_doh_result_is_cached_and_returned(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"
    calls = []

    def fake_doh(host, server, template, headers, timeout):
        calls.append(server)
        return "45.33.32.156" if server == "1.1.1.1" else None

    monkeypatch.setattr(bd, "_doh_lookup", fake_doh)
    monkeypatch.setattr(bd, "resolve_ipv4", lambda *_a, **_k: None)
    assert bd.resolve_ipv4_resilient("node.example", cache_path=cache) == "45.33.32.156"
    assert calls == ["1.1.1.1"]
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored["node.example"]["ip"] == "45.33.32.156"


def test_falls_back_from_doh_to_os_resolver(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"
    monkeypatch.setattr(bd, "_doh_lookup", lambda *_a, **_k: None)
    monkeypatch.setattr(bd, "resolve_ipv4", lambda host, timeout=2.0: "93.184.216.34")
    assert bd.resolve_ipv4_resilient("node.example", cache_path=cache) == "93.184.216.34"


def test_private_os_answer_is_rejected_and_stale_cache_used(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"
    old = time.time() - bd.CACHE_MAX_AGE - 60
    _write_cache(cache, {"node.example": {"ip": "45.33.32.156", "ts": old}})
    monkeypatch.setattr(bd, "_doh_lookup", lambda *_a, **_k: None)
    monkeypatch.setattr(bd, "resolve_ipv4", lambda *_a, **_k: "10.10.34.34")
    assert bd.resolve_ipv4_resilient("node.example", cache_path=cache) == "45.33.32.156"


def test_no_cache_and_no_network_returns_none(monkeypatch, tmp_path):
    cache = tmp_path / "dns.json"
    monkeypatch.setattr(bd, "_doh_lookup", lambda *_a, **_k: None)
    monkeypatch.setattr(bd, "resolve_ipv4", lambda *_a, **_k: None)
    assert bd.resolve_ipv4_resilient("node.example", cache_path=cache) is None


def test_doh_uses_ip_literal_endpoint_and_never_system_proxy(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def read(self, _limit):
            return json.dumps({"Answer": [{"type": 1, "data": "45.33.32.156"}]}).encode()

    class FakeOpener:
        def open(self, request, timeout):
            captured["url"] = request.full_url
            captured["timeout"] = timeout
            return FakeResponse()

    def fake_build_opener(*handlers):
        captured["handlers"] = handlers
        return FakeOpener()

    monkeypatch.setattr(urllib.request, "build_opener", fake_build_opener)
    ip = bd._doh_lookup(
        "node.example", "1.1.1.1", "/dns-query?name={name}&type=A",
        {"Accept": "application/dns-json"}, 2.0,
    )
    assert ip == "45.33.32.156"
    assert captured["url"].startswith("https://1.1.1.1/dns-query?name=node.example")
    assert "timeout" in captured
    proxy = [h for h in captured["handlers"] if isinstance(h, urllib.request.ProxyHandler)]
    assert proxy and proxy[0].proxies == {}
