"""The displayed Real Delay must be a steady-state number, not a cold cost.

v1.7.8 gave the first endpoint the whole remaining budget when no slice was
requested, so the delay-table value included the fresh mux link plus the
remote-side TLS handshake (~9 s on a congested path). The warm-up-then-measure
split keeps that cold-start budget for liveness but reports the time of a
second request on the already-warm link, and reports None instead of a number
when the tunnel is dead.
"""

from __future__ import annotations

import socket
import struct
import threading
import time

from schnellvpn.core import delay as delay_module
from schnellvpn.core import netprobe
from schnellvpn.core.models import VpnServer

LINK = "vless://11111111-2222-3333-4444-555555555555@example.com:443?type=tcp&security=tls#t"


def test_warmup_excludes_cold_start_from_the_number(monkeypatch):
    # First request on a cold tunnel takes ~9 s (mux + remote TLS); the
    # second rides the warm link and takes ~250 ms. The displayed value
    # must be the second one, not the 9 s cold cost.
    calls: list[tuple[str, float]] = []

    def fake(url, port, timeout):
        calls.append((url, timeout))
        if len(calls) == 1:
            return 9000
        return 250

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 12000, warmup_ms=9000) == 250
    assert len(calls) == 2
    # Phase 1 kept the full warm-up budget on the first endpoint...
    assert calls[0][1] > 8.5
    # ...and the timed phase used the same known-good endpoint.
    assert calls[1][0] == calls[0][0]


def test_dead_tunnel_reports_none(monkeypatch):
    calls: list[float] = []

    def fake(url, port, timeout):
        calls.append(timeout)
        return None

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 12000, warmup_ms=9000) is None
    # No endpoint answered the warm-up pass, so no timed phase-2 request
    # happens: a dead tunnel is reported as None, not as a slow one.
    assert len(calls) == len(netprobe.HTTP_ENDPOINTS)
    assert calls[0] > 8.5
    assert all(t <= 1.55 for t in calls[1:])


def test_flaky_link_retries_the_timed_request(monkeypatch):
    calls = 0

    def fake(url, port, timeout):
        nonlocal calls
        calls += 1
        if calls == 2:  # the first timed attempt fails
            return None
        return 180

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 12000, warmup_ms=9000) == 180
    assert calls == 3


def test_warmup_is_ignored_in_liveness_mode(monkeypatch):
    # The monitor passes slice_ms explicitly; warm-up must not fire, every
    # endpoint stays capped, and the answer is a single measured request.
    calls: list[float] = []

    def fake(url, port, timeout):
        calls.append(timeout)
        return 400 if url == netprobe.HTTP_ENDPOINTS[0] else None

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert (
        netprobe.probe_with_latency(10808, 3500, slice_ms=1200, warmup_ms=9000)
        == 400
    )
    assert len(calls) == 1
    assert calls[0] <= 1.25


def test_default_caller_keeps_the_old_single_phase(monkeypatch):
    # warmup_ms defaults to 0: the pre-existing behavior is untouched, so
    # every other caller keeps its semantics.
    calls: list[float] = []

    def fake(url, port, timeout):
        calls.append(timeout)
        return 2500

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 8000) == 2500
    assert len(calls) == 1
    assert calls[0] > 7.0


def test_delay_table_probe_uses_the_warmup_split(monkeypatch):
    server = VpnServer(id=7, name="T", label="vless", link=LINK)
    seen: list[dict] = []

    def fake_probe(port, timeout_ms, slice_ms=None, warmup_ms=0):
        seen.append(
            {"port": port, "timeout_ms": timeout_ms, "warmup_ms": warmup_ms}
        )
        return 123

    class FakeRunner:
        def start(self, config, wait_ports=None, timeout=10.0):
            pass

        def stop(self):
            pass

        def logs(self, n):
            return ""

    monkeypatch.setattr(delay_module, "probe_with_latency", fake_probe)
    result = delay_module.measure_delays([server], runner=FakeRunner())
    assert result == {7: 123}
    assert seen[0]["timeout_ms"] == delay_module.MAX_MS
    assert seen[0]["warmup_ms"] == netprobe.WARMUP_MS == 9000
    # The warm-up gets the big budget; the timed remainder stays small.
    assert seen[0]["timeout_ms"] - seen[0]["warmup_ms"] <= 4000


# --- Real-socket simulation: a loopback SOCKS server with a cold remote ---


