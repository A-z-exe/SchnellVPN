"""National-network mode: heavy traffic probes and setting invariants."""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from schnellvpn.core import netprobe


def test_probe_heavy_requires_two_real_body_downloads(monkeypatch):
    calls: list[tuple[str, int]] = []

    def fake_get(url, socks_port, timeout, min_body_bytes=0):
        calls.append((url, min_body_bytes))
        if len(calls) == 1:
            return None
        return 42

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake_get)
    latency = netprobe.probe_heavy(10808, timeout_ms=5000)
    assert latency == 42
    # One endpoint failed, so two more were needed to reach two successes.
    assert len(calls) == 3
    assert all(min_bytes == netprobe.HEAVY_MIN_BYTES for _, min_bytes in calls)


def test_probe_heavy_fails_with_only_one_success(monkeypatch):
    calls = {"n": 0}

    def fake_get(url, socks_port, timeout, min_body_bytes=0):
        calls["n"] += 1
        return 25 if calls["n"] == 1 else None

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake_get)
    assert netprobe.probe_heavy(10808, timeout_ms=5000) is None
    assert calls["n"] == len(netprobe.HEAVY_ENDPOINTS)


def test_http_get_heavy_rejects_small_body():
    import socket
    import threading

    class FakeSocks:
        def __init__(self):
            self._sock = socket.socket()
            self._sock.bind(("127.0.0.1", 0))
            self._sock.listen(1)
            self._sock.settimeout(2)
            self.port = self._sock.getsockname()[1]
            self._thread = threading.Thread(target=self._run, daemon=True)

        def _run(self):
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            with conn:
                conn.recv(1024)
                conn.sendall(b"\x05\x00")
                conn.recv(1024)
                # CONNECT reply: success, IPv4 0.0.0.0:0
                conn.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
                conn.recv(4096)
                conn.sendall(
                    b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n" + b"x" * 100
                )

    fake = FakeSocks()
    fake._thread.start()
    try:
        latency = netprobe._http_get_through_socks(
            "http://example.test/", fake.port, 2.0, min_body_bytes=8192
        )
        assert latency is None
    finally:
        fake._sock.close()
        fake._thread.join(timeout=2)


def test_national_setting_defaults_off():
    from schnellvpn.core.store import DEFAULT_SETTINGS

    assert DEFAULT_SETTINGS["national_network"] is False
    assert DEFAULT_SETTINGS["mr_network"] is True


def test_notices_include_new_year_greeting_for_current_version():
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "docs" / "notices.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    ids = {item["id"] for item in payload["notices"]}
    assert "new-year-greeting-update-1-8-7-android-2027" in ids
    assert "new-year-greeting-update-1-8-7-desktop-2027" in ids
    for item in payload["notices"]:
        if item["id"].startswith("new-year-greeting-update-1-8-7"):
            assert item["min_version"] == "1.8.7"
            assert item["max_version"] == "1.8.7"
            assert set(item["title"]) >= {"fa", "en", "de"}
            assert set(item["message"]) >= {"fa", "en", "de"}


def test_notices_push_remote_update_to_1_8_8():
    import json
    from pathlib import Path

    from schnellvpn.core.notices import parse

    path = Path(__file__).resolve().parents[1] / "docs" / "notices.json"
    payload = json.loads(path.read_text(encoding="utf-8"))

    for platform in ("android", "windows", "linux"):
        old = parse(payload, "1.8.7", platform)
        updates = [item for item in old if item.update]
        assert [item.id for item in updates] == [
            "update-to-1-8-8-2027"
            if platform == "android"
            else "update-to-1-8-8-windows-2027"
        ]
        assert parse(payload, "1.8.8", platform) == []
        for item in payload["notices"]:
            if item["id"].startswith("update-to-1-8-8"):
                assert item["max_version"] == "1.8.7"
                assert set(item["title"]) >= {"fa", "en", "de"}
                assert set(item["message"]) >= {"fa", "en", "de"}
                assert "1.8.8" in item["title"]["en"]
