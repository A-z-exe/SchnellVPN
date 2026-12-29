"""Strict `.info` ban: informational hosts are never contacted on desktop."""

import pytest

from schnellvpn.core.config import build_config, build_delay_probe_config
from schnellvpn.core.links import (
    LinkError,
    is_info_host,
    is_info_link,
)
from schnellvpn.core.models import Profile, VpnServer
from schnellvpn.core.netprobe import ping_link

UUID = "b831381d-6324-4d53-ad4f-8cda48b30811"


def _vless(host: str, sni: str = "") -> str:
    query = "type=tcp&security=tls"
    if sni:
        query += f"&sni={sni}"
    return f"vless://{UUID}@{host}:443?{query}#srv"


INFO_LINKS = [
    _vless("info.example.com"),
    _vless("example.info"),
    _vless("EXAMPLE.INFO."),
    _vless("1.2.3.4", sni="info.example.com"),
    _vless("1.2.3.4", sni="tracker.example.info"),
]


def test_info_host_detection():
    assert is_info_host("info.example.com") is True
    assert is_info_host("example.info") is True
    assert is_info_host("INFO.Example.COM.") is True
    assert is_info_host("infonet.example.com") is False
    assert is_info_host("marine.example.com") is False
    assert is_info_host("") is False


@pytest.mark.parametrize("link", INFO_LINKS)
def test_info_links_detected(link):
    assert is_info_link(link) is True
    with pytest.raises(LinkError):
        build_config(link)


def test_real_links_are_not_info():
    plain = _vless("example.com")
    assert is_info_link(plain) is False
    assert build_config(plain)["outbounds"][0]["tag"] == "proxy"


def test_ping_never_contacts_info():
    # No network should be touched; a None result is immediate.
    assert ping_link(_vless("info.example.com")) is None
    assert ping_link(_vless("example.info")) is None


def test_delay_probe_skips_info_links():
    config, ports = build_delay_probe_config(
        [_vless("info.example.com"), _vless("example.com")], 23100
    )
    assert ports[0] is None
    assert isinstance(ports[1], int)
    assert len(config["outbounds"]) == 3  # one real outbound + direct + block


def test_profile_never_selects_info_fallback():
    info = VpnServer(id=1, name="info", label="VLESS", link=_vless("info.example.com"))
    real = VpnServer(id=2, name="real", label="VLESS", link=_vless("example.com"))
    profile = Profile(
        id=1, name="p", servers=[info, real], selected_server_id=1
    )
    # Persisted selection pointing at .info is ignored in favour of a real one.
    assert profile.selected_server is real
    only_info = Profile(id=1, name="p", servers=[info], selected_server_id=1)
    assert only_info.selected_server is None
