"""Share-link parsers (vless / vmess / trojan / ss) and stream settings.

Ported from the Android client's XrayConfigBuilder so both platforms produce
the same Xray outbound. Pure Python: no network, no Qt.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass, field
from typing import Any, Optional
from urllib.parse import unquote


class LinkError(ValueError):
    """Raised for a link that cannot be turned into an Xray outbound."""


def decode_url(value: str) -> str:
    return unquote(value, encoding="utf-8", errors="replace")


def b64decode_loose(text: str) -> Optional[str]:
    """Tolerant Base64: standard or URL-safe alphabet, optional padding."""
    cleaned = "".join(ch for ch in text if not ch.isspace())
    if not cleaned:
        return ""
    cleaned = cleaned.rstrip("=")
    cleaned = cleaned.replace("-", "+").replace("_", "/")
    if len(cleaned) % 4 == 1:
        return None
    cleaned += "=" * (-len(cleaned) % 4)
    try:
        return base64.b64decode(cleaned, validate=True).decode("utf-8", "replace")
    except (binascii.Error, ValueError):
        return None


def _decode_userinfo(value: str) -> str:
    # '+' is a literal in UUIDs/passwords, unlike in query strings.
    return decode_url(value.replace("+", "%2B"))


def _decode_pathpart(value: str) -> str:
    return decode_url(value)


def split_host_port(host_port: str) -> tuple[str, Optional[int]]:
    text = host_port.strip()
    if text.startswith("["):  # [IPv6]:port
        close = text.find("]")
        if close <= 0:
            raise LinkError("Bad IPv6 address")
        host = text[1:close]
        rest = text[close + 1 :]
        if rest.startswith(":"):
            rest = rest[1:]
        try:
            port = int(rest) if rest else None
        except ValueError:
            port = None
        return host, port
    first = text.find(":")
    if first < 0:
        return text, None
    if first != text.rfind(":"):
        return text, None  # bare IPv6, no port
    try:
        port = int(text[first + 1 :])
    except ValueError:
        port = None
    return text[:first], port


def parse_query(query: str) -> dict[str, str]:
    if not query:
        return {}
    params: dict[str, str] = {}
    for pair in query.split("&"):
        idx = pair.find("=")
        if idx <= 0:
            continue
        key = decode_url(pair[:idx])
        if key not in params:
            params[key] = decode_url(pair[idx + 1 :])
    return params


@dataclass
class ParsedUrl:
    user_info: Optional[str]
    host: str
    port: Optional[int]
    params: dict[str, str] = field(default_factory=dict)
    fragment: str = ""


def parse_url(link: str) -> ParsedUrl:
    scheme_end = link.find("://")
    if scheme_end <= 0:
        raise LinkError("Invalid link")
    rest = link[scheme_end + 3 :]

    fragment = ""
    if "#" in rest:
        rest, fragment = rest.split("#", 1)
        fragment = _decode_pathpart(fragment)

    query = ""
    if "?" in rest:
        rest, query = rest.split("?", 1)

    authority = rest.split("/", 1)[0]
    at = authority.rfind("@")
    user_info = _decode_userinfo(authority[:at]) if at >= 0 else None
    host, port = split_host_port(authority[at + 1 :] if at >= 0 else authority)
    if not host:
        raise LinkError("Missing host")

    return ParsedUrl(user_info, host, port, parse_query(query), fragment)


def valid_port(port: Optional[int], default: int = 443) -> int:
    value = default if port is None else port
    if not 1 <= value <= 65535:
        raise LinkError(f"Invalid port: {value}")
    return value


def _migrate_flat_settings(outbound: dict[str, Any]) -> None:
    """Convert removed ``settings.vnext``/``settings.servers`` to flat settings.

    Xray-core v26.12.22 removed the legacy nested outbound layout for VLESS,
    VMess, Trojan and Shadowsocks: address, port and account fields now live
    directly in ``settings``. Subscription JSON from older panels still uses
    ``vnext``/``servers``; migrating here keeps both forms working.
    """
    protocol = str(outbound.get("protocol") or "").lower()
    if protocol not in ("vless", "vmess", "trojan", "shadowsocks"):
        return
    settings = outbound.get("settings")
    if not isinstance(settings, dict):
        return
    entry: Optional[dict[str, Any]] = None
    if protocol in ("vless", "vmess"):
        vnext = settings.get("vnext")
        if isinstance(vnext, list) and vnext and isinstance(vnext[0], dict):
            raw = vnext[0]
            users = raw.get("users") or []
            user = users[0] if users and isinstance(users[0], dict) else {}
            entry = {key: value for key, value in raw.items() if key != "users"}
            entry.update(user)
    else:
        servers = settings.get("servers")
        if isinstance(servers, list) and servers and isinstance(servers[0], dict):
            entry = dict(servers[0])
    if entry is not None:
        outbound["settings"] = entry


def endpoint_entry(outbound: dict[str, Any]) -> dict[str, Any]:
    """Return the dict holding address/port for an outbound, or ``{}``."""
    settings = outbound.get("settings") or {}
    if not isinstance(settings, dict):
        return {}
    protocol = str(outbound.get("protocol") or "").lower()
    if protocol in ("vless", "vmess", "trojan", "shadowsocks"):
        # parse_outbound migrates to flat settings; tolerate legacy JSON too.
        for key in ("vnext", "servers"):
            entries = settings.get(key)
            if isinstance(entries, list) and entries and isinstance(entries[0], dict):
                return entries[0]
        return settings
    entries = settings.get("servers") or []
    if entries and isinstance(entries[0], dict):
        return entries[0]
    return {}


def tune_outbound(outbound: dict[str, Any]) -> dict[str, Any]:
    """Normalize subscription JSON outbounds and add TCP performance defaults.

    PasarGuard/Xray subscription JSON carries no ``sockopt``. Without TCP_NODELAY
    and keepalive every destination pays extra handshake/Nagle latency.

    The old top-level ``mux`` (smux/mux.cool) was removed in Xray 26.12.22;
    Xray now ignores it, and the replacement VLESS multiplex protocol needs
    matching server support. It is therefore dropped instead of being emitted.
    Values already present in the config always win.
    """
    _migrate_flat_settings(outbound)
    outbound.pop("mux", None)

    stream = outbound.get("streamSettings")
    if not isinstance(stream, dict):
        stream = {}
        outbound["streamSettings"] = stream

    sockopt = stream.get("sockopt")
    if not isinstance(sockopt, dict):
        sockopt = {}
        stream["sockopt"] = sockopt
    sockopt.setdefault("tcpNoDelay", True)
    sockopt.setdefault("tcpKeepAliveInterval", 15)
    # Avoid waiting on broken IPv6 routes; the panel nodes all have A records.
    sockopt.setdefault("domainStrategy", "UseIPv4")
    return outbound


def _split_list(value: str) -> list[str]:
    return [part.strip() for part in value.split(",")]


def build_stream(
    params: dict[str, str], address: str, default_security: str
) -> dict[str, Any]:
    network = (params.get("type") or "tcp").lower()
    if network == "splithttp":
        network = "xhttp"
    security = (params.get("security") or default_security).lower()
    host = params.get("host") or ""
    path = params.get("path") or "/"

    stream: dict[str, Any] = {"network": network, "security": security}

    if network == "tcp":
        if params.get("headerType") == "http":
            stream["tcpSettings"] = {
                "header": {
                    "type": "http",
                    "request": {
                        "version": "1.1",
                        "method": "GET",
                        "path": _split_list(path),
                        "headers": {
                            "Host": _split_list(host or address),
                            "User-Agent": [],
                            "Accept-Encoding": ["gzip, deflate"],
                            "Connection": ["keep-alive"],
                            "Pragma": ["no-cache"],
                        },
                    },
                }
            }
    elif network == "kcp":
        kcp: dict[str, Any] = {"header": {"type": params.get("headerType") or "none"}}
        if params.get("seed"):
            kcp["seed"] = params["seed"]
        stream["kcpSettings"] = kcp
    elif network == "ws":
        ws: dict[str, Any] = {"path": path}
        if host:
            ws["headers"] = {"Host": host}
        stream["wsSettings"] = ws
    elif network == "grpc":
        grpc: dict[str, Any] = {
            "serviceName": params.get("serviceName") or "",
            "multiMode": params.get("mode") == "multi",
        }
        if params.get("authority"):
            grpc["authority"] = params["authority"]
        stream["grpcSettings"] = grpc
    elif network in ("h2", "http"):
        stream["httpSettings"] = {
            "path": path,
            "host": [host or address],
        }
    elif network == "httpupgrade":
        hu: dict[str, Any] = {"path": path}
        if host:
            hu["host"] = host
        stream["httpupgradeSettings"] = hu
    elif network == "xhttp":
        xhttp: dict[str, Any] = {
            "path": path,
            **({"host": host} if host else {}),
            "mode": params.get("mode") or "auto",
        }
        if params.get("extra"):
            try:
                xhttp["extra"] = json.loads(params["extra"])
            except json.JSONDecodeError:
                pass
        stream["xhttpSettings"] = xhttp
    else:
        raise LinkError(f"Unsupported transport: {network}")

    if security == "tls":
        tls: dict[str, Any] = {
            "serverName": params.get("sni") or host or address,
            "allowInsecure": False,
            "fingerprint": params.get("fp") or "chrome",
        }
        alpn = params.get("alpn")
        if alpn and alpn.strip():
            tls["alpn"] = _split_list(alpn)
        stream["tlsSettings"] = tls
    elif security == "reality":
        public_key = params.get("pbk") or ""
        if not public_key:
            raise LinkError("Reality link is missing the public key (pbk)")
        stream["realitySettings"] = {
            "serverName": params.get("sni") or address,
            "fingerprint": params.get("fp") or "chrome",
            "publicKey": public_key,
            "shortId": params.get("sid") or "",
            "spiderX": params.get("spx") or "/",
        }
    elif security not in ("none", ""):
        raise LinkError(f"Unsupported security: {security}")

    # kcp is UDP, so TCP tuning does not apply there.
    if network != "kcp":
        stream["sockopt"] = {
            "tcpNoDelay": True,
            "tcpKeepAliveInterval": 15,
            # Avoid waiting on broken IPv6 routes; most nodes only have A records.
            "domainStrategy": "UseIPv4",
        }

    return stream


def parse_outbound(link: str) -> dict[str, Any]:
    trimmed = (link or "").strip()
    if not trimmed:
        raise LinkError("Link is empty")

    try:
        if trimmed.startswith("{"):
            outbound = json.loads(trimmed)
            if not isinstance(outbound, dict):
                raise LinkError("Invalid server config: expected a JSON object")
            outbound["tag"] = "proxy"
            return tune_outbound(outbound)
        lowered = trimmed.lower()
        if lowered.startswith("vless://"):
            return parse_vless(trimmed)
        if lowered.startswith("vmess://"):
            return parse_vmess(trimmed)
        if lowered.startswith("trojan://"):
            return parse_trojan(trimmed)
        if lowered.startswith("ss://"):
            return parse_shadowsocks(trimmed)
        raise LinkError(f"Unsupported protocol: {trimmed[:20]}")
    except LinkError:
        raise
    except json.JSONDecodeError as exc:
        raise LinkError(f"Invalid server config: {exc.msg}") from exc
    except Exception as exc:  # noqa: BLE001 - mirror Android's readable error
        raise LinkError(f"Invalid link: {exc}") from exc


def _require_user_info(url: ParsedUrl, message: str) -> str:
    if url.user_info is None or not url.user_info.strip():
        raise LinkError(message)
    return url.user_info


def parse_vless(link: str) -> dict[str, Any]:
    url = parse_url(link)
    uuid = _require_user_info(url, "Missing UUID")
    port = valid_port(url.port)
    flow = url.params.get("flow") or ""

    # Xray 26.12+ flat outbound settings (legacy "vnext" was removed).
    settings: dict[str, Any] = {
        "address": url.host,
        "port": port,
        "id": uuid,
        "encryption": url.params.get("encryption") or "none",
    }
    if flow:
        settings["flow"] = flow

    return {
        "tag": "proxy",
        "protocol": "vless",
        "settings": settings,
        "streamSettings": build_stream(url.params, url.host, "none"),
    }


def decode_vmess_json(link: str) -> dict[str, Any]:
    raw = link[len("vmess://") :].split("#", 1)[0].strip()
    decoded = b64decode_loose(decode_url(raw).replace(" ", "+"))
    if decoded is None:
        raise LinkError("Invalid vmess Base64")
    data = json.loads(decoded)
    if not isinstance(data, dict):
        raise LinkError("Invalid vmess JSON")
    return data


def parse_vmess(link: str) -> dict[str, Any]:
    obj = decode_vmess_json(link)
    address = str(obj.get("add") or "")
    if not address:
        raise LinkError("Missing host")
    uuid = str(obj.get("id") or "")
    if not uuid:
        raise LinkError("Missing UUID")
    port_text = str(obj.get("port") or "443")
    try:
        port = valid_port(int(port_text))
    except ValueError as exc:
        raise LinkError(f"Invalid port: {port_text}") from exc

    network = str(obj.get("net") or "tcp") or "tcp"
    params: dict[str, str] = {
        "type": network,
        "security": "tls" if str(obj.get("tls") or "").lower() == "tls" else "none",
    }
    if obj.get("host"):
        params["host"] = str(obj["host"])
    path = str(obj.get("path") or "")
    if path:
        params["path"] = path
        if network == "grpc":
            params["serviceName"] = path
        if network == "kcp":
            params["seed"] = path
    for key, target in (("sni", "sni"), ("fp", "fp"), ("alpn", "alpn")):
        if obj.get(key):
            params[target] = str(obj[key])
    header_type = str(obj.get("type") or "")
    if header_type and header_type != "none":
        params["headerType"] = header_type
        if network == "grpc":
            params["mode"] = header_type

    # Xray 26.12+ flat outbound settings; VMess AEAD no longer uses alterId.
    return {
        "tag": "proxy",
        "protocol": "vmess",
        "settings": {
            "address": address,
            "port": port,
            "id": uuid,
            "security": str(obj.get("scy") or "auto") or "auto",
        },
        "streamSettings": build_stream(params, address, "none"),
    }


def parse_trojan(link: str) -> dict[str, Any]:
    url = parse_url(link)
    password = _require_user_info(url, "Missing password")
    port = valid_port(url.port)
    return {
        "tag": "proxy",
        "protocol": "trojan",
        "settings": {
            "address": url.host,
            "port": port,
            "password": password,
        },
        "streamSettings": build_stream(url.params, url.host, "tls"),
    }


def parse_shadowsocks(link: str) -> dict[str, Any]:
    body = link[len("ss://") :].split("#", 1)[0]
    query = ""
    if "?" in body:
        body, query = body.split("?", 1)
    if "plugin" in parse_query(query):
        raise LinkError("Shadowsocks plugins are not supported")

    if "@" in body:
        # SIP002: ss://BASE64(method:password)@host:port (or plain userinfo)
        raw_user = body.rsplit("@", 1)[0]
        user_info = _decode_userinfo(raw_user)
        if ":" not in user_info:
            user_info = b64decode_loose(user_info) or user_info
        host_port = body.rsplit("@", 1)[1].rstrip("/")
    else:
        decoded = b64decode_loose(decode_url(body))
        if decoded is None:
            raise LinkError("Invalid Shadowsocks link")
        if "@" not in decoded:
            raise LinkError("Invalid Shadowsocks link")
        user_info, host_port = decoded.rsplit("@", 1)

    method, _, password = user_info.partition(":")
    if not method or not password:
        raise LinkError("Invalid Shadowsocks credentials")
    host, port = split_host_port(host_port)
    if not host:
        raise LinkError("Missing host")

    return {
        "tag": "proxy",
        "protocol": "shadowsocks",
        "settings": {
            "address": host,
            "port": valid_port(port),
            "method": method,
            "password": password,
        },
    }


def endpoint_of(link: str) -> Optional[tuple[str, int]]:
    try:
        outbound = parse_outbound(link)
    except LinkError:
        return None
    entry = endpoint_entry(outbound)
    if not entry:
        return None
    host = str(entry.get("address") or "")
    port = entry.get("port")
    if host and isinstance(port, int) and 1 <= port <= 65535:
        return host, port
    return None


def security_of(link: str) -> str:
    try:
        stream = parse_outbound(link).get("streamSettings") or {}
    except LinkError:
        return "none"
    return str(stream.get("security") or "none")


def server_name_of(link: str) -> Optional[str]:
    try:
        stream = parse_outbound(link).get("streamSettings")
    except LinkError:
        return None
    if not stream:
        return None
    tls = stream.get("tlsSettings") or stream.get("realitySettings") or {}
    name = str(tls.get("serverName") or "")
    if name:
        return name
    ws_host = str(((stream.get("wsSettings") or {}).get("headers") or {}).get("Host") or "")
    if ws_host:
        return ws_host
    http_host = (stream.get("httpSettings") or {}).get("host") or []
    if http_host:
        return str(http_host[0])
    return None


def is_local_host(host: str) -> bool:
    return host in ("127.0.0.1", "::1", "0.0.0.0") or host.lower() == "localhost"


def is_local_link(link: str) -> bool:
    endpoint = endpoint_of(link)
    return bool(endpoint and is_local_host(endpoint[0]))


def is_info_host(host: str) -> bool:
    """True for informational account hosts (`info.*` or `*.info`).

    Any DNS label equal to ``info`` marks the host as informational. These
    entries only display account/quota text and must never be contacted.
    """
    name = (host or "").strip().rstrip(".").lower()
    if not name:
        return False
    if name.startswith("[") and "]" in name:
        name = name[1 : name.index("]")]
    elif name.count(":") == 1:
        name = name.split(":", 1)[0]
    return any(label == "info" for label in name.split("."))


def _info_host_value(value: Any) -> bool:
    text = str(value or "")
    # Header-style values may be comma separated ("Host": "a.com, b.com").
    for part in text.split(","):
        if is_info_host(part.strip()):
            return True
    return False


def is_info_link(link: str) -> bool:
    """True when the endpoint host or any stream host/SNI is an `.info` host."""
    try:
        outbound = parse_outbound(link)
    except LinkError:
        return False
    hosts: list[Any] = []
    try:
        entry = endpoint_entry(outbound) or {}
        hosts.append(entry.get("address"))
    except LinkError:
        pass
    stream = outbound.get("streamSettings") or {}
    if not isinstance(stream, dict):
        return any(_info_host_value(h) for h in hosts if h)
    for key in ("tlsSettings", "realitySettings"):
        section = stream.get(key) or {}
        if isinstance(section, dict):
            hosts.append(section.get("serverName"))
    ws = stream.get("wsSettings") or {}
    if isinstance(ws, dict):
        headers = ws.get("headers") or {}
        if isinstance(headers, dict):
            hosts.append(headers.get("Host"))
        hosts.append(ws.get("host"))
    for key in ("httpupgradeSettings", "xhttpSettings"):
        section = stream.get(key) or {}
        if isinstance(section, dict):
            hosts.append(section.get("host"))
    http = stream.get("httpSettings") or {}
    if isinstance(http, dict):
        hosts.extend(http.get("host") or [])
    grpc = stream.get("grpcSettings") or {}
    if isinstance(grpc, dict):
        hosts.append(grpc.get("authority"))
    tcp = stream.get("tcpSettings") or {}
    if isinstance(tcp, dict):
        request = (tcp.get("header") or {}).get("request") or {}
        headers = request.get("headers") or {}
        if isinstance(headers, dict):
            hosts.extend(headers.get("Host") or [])
    return any(_info_host_value(h) for h in hosts if h)


HYSTERIA_SCHEMES = (
    "hysteria2://",
    "hy2://",
    "hysteria://",
    "tuic://",
    "wireguard://",
    "wg://",
)


def is_hysteria_link(link: str) -> bool:
    return (link or "").strip().lower().startswith(HYSTERIA_SCHEMES)


def _outbound_hosts(outbound: dict[str, Any]) -> tuple[str, list[str]]:
    """Return ``(endpoint_host, camouflage_hosts)`` for a parsed outbound."""
    endpoint = ""
    try:
        entry = endpoint_entry(outbound) or {}
        endpoint = str(entry.get("address") or "")
    except LinkError:
        pass
    hosts: list[str] = []
    stream = outbound.get("streamSettings") or {}
    if not isinstance(stream, dict):
        return endpoint, hosts
    for key in ("tlsSettings", "realitySettings"):
        section = stream.get(key) or {}
        if isinstance(section, dict) and section.get("serverName"):
            hosts.append(str(section["serverName"]))
    ws = stream.get("wsSettings") or {}
    if isinstance(ws, dict):
        headers = ws.get("headers") or {}
        if isinstance(headers, dict) and headers.get("Host"):
            hosts.append(str(headers["Host"]))
        if ws.get("host"):
            hosts.append(str(ws["host"]))
    for key in ("httpupgradeSettings", "xhttpSettings"):
        section = stream.get(key) or {}
        if isinstance(section, dict) and section.get("host"):
            hosts.append(str(section["host"]))
    http = stream.get("httpSettings") or {}
    if isinstance(http, dict):
        hosts.extend(str(h) for h in (http.get("host") or []))
    grpc = stream.get("grpcSettings") or {}
    if isinstance(grpc, dict) and grpc.get("authority"):
        hosts.append(str(grpc["authority"]))
    return endpoint, hosts


def uses_cdn(link: str) -> bool:
    """True when the link hides behind a CDN / domain-fronting host.

    This covers XHTTP, WebSocket, HTTPUpgrade and gRPC transports whose
    ``Host``/SNI differs from the dialed endpoint, plus any TLS config whose
    SNI fronts a different domain.  Those are the exits most likely to survive
    the national whitelist network.
    """
    if is_hysteria_link(link):
        return False
    try:
        outbound = parse_outbound((link or "").strip())
    except LinkError:
        return False
    stream = outbound.get("streamSettings") or {}
    if not isinstance(stream, dict):
        return False
    network = str(stream.get("network") or "tcp")
    endpoint, hosts = _outbound_hosts(outbound)
    endpoint = endpoint.strip().lower().rstrip(".")
    fronts = any(
        host.strip().lower().rstrip(".") != endpoint and host.strip()
        for host in hosts
    )
    if network in ("xhttp", "ws", "httpupgrade", "grpc"):
        return fronts or network == "xhttp"
    return fronts


def protocol_kind(link: str) -> str:
    """Coarse protocol family for the unified UI: reality/xhttp/cdn/hysteria2/other."""
    if is_hysteria_link(link):
        return "hysteria2"
    try:
        outbound = parse_outbound((link or "").strip())
    except LinkError:
        return "other"
    stream = outbound.get("streamSettings") or {}
    if not isinstance(stream, dict):
        return "other"
    network = str(stream.get("network") or "tcp")
    security = str(stream.get("security") or "none")
    if network == "xhttp" or uses_cdn(link):
        return "xhttp"
    if security == "reality":
        return "reality"
    return "other"


def national_compatible(link: str) -> bool:
    """Whether an exit is a good fit on the national whitelist network.

    XHTTP/CDN/domain-fronted transports are preferred; relay-capable TLS links
    are a normal fallback, so this only ranks compatible exits first.
    """
    if is_hysteria_link(link):
        return False
    try:
        parse_outbound((link or "").strip())
    except LinkError:
        return False
    return uses_cdn(link)
