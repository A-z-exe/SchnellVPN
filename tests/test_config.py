import pytest

from schnellvpn.core.config import build_config, build_delay_probe_config
from schnellvpn.core.links import LinkError

UUID = "b831381d-6324-4d53-ad4f-8cda48b30811"
VLESS = f"vless://{UUID}@1.2.3.4:443?type=tcp&security=tls&sni=example.com#T"
LOCAL = f"vless://{UUID}@127.0.0.1:1080?type=tcp&security=none#L"
PLAIN_PUBLIC = f"vless://{UUID}@8.8.8.8:9?type=tcp&security=none#dead"
PLAIN_PRIVATE = f"vless://{UUID}@10.0.0.5:9?type=tcp&security=none#lan"
PLAIN_DOMAIN = f"vless://{UUID}@example.com:9?type=tcp&security=none#d"
ENCRYPTED = f"vless://{UUID}@8.8.8.8:9?type=tcp&security=none&encryption=mlkem768x25519plus#e"


def test_main_config_has_socks_http_and_routing():
    config = build_config(VLESS, 10808, 10809)
    tags = [inbound["tag"] for inbound in config["inbounds"]]
    assert tags == ["socks", "http"]
    assert config["inbounds"][1]["listen"] == "127.0.0.1"
    assert [out["tag"] for out in config["outbounds"]] == ["proxy", "DIRECT", "BLOCK"]
    assert config["outbounds"][0]["protocol"] == "vless"
    rules = config["routing"]["rules"]
    assert {
        "type": "field",
        "network": "udp",
        "port": "443",
        "outboundTag": "BLOCK",
    } in rules
    assert config["log"]["loglevel"] == "warning"


def test_main_config_can_skip_http_inbound():
    config = build_config(VLESS, 10808, 0)
    assert [inbound["tag"] for inbound in config["inbounds"]] == ["socks"]


def test_delay_config_one_inbound_per_remote_link():
    config, ports = build_delay_probe_config([VLESS, LOCAL], 22000)
    assert ports == [22000, None]
    assert len(config["inbounds"]) == 1
    inbound = config["inbounds"][0]
    assert inbound["port"] == 22000
    rules = config["routing"]["rules"]
    assert rules == [
        {
            "type": "field",
            "inboundTag": ["delay_in_0"],
            "outboundTag": "delay_out_0",
        }
    ]
    protocols = [out.get("protocol") for out in config["outbounds"]]
    assert protocols[-2:] == ["freedom", "blackhole"]


def test_delay_config_ports_increment():
    _, ports = build_delay_probe_config([VLESS, VLESS, VLESS], 30000)
    assert ports == [30000, 30001, 30002]


def test_delay_config_skips_plain_vless_that_xray_would_refuse():
    _, ports = build_delay_probe_config(
        [VLESS, PLAIN_PUBLIC, PLAIN_PRIVATE, PLAIN_DOMAIN, ENCRYPTED], 24000
    )
    assert ports == [24000, None, 24001, 24002, 24003]


def test_main_config_explains_refused_plain_vless():
    with pytest.raises(LinkError, match="TLS or Reality"):
        build_config(PLAIN_PUBLIC)


def test_main_config_accepts_plain_vless_for_private_and_domain_hosts():
    for link in (PLAIN_PRIVATE, PLAIN_DOMAIN):
        config = build_config(link)
        assert config["outbounds"][0]["protocol"] == "vless"


def test_main_config_has_no_stats_api_by_default():
    config = build_config(VLESS, 10808, 10809)
    assert "stats" not in config
    assert "api" not in config
    assert [inbound["tag"] for inbound in config["inbounds"]] == ["socks", "http"]


def test_dns_uses_system_resolver_first_then_public_fallbacks():
    # v2rayN resolves through the OS; public resolvers alone return NXDOMAIN
    # for some ccTLDs (.ir), which broke 1.7.9 while v2rayN connected.
    for config in (build_config(VLESS, 10808, 10809), build_delay_probe_config([VLESS], 22000)[0]):
        servers = config["dns"]["servers"]
        assert servers[0] == "localhost"
        assert "1.1.1.1" in servers and "9.9.9.9" in servers


