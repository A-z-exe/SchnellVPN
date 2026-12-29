"""Builds complete Xray-core configs (main tunnel and delay probes)."""

from __future__ import annotations

import ipaddress
import json
import sys
from typing import Any, Mapping, Optional

from .links import (
    LinkError,
    endpoint_entry,
    is_info_host,
    is_info_link,
    is_local_host,
    parse_outbound,
)

# 10808/10809 are the requested system-proxy ports. When another program
# already holds them (e.g. v2rayN defaults to the same range), client.py
# falls back to the next free pair instead of colliding on the first attempt.
SOCKS_PORT = 10808
HTTP_PORT = 10809

# Resolver order matters: Xray asks the first server.
#
# "localhost" is Xray's special value for the operating system's resolver.
# That is what v2rayN uses, and it is the only way some ccTLD domains resolve:
# public resolvers answer NXDOMAIN for domains such as
# colourpalette.chapjavan.ir while the local/ISP resolver has the record. The
# hardcoded 1.1.1.1-only list is the reason 1.7.9 failed with
# "app/dns: record not found" where v2rayN connected.
#
# The public resolvers stay behind it as fallback for networks whose system
# resolver is broken or hijacked.
_DNS_SERVERS = ("localhost", "1.1.1.1", "8.8.8.8", "9.9.9.9", "1.0.0.1")


def _dns_section() -> dict[str, Any]:
    return {"servers": list(_DNS_SERVERS)}

# Xray only accepts plain VLESS/Trojan (no TLS/Reality, no VLESS encryption)
# for private, loopback or link-local addresses; anything else aborts the whole
# core at load time. These are the same ranges Xray itself accepts.
_PRIVATE_NETS = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "fc00::/7",
        "::1/128",
        "fe80::/10",
    )
)


def _rejected_plain_outbound(outbound: dict[str, Any], address: str) -> bool:
    """True when Xray-core will refuse this outbound at config load."""
    protocol = outbound.get("protocol")
    if protocol not in ("vless", "trojan"):
        return False
    stream = outbound.get("streamSettings") or {}
    if str(stream.get("security") or "none").lower() not in ("", "none"):
        return False
    if protocol == "vless":
        settings = outbound.get("settings") or {}
        vnext = settings.get("vnext") or []
        if vnext:
            users = vnext[0].get("users") or [{}]
            encryption = users[0].get("encryption")
        else:
            # Xray 26.12+ flat settings keep encryption next to address/port.
            encryption = settings.get("encryption")
        if str(encryption or "none").lower() not in ("", "none"):
            return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        # Domains are judged against Xray's private-domain list, which we do not
        # model; let the core report it instead of guessing.
        return False
    return not any(ip in net for net in _PRIVATE_NETS)


def _socks_inbound(port: int) -> dict[str, Any]:
    return {
        "tag": "socks",
        "port": port,
        "listen": "127.0.0.1",
        "protocol": "socks",
        "sniffing": {
            "enabled": True,
            "destOverride": ["http", "tls", "quic"],
            "routeOnly": False,
        },
        "settings": {"auth": "noauth", "udp": True, "allowTransparent": False},
    }


def _http_inbound(port: int) -> dict[str, Any]:
    return {
        "tag": "http",
        "port": port,
        "listen": "127.0.0.1",
        "protocol": "http",
        "sniffing": {"enabled": True, "destOverride": ["http", "tls"]},
        "settings": {"timeout": 300},
    }


def _api_inbound(port: int) -> dict[str, Any]:
    return {
        "tag": "api",
        "listen": "127.0.0.1",
        "port": port,
        "protocol": "dokodemo-door",
        "settings": {"address": "127.0.0.1"},
    }


def _direct_outbound() -> dict[str, Any]:
    return {
        "protocol": "freedom",
        "tag": "DIRECT",
        "settings": {"domainStrategy": "UseIPv4"},
    }


def _block_outbound() -> dict[str, Any]:
    return {"protocol": "blackhole", "tag": "BLOCK"}


