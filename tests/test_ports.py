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
    assert delay.MAX_MS >= 3000
    assert delay.START_TIMEOUT >= 10
    assert netprobe.PROBE_SLICE_MS >= 1000