class FakeSocksTunnel:
    """A SOCKS5 server on loopback that answers HTTP itself.

    The remote is simulated: the first served request waits `first_delay`
    seconds (a cold mux link) and later ones answer immediately (warm). The
    whole client side — SOCKS handshake, HTTP GET, response read — is real.
    """

    def __init__(self, first_delay: float = 2.0, dead: bool = False):
        self.first_delay = first_delay
        self.dead = dead
        self.http_seen = 0
        self._lock = threading.Lock()
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(8)
        self.socks_port = self._sock.getsockname()[1]
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._conns: list[socket.socket] = []

    def __enter__(self) -> "FakeSocksTunnel":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._sock.close()
        for conn in self._conns:
            try:
                conn.close()
            except OSError:
                pass
        self._thread.join(timeout=2)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except OSError:
                return
            with self._lock:
                self._conns.append(conn)
            threading.Thread(
                target=self._serve, args=(conn,), daemon=True
            ).start()

    @staticmethod
    def _recv_exact(sock, count):
        buf = b""
        while len(buf) < count:
            chunk = sock.recv(count - len(buf))
            if not chunk:
                raise OSError("closed")
            buf += chunk
        return buf

    def _serve(self, sock: socket.socket) -> None:
        try:
            sock.settimeout(10)
            greeting = self._recv_exact(sock, 3)
            if greeting[:2] != b"\x05\x01":
                sock.sendall(b"\x05\xff")
                return
            sock.sendall(b"\x05\x00")
            head = self._recv_exact(sock, 4)
            atyp = head[3]
            if atyp == 3:
                host_len = self._recv_exact(sock, 1)[0]
                self._recv_exact(sock, host_len + 2)
            elif atyp == 1:
                self._recv_exact(sock, 6)
            elif atyp == 4:
                self._recv_exact(sock, 18)
            else:
                return
            sock.sendall(
                b"\x05\x00\x00\x01" + socket.inet_aton("0.0.0.0") + struct.pack(">H", 0)
            )
            sock.recv(4096)  # the HTTP GET, ignored: the remote is fake
            with self._lock:
                self.http_seen += 1
                first = self.http_seen == 1
            if self.dead:
                return  # accepted the dial, never carries data
            if first and self.first_delay:
                time.sleep(self.first_delay)
            sock.sendall(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\n\r\n")
        except OSError:
            pass
        finally:
            sock.close()


def test_loopback_tunnel_reports_the_warm_number():
    # The cold first request costs ~2 s; the displayed value must be the
    # second, warm request (well under a second on loopback).
    with FakeSocksTunnel(first_delay=2.0) as tunnel:
        started = time.monotonic()
        latency = netprobe.probe_with_latency(
            tunnel.socks_port, 12000, warmup_ms=9000
        )
        elapsed = time.monotonic() - started
    assert latency is not None
    assert latency < 1000, f"cold cost leaked into the number: {latency} ms"
    assert elapsed >= 1.9  # the warm-up really waited for the slow request
    assert tunnel.http_seen >= 2  # warm-up request + timed request


def test_loopback_dead_tunnel_reports_none():
    # The dial succeeds but no HTTP ever answers: the warm-up pass fails,
    # the probe returns None and never burns a timed phase-2 request.
    with FakeSocksTunnel(dead=True) as tunnel:
        latency = netprobe.probe_with_latency(tunnel.socks_port, 3000, warmup_ms=1500)
    assert latency is None
    assert tunnel.http_seen == len(netprobe.HTTP_ENDPOINTS)


def test_public_ip_falls_back_to_the_next_provider(monkeypatch):
    import ipaddress

    bodies = {
        "api.ipify.org": b"<html>service down</html>",
        "ifconfig.me": "93.184.21.34".encode("ascii"),
    }
    seen: list[tuple[str, object]] = []

    def fake_body(host, timeout, proxy_port=None):
        seen.append((host, proxy_port))
        return bodies.get(host, b"")

    monkeypatch.setattr(netprobe, "_https_ip_body", fake_body)
    assert netprobe.public_ip(proxy_port=20809) == "93.184.21.34"
    assert [h for h, _ in seen] == [
        "api.ipify.org",
        "ifconfig.me",
    ]
    # The proxy port was forwarded to the body fetcher.
    assert all(port == 20809 for _, port in seen)


def test_public_ip_rejects_non_addresses(monkeypatch):
    import ipaddress

    monkeypatch.setattr(
        netprobe,
        "_https_ip_body",
        lambda host, timeout, proxy_port=None: b"<html>oops</html>",
    )
    assert netprobe.public_ip() is None


def test_verify_public_ip_pairs_tunnel_and_direct(tmp_path, monkeypatch):
    from schnellvpn.core import client as client_module
    from schnellvpn.core.client import TunnelClient

    tunnel = TunnelClient(data_dir=tmp_path)
    tunnel.http_port = 20809
    answers = {}

    def fake_public_ip(timeout=6.0, proxy_port=None):
        key = "proxy" if proxy_port is not None else "direct"
        return answers.get(key)

    monkeypatch.setattr(client_module, "public_ip", fake_public_ip)
    answers["proxy"] = "203.0.113.7"
    answers["direct"] = "198.51.100.9"
    assert tunnel.verify_public_ip() == ("203.0.113.7", "198.51.100.9")
    answers["proxy"] = None  # the tunnel side is unverifiable
    assert tunnel.verify_public_ip() == (None, "198.51.100.9")
