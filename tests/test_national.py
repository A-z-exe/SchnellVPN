from urllib.parse import quote

from schnellvpn.core import netprobe
from schnellvpn.core.links import national_compatible, protocol_kind, uses_cdn
from schnellvpn.core.models import VpnServer
from schnellvpn.core.selection import rank_servers


def _vless(host: str, *, security: str = "tls", network: str = "tcp", host_header: str = "") -> str:
    query = f"type={network}&security={security}"
    if host_header:
        query += f"&host={host_header}"
    return f"vless://uuid@{host}:443?{query}#{quote('srv')}"


def test_network_mode_national_when_only_domestic_works(monkeypatch):
    monkeypatch.setattr(netprobe, "internet_available", lambda timeout=1.5: False)
    monkeypatch.setattr(netprobe, "domestic_available", lambda timeout=1.5: True)
    assert netprobe.network_mode(0.1) == "national"


def test_network_mode_open_and_offline(monkeypatch):
    monkeypatch.setattr(netprobe, "internet_available", lambda timeout=1.5: True)
    assert netprobe.network_mode(0.1) == "open"
    monkeypatch.setattr(netprobe, "internet_available", lambda timeout=1.5: False)
    monkeypatch.setattr(netprobe, "domestic_available", lambda timeout=1.5: False)
    assert netprobe.network_mode(0.1) == "offline"


def test_network_mode_never_raises(monkeypatch):
    def boom(timeout=1.5):
        raise RuntimeError("probe crashed")

    monkeypatch.setattr(netprobe, "internet_available", boom)
    assert netprobe.network_mode(0.1) == "offline"


def test_xhttp_and_cdn_links_are_national_compatible():
    xhttp = _vless("edge.example.com", network="xhttp", host_header="cdn.example.com")
    ws_front = _vless("edge.example.com", network="ws", host_header="cdn.example.com")
    plain_tls = _vless("edge.example.com")
    reality = "vless://uuid@edge.example.com:443?type=tcp&security=reality&pbk=testkey#s"
    assert uses_cdn(xhttp) is True
    assert national_compatible(xhttp) is True
    assert national_compatible(ws_front) is True
    assert national_compatible(plain_tls) is False
    assert national_compatible(reality) is False
    assert protocol_kind(xhttp) == "xhttp"
    assert protocol_kind(reality) == "reality"
    assert protocol_kind("hy2://pw@host:443#s") == "hysteria2"
    assert national_compatible("hy2://pw@host:443#s") is False


def test_rank_servers_prefers_compatible_when_requested():
    plain = VpnServer(
        id=1, name="plain", label="VLESS", link=_vless("plain.example.com")
    )
    xhttp = VpnServer(
        id=2,
        name="xhttp",
        label="VLESS",
        link=_vless("edge.example.com", network="xhttp", host_header="cdn.example.com"),
    )
    pings = {1: 20, 2: 200}
    assert [s.id for s in rank_servers([plain, xhttp], pings, {})] == [1, 2]
    ranked = rank_servers(
        [plain, xhttp], pings, {}, prefer=lambda s: national_compatible(s.link)
    )
    assert [s.id for s in ranked] == [2, 1]


def test_rank_servers_prefer_still_excludes_info():
    info = VpnServer(
        id=1,
        name="info",
        label="VLESS",
        link=f"vless://u@info.example.com:443?type=xhttp&security=tls&host=cdn.example.com#info",
    )
    plain = VpnServer(
        id=2, name="plain", label="VLESS", link=_vless("plain.example.com")
    )
    ranked = rank_servers(
        [info, plain], {}, {}, prefer=lambda s: national_compatible(s.link)
    )
    assert [s.id for s in ranked] == [2]