# TUN inbound: Xray v26's native "tun" protocol (backed by wintun.dll on
# Windows). autoSystemRoutingTable installs a default route through the
# virtual adapter; autoOutboundsInterface hands the interface back to the OS
# for the outbound direction. All traffic is thus tunnelled system-wide.
def _tun_inbound() -> dict[str, Any]:
    return {
        "tag": "tun",
        "protocol": "tun",
        "settings": {
            "name": "SchnellVPN",
            "mtu": 1500,
            "autoSystemRoutingTable": ["0.0.0.0/0", "::/0"],
            "autoOutboundsInterface": "auto",
        },
    }


# Traffic from the TUN adapter that must never go through the proxy.
# Same private/loopback/link-local ranges Xray itself recognises, plus 0.0.0.0/8.
_TUN_DIRECT_CIDRS = (
    "0.0.0.0/8",
    "10.0.0.0/8",
    "100.64.0.0/10",
    "127.0.0.0/8",
    "169.254.0.0/16",
    "172.16.0.0/12",
    "192.0.0.0/29",
    "192.168.0.0/16",
    "fc00::/7",
    "::1/128",
    "fe80::/10",
)


def build_config(
    link: str,
    socks_port: int = SOCKS_PORT,
    http_port: int = HTTP_PORT,
    api_port: Optional[int] = None,
    resolved_address: Optional[str] = None,
    tun: bool = False,
) -> dict[str, Any]:
    outbound = parse_outbound(link)
    if is_info_link(link) or is_info_host(_endpoint_host(outbound) or ""):
        raise LinkError("Informational .info servers cannot be used for a tunnel")
    outbound["tag"] = "proxy"
    address = _endpoint_host(outbound)
    if address and _rejected_plain_outbound(outbound, address):
        raise LinkError(
            "Xray refuses VLESS without TLS/Reality on a public IP; "
            "use the TLS or Reality version of this server link"
        )
    # Pin an address the operating system already resolved. Xray keeps using
    # this IP and never asks its own DNS again; SNI/Host stay in streamSettings,
    # so TLS/Reality are unaffected.
    pin = _usable_pin(address, resolved_address)
    if pin and _pin_preserves_tls(outbound):
        _set_endpoint_address(outbound, pin)

    inbounds: list[dict[str, Any]] = [_socks_inbound(socks_port)]
    if 1 <= http_port <= 65535:
        inbounds.append(_http_inbound(http_port))
    if tun:
        inbounds.append(_tun_inbound())

    rules: list[dict[str, Any]] = [
        # Some networks/servers drop QUIC; force clients back to TCP/TLS.
        {"type": "field", "network": "udp", "port": "443", "outboundTag": "BLOCK"},
    ]
    if tun:
        # TUN traffic: private addresses go direct, DNS resolves through the
        # proxy (so blocked domains are not poisoned locally), everything else
        # follows the catch-all below. First match wins, so these come first.
        rules.append(
            {
                "type": "field",
                "inboundTag": ["tun"],
                "ip": list(_TUN_DIRECT_CIDRS),
                "outboundTag": "DIRECT",
            }
        )
        rules.append(
            {
                "type": "field",
                "inboundTag": ["tun"],
                "port": "53",
                "outboundTag": "proxy",
            }
        )
        rules.append({"type": "field", "inboundTag": ["tun"], "outboundTag": "proxy"})

    config: dict[str, Any] = {
        "log": {"access": "", "error": "", "loglevel": "warning"},
        "inbounds": inbounds,
        "outbounds": [outbound, _direct_outbound(), _block_outbound()],
        "dns": _dns_section(),
        "routing": {
            "domainStrategy": "AsIs",
            "rules": rules,
        },
    }

    if api_port and 1 <= api_port <= 65535:
        config["stats"] = {}
        config["api"] = {"tag": "api", "services": ["StatsService"]}
        config["policy"] = {
            "system": {"statsInboundUplink": True, "statsInboundDownlink": True}
        }
        inbounds.append(_api_inbound(api_port))
        config["routing"]["rules"].insert(
            0, {"type": "field", "inboundTag": ["api"], "outboundTag": "api"}
        )
    return config


