"""Port selection must survive another program owning the defaults."""

from __future__ import annotations

from schnellvpn.core import delay, netprobe


def test_free_port_pair_skips_ports_held_by_a_foreign_program(monkeypatch):
    busy = {10808, 10809, 10810, 10811}
    monkeypatch.setattr(netprobe, "port_is_free", lambda port: port not in busy)
    assert netprobe.free_port_pair(10808) == (10812, 10813)


def test_free_port_pair_returns_none_when_nothing_is_left(monkeypatch):
    monkeypatch.setattr(netprobe, "port_is_free", lambda _port: False)
    assert netprobe.free_port_pair(10808, attempts=4) is None


def test_probe_budgets_are_large_enough_for_a_real_round_trip():
    # v1.7.4 gave the whole delay probe 1.2 s and each endpoint 600 ms, which
    # turned a working-but-slow Windows tunnel into an empty latency column.
    # v1.7.5's 4 s was still shorter than a cold mux link plus the remote-side
    # TLS handshake (measured ~9 s on a congested path), so it grew again.
    assert delay.MAX_MS >= 8000
    assert delay.START_TIMEOUT >= 10
    assert netprobe.PROBE_SLICE_MS >= 1000


def test_connect_probe_budget_covers_a_cold_tunnel():
    # The first request through a fresh tunnel can take ~9 s before any byte
    # comes back; the connect probe must not declare a working server dead.
    import inspect

    from schnellvpn.core import client

    default = inspect.signature(client.TunnelClient.connect).parameters[
        "probe_timeout"
    ].default
    assert default >= 10000


def test_first_probe_endpoint_gets_the_full_budget(monkeypatch):
    # A slow-but-working server: the first endpoint only answers when given
    # the whole budget (it pays for the cold mux link + remote TLS handshake).
    seen: list[float] = []

    def fake(url, port, timeout):
        seen.append(timeout)
        return 2500 if timeout >= 2.0 else None

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 8000) == 2500
    assert len(seen) == 1  # first endpoint answered, no fallback needed
    assert seen[0] > 7.0  # it was given the full 8 s, not the 1.5 s slice


def test_snappy_caller_keeps_endpoints_capped(monkeypatch):
    # The monitor passes slice_ms explicitly and must stay snappy: even the
    # first endpoint is capped, so a dead tunnel reports fast.
    seen: list[float] = []

    def fake(url, port, timeout):
        seen.append(timeout)
        return None

    monkeypatch.setattr(netprobe, "_http_get_through_socks", fake)
    assert netprobe.probe_with_latency(10808, 3500, slice_ms=1200) is None
    assert all(t <= 1.25 for t in seen)