def test_main_config_pins_the_system_resolved_address_but_keeps_sni():
    link = f"vless://{UUID}@colourpalette.chapjavan.ir:443?type=tcp&security=tls&sni=colourpalette.chapjavan.ir#T"
    config = build_config(link, resolved_address="93.184.216.34")
    outbound = config["outbounds"][0]
    assert outbound["settings"]["vnext"][0]["address"] == "93.184.216.34"
    assert outbound["streamSettings"]["tlsSettings"]["serverName"] == "colourpalette.chapjavan.ir"


def test_main_config_ignores_a_pin_for_links_that_already_use_an_ip():
    config = build_config(VLESS, resolved_address="93.184.216.34")
    assert config["outbounds"][0]["settings"]["vnext"][0]["address"] == "1.2.3.4"


def test_main_config_rejects_block_page_and_private_pins():
    # ISP block pages answer with a private IP; pinning it would kill a node
    # that Xray's own DNS still resolves correctly.
    link = f"vless://{UUID}@example.com:443?type=tcp&security=tls&sni=example.com#T"
    for bad in ("10.10.34.34", "127.0.0.1", "169.254.1.1", "not-an-ip"):
        config = build_config(link, resolved_address=bad)
        assert config["outbounds"][0]["settings"]["vnext"][0]["address"] == "example.com"


def test_delay_config_pins_resolved_hosts_too():
    link = f"vless://{UUID}@colourpalette.chapjavan.ir:443?type=tcp&security=tls&sni=colourpalette.chapjavan.ir#T"
    config, ports = build_delay_probe_config(
        [link], 22000, resolved_hosts={"colourpalette.chapjavan.ir": "93.184.216.34"}
    )
    assert ports == [22000]
    outbound = config["outbounds"][0]
    assert outbound["settings"]["vnext"][0]["address"] == "93.184.216.34"
    assert outbound["streamSettings"]["tlsSettings"]["serverName"] == "colourpalette.chapjavan.ir"


def test_main_config_enables_stats_api_on_requested_port():
    config = build_config(VLESS, 10808, 10809, api_port=10810)
    assert config["stats"] == {}
    assert config["api"] == {"tag": "api", "services": ["StatsService"]}
    assert config["policy"]["system"] == {
        "statsInboundUplink": True,
        "statsInboundDownlink": True,
    }
    api_inbound = config["inbounds"][-1]
    assert api_inbound["tag"] == "api"
    assert api_inbound["port"] == 10810
    assert api_inbound["protocol"] == "dokodemo-door"
    assert config["routing"]["rules"][0] == {
        "type": "field",
        "inboundTag": ["api"],
        "outboundTag": "api",
    }


def test_tun_config_adds_tun_inbound_and_routes_via_proxy():
    config = build_config(VLESS, 10808, 10809, tun=True)
    tags = [inbound["tag"] for inbound in config["inbounds"]]
    assert tags == ["socks", "http", "tun"]
    tun = config["inbounds"][2]
    assert tun["protocol"] == "tun"
    assert tun["settings"]["name"] == "SchnellVPN"
    assert tun["settings"]["autoSystemRoutingTable"] == ["0.0.0.0/0", "::/0"]
    rules = config["routing"]["rules"]
    # Catch-all TUN rule is last; private IPs go DIRECT; DNS goes through proxy.
    assert rules[-1] == {"type": "field", "inboundTag": ["tun"], "outboundTag": "proxy"}
    assert {
        "type": "field",
        "inboundTag": ["tun"],
        "port": "53",
        "outboundTag": "proxy",
    } in rules
    private = next(r for r in rules if "ip" in r)
    assert private["outboundTag"] == "DIRECT"
    assert "192.168.0.0/16" in private["ip"]


def test_tun_config_keeps_socks_http_for_probes():
    config = build_config(VLESS, 10808, 10809, tun=True)
    ports = [inbound.get("port") for inbound in config["inbounds"]]
    assert 10808 in ports and 10809 in ports
    # SOCKS/HTTP stay bound to loopback only.
    for tag in ("socks", "http"):
        inbound = next(i for i in config["inbounds"] if i["tag"] == tag)
        assert inbound["listen"] == "127.0.0.1"


def test_tun_off_by_default_does_not_add_tun():
    config = build_config(VLESS, 10808, 10809)
    assert all(inbound["tag"] != "tun" for inbound in config["inbounds"])
    assert all("inboundTag" not in r for r in config["routing"]["rules"])
