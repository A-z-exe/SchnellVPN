from schnellvpn.core.models import VpnServer
from schnellvpn.core.selection import rank_servers, server_score


def _server(server_id: int, name: str = "") -> VpnServer:
    return VpnServer(
        id=server_id,
        name=name or f"s{server_id}",
        label="VMess",
        link=f"vmess://{server_id}",
    )


def test_delay_beats_ping():
    a, b = _server(1), _server(2)
    ranked = rank_servers([a, b], pings={1: 20, 2: 40}, delays={1: 90, 2: 60})
    assert [s.id for s in ranked] == [2, 1]


def test_unknown_goes_last_and_local_first():
    fast, slow, unknown, local = _server(1), _server(2), _server(3), _server(4)
    ranked = rank_servers(
        [unknown, slow, fast, local],
        pings={1: 120, 2: 10, 4: 0},
        delays={},
    )
    assert [s.id for s in ranked] == [4, 2, 1, 3]


def test_exclude_skips_failed_servers():
    a, b, c = _server(1), _server(2), _server(3)
    ranked = rank_servers([a, b, c], {1: 10, 2: 20, 3: 30}, {}, exclude={1})
    assert [s.id for s in ranked] == [2, 3]


def test_links_are_required():
    empty = VpnServer(id=9, name="empty", label="", link="")
    ranked = rank_servers([empty], {}, {})
    assert ranked == []


def test_score_prefers_delay_then_ping():
    server = _server(1)
    assert server_score(server, {1: 50}, {1: 70}) == 70
    assert server_score(server, {1: 50}, {}) == 50
    assert server_score(server, {}, {}) is None


def test_info_servers_are_excluded_from_selection():
    """The app must never pick an .info domain, even if it is much faster."""
    slow_info = VpnServer(
        id=1, name="info-slow", label="VMess", link="vless://a@info.example.com:443"
    )
    fast = _server(2, "fast")
    ranked = rank_servers(
        [fast, slow_info],
        pings={1: 5, 2: 900},
        delays={1: 5, 2: 900},
    )
    assert [s.id for s in ranked] == [2]
    assert slow_info.pinned is True
    assert slow_info.is_info is True
    assert fast.pinned is False


def test_only_info_servers_yield_no_candidates():
    """No fallback to .info even when they are the only entries."""
    a = VpnServer(
        id=1, name="a", label="VMess", link="vless://a@info.example.com:443"
    )
    b = VpnServer(
        id=2, name="b", label="VMess", link="vless://b@example.info:443"
    )
    assert b.is_info is True
    ranked = rank_servers([a, b], pings={1: 900, 2: 30}, delays={})
    assert ranked == []


def test_info_domain_not_picked_by_mr_network_failover():
    plain = _server(1, "plain")
    info = VpnServer(
        id=2, name="info", label="VMess", link="vless://c@info.example.com:443"
    )
    ranked = rank_servers([info, plain], pings={}, delays={})
    assert [s.id for s in ranked] == [1]


def test_info_match_is_case_insensitive_and_anywhere_in_link():
    upper = VpnServer(
        id=1, name="upper", label="VMess", link="vless://u@INFO.example.com:443"
    )
    tagged = VpnServer(
        id=2, name="tagged", label="VMess", link="vless://u@host:443#info.server"
    )
    dotted = VpnServer(
        id=3, name="dotted", label="VMess", link="vless://u@example.INFO:443"
    )
    assert upper.is_info is True
    assert dotted.is_info is True
    assert tagged.is_info is False
    assert upper.pinned is True
    assert tagged.pinned is True