def build_delay_probe_config(
    links: list[str],
    base_port: int,
    resolved_hosts: Optional[Mapping[str, str]] = None,
) -> tuple[dict[str, Any], list[Optional[int]]]:
    """One SOCKS inbound per link so each config's real delay can be measured.

    ``resolved_hosts`` maps host -> IPv4 the OS resolver returned; those hosts
    are pinned in the outbound (SNI preserved) so a delay probe does not depend
    on Xray's own DNS.

    Returns the config and per-link ports (None = local/invalid, nothing to probe).
    """
    inbounds: list[dict[str, Any]] = []
    outbounds: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    ports: list[Optional[int]] = []
    port = base_port

    for index, link in enumerate(links):
        try:
            outbound = parse_outbound(link)
            address = _endpoint_host(outbound)
        except LinkError:
            outbound = None
            address = None

        if (
            outbound is None
            or address is None
            or is_info_host(address)
            or is_info_link(link)
            or is_local_host(address)
            or _rejected_plain_outbound(outbound, address)
        ):
            ports.append(None)
            continue

        pin = _usable_pin(address, (resolved_hosts or {}).get(address))
        if pin and _pin_preserves_tls(outbound):
            _set_endpoint_address(outbound, pin)

        in_tag = f"delay_in_{index}"
        out_tag = f"delay_out_{index}"
        outbound["tag"] = out_tag

        inbounds.append(
            {
                "tag": in_tag,
                "listen": "127.0.0.1",
                "port": port,
                "protocol": "socks",
                "settings": {"auth": "noauth", "udp": False},
            }
        )
        outbounds.append(outbound)
        rules.append(
            {"type": "field", "inboundTag": [in_tag], "outboundTag": out_tag}
        )
        ports.append(port)
        port += 1

    outbounds.append(_direct_outbound())
    outbounds.append(_block_outbound())

    return (
        {
            "log": {"loglevel": "warning"},
            "inbounds": inbounds,
            "outbounds": outbounds,
            "dns": _dns_section(),
            "routing": {"domainStrategy": "AsIs", "rules": rules},
        },
        ports,
    )


def _endpoint_host(outbound: dict[str, Any]) -> Optional[str]:
    entry = endpoint_entry(outbound)
    if not entry:
        return None
    return str(entry.get("address") or "") or None


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _usable_pin(host: Optional[str], resolved: Optional[str]) -> Optional[str]:
    """A pin is only used for a domain -> globally routable IPv4 pair.

    ``is_global`` rejects ISP block-page answers (10.10.34.34), CGNAT and
    other ranges that would turn a working server into a dead IP. When the pin
    is rejected Xray falls back to its own DNS, i.e. the old behaviour.
    """
    if not host or not resolved or _is_ip_literal(host):
        return None
    try:
        ip = ipaddress.IPv4Address(resolved)
    except ValueError:
        return None
    return str(ip) if ip.is_global else None


def _pin_preserves_tls(outbound: dict[str, Any]) -> bool:
    """Never pin when TLS/Reality would then send the IP as SNI.

    Parsed links always set ``serverName``; a JSON subscription outbound may
    rely on Xray defaulting SNI to the (domain) address. Pinning such an
    outbound would cause a certificate-name mismatch.
    """
    stream = outbound.get("streamSettings") or {}
    security = str(stream.get("security") or "none").lower()
    if security not in ("tls", "reality"):
        return True
    tls = stream.get("tlsSettings") or stream.get("realitySettings") or {}
    return bool(str(tls.get("serverName") or "").strip())


def _set_endpoint_address(outbound: dict[str, Any], address: str) -> None:
    """Replace only the remote address; streamSettings (SNI/Host) stays intact."""
    entry = endpoint_entry(outbound)
    if entry:
        entry["address"] = address


def dumps(config: dict[str, Any]) -> str:
    return json.dumps(config, indent=2, ensure_ascii=False)
