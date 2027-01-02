"""Subscription download/parsing: plain lists, Base64 lists, v2rayN-style JSON."""

from __future__ import annotations

import gzip
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Optional

from . import vault
from .bootstrap_dns import resolve_ipv4_resilient
from .links import (
    LinkError,
    b64decode_loose,
    decode_url,
    decode_vmess_json,
    endpoint_of,
    parse_outbound,
)
from .models import VpnServer
from .runner import app_data_dir

MAX_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
SCHEMES = ("vless://", "vmess://", "trojan://", "ss://")
CACHE_MAX_AGE = 14 * 24 * 3600.0


def _starts_with_known_scheme(text: str) -> bool:
    lowered = text.strip().lower()
    return any(lowered.startswith(scheme) for scheme in SCHEMES)


def is_direct_link(text: str) -> bool:
    return _starts_with_known_scheme(text)


def _contains_known_scheme(text: str) -> bool:
    return any(_starts_with_known_scheme(line) for line in text.splitlines())


def unsupported_in_text(raw_input: str) -> list[str]:
    """Share-link protocols the bundled Xray core cannot dial."""
    lower = (raw_input or "").lower()
    found: list[str] = []
    if "hysteria2://" in lower or "hy2://" in lower:
        found.append("Hysteria2")
    if "hysteria://" in lower:
        found.append("Hysteria")
    if "tuic://" in lower:
        found.append("TUIC")
    if "wireguard://" in lower or "warp://" in lower:
        found.append("WireGuard")
    return found


def parse_content(raw_input: str) -> list[VpnServer]:
    raw = (raw_input or "").lstrip("\ufeff").strip()
    if not raw:
        return []
    if raw.startswith("[") or raw.startswith("{"):
        return _parse_json(raw)
    text = raw if _contains_known_scheme(raw) else (b64decode_loose(raw) or raw)
    return _parse_links(text)


def _parse_json(json_text: str) -> list[VpnServer]:
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        items: list[Any] = [data]
    elif isinstance(data, list):
        items = data
    else:
        return []

    servers: list[VpnServer] = []
    for obj in items:
        if not isinstance(obj, dict):
            continue
        remarks = str(obj.get("remarks") or "")

        if "protocol" in obj:
            proxy: Optional[dict[str, Any]] = obj
        else:
            outbounds = obj.get("outbounds") or []
            proxy = None
            for candidate in outbounds:
                if isinstance(candidate, dict) and candidate.get("tag") == "proxy":
                    proxy = candidate
                    break
            if proxy is None and outbounds and isinstance(outbounds[0], dict):
                proxy = outbounds[0]
        if not proxy:
            continue
        if proxy.get("protocol") in ("freedom", "blackhole", "dns", ""):
            continue

        link = json.dumps(proxy, ensure_ascii=False)
        endpoint = endpoint_of(link)
        if not endpoint:
            continue
        name = remarks or endpoint[0]
        servers.append(
            VpnServer(len(servers) + 1, name, _label_of(proxy), link, None)
        )
    return servers


def _is_json_config(link: str) -> bool:
    return (link or "").lstrip().startswith("{")


def dedup_key(link: str, name: str) -> str:
    """Identity of a server for merging/refresh deduplication.

    A JSON config may be renamed under several display names (.info user lines
    point at the same outbound), so identical links with different names are
    different servers. URI links are canonical: same link = same server.
    """
    return f"{link}|{name}" if _is_json_config(link) else link


def _parse_links(text: str) -> list[VpnServer]:
    seen: set[str] = set()
    servers: list[VpnServer] = []

    for line in text.splitlines():
        link = line.strip()
        if not link or not _starts_with_known_scheme(link):
            continue
        try:
            outbound = parse_outbound(link)
        except LinkError:
            continue
        name = _remark_of(link)
        if not name:
            endpoint = endpoint_of(link)
            name = endpoint[0] if endpoint else f"Server {len(servers) + 1}"
        key = dedup_key(link, name)
        if key in seen:
            continue
        seen.add(key)
        servers.append(
            VpnServer(len(servers) + 1, name, _label_of(outbound), link, None)
        )
    return servers


def _remark_of(link: str) -> str:
    if link.lower().startswith("vmess://"):
        try:
            from_json = str(decode_vmess_json(link).get("ps") or "").strip()
            if from_json:
                return from_json
        except (LinkError, json.JSONDecodeError):
            pass
    fragment = link.split("#", 1)[1] if "#" in link else ""
    return decode_url(fragment).strip()


def _label_of(outbound: dict[str, Any]) -> str:
    stream = outbound.get("streamSettings") or {}
    network = str(stream.get("network") or "tcp")
    security = str(stream.get("security") or "none")
    protocol = str(outbound.get("protocol") or "")
    if protocol == "vless":
        if network == "xhttp":
            return "VLESS \u00b7 XHTTP/CDN"
        if security == "reality":
            return "VLESS \u00b7 Reality"
        if network == "ws":
            return "VLESS \u00b7 WS"
        if network == "grpc":
            return "VLESS \u00b7 gRPC"
        return "VLESS"
    if protocol == "vmess":
        return "VMess"
    if protocol == "trojan":
        return "Trojan"
    if protocol == "shadowsocks":
        return "Shadowsocks"
    return protocol.upper()


def _cache_file(cache_path: Optional[Path] = None) -> Path:
    return Path(cache_path) if cache_path else app_data_dir() / "subscription_cache.json"


def _load_cache(cache_path: Optional[Path] = None) -> dict[str, dict[str, Any]]:
    path = _cache_file(cache_path)
    try:
        text = path.read_text(encoding="utf-8")
        data = vault.unseal_json(text, path.parent)
    except Exception:  # noqa: BLE001 - cache is best effort
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def _save_cache(
    url: str, body: str, cache_path: Optional[Path] = None
) -> None:
    path = _cache_file(cache_path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        cache = _load_cache(path)
        cache[url] = {"body": body, "ts": time.time()}
        sealed = vault.seal_json(cache, path.parent)
        temp = path.with_suffix(".tmp")
        temp.write_text(sealed, encoding="utf-8")
        temp.replace(path)
    except Exception:  # noqa: BLE001 - cache is best effort
        pass


def cached_text(
    url: str, cache_path: Optional[Path] = None, allow_stale: bool = True
) -> Optional[str]:
    entry = _load_cache(cache_path).get((url or "").strip())
    if not isinstance(entry, dict):
        return None
    body = entry.get("body")
    if not isinstance(body, str) or not body.strip():
        return None
    if not allow_stale:
        try:
            ts = float(entry.get("ts", 0))
        except (TypeError, ValueError):
            return None
        if not (0 <= time.time() - ts <= CACHE_MAX_AGE):
            return None
    return body


def fetch(sub_url: str, cache_path: Optional[Path] = None) -> list[VpnServer]:
    """Download a subscription; on failure use the last successful body.

    Under heavy filtering the subscription host is often blocked or its DNS
    poisoned, while the servers themselves keep working. Keeping a sealed
    last-good copy lets the app refresh from cache instead of showing an
    empty list. Only non-empty successful downloads replace the cache.
    """
    try:
        text = _download_text(sub_url)
    except (ValueError, OSError, urllib.error.URLError):
        fallback = cached_text(sub_url, cache_path)
        if fallback is not None:
            return parse_content(fallback)
        raise
    if text.strip():
        _save_cache(sub_url.strip(), text, cache_path)
    return parse_content(text)


def _pinned_https_get(
    url: str, ip: str, timeout: float
) -> tuple[int, dict[str, str], bytes]:
    """HTTPS GET pinned to an IP resolved over DoH; Host/SNI stay the domain.

    Uses ``http.client.HTTPResponse`` for proper HTTP/1.1 framing (chunked
    transfer encoding, Content-Length, gzip) while the TCP socket itself is
    opened to the pinned IP.
    """
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or 443
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    host_header = host if port == 443 else f"{host}:{port}"
    context = ssl.create_default_context()
    with socket.create_connection((ip, port), timeout=timeout) as raw:
        raw.settimeout(timeout)
        with context.wrap_socket(raw, server_hostname=host) as tls:
            request = (
                f"GET {path} HTTP/1.1\r\nHost: {host_header}\r\n"
                "User-Agent: SchnellVPN-Windows/0.1\r\n"
                "Accept: */*\r\nConnection: close\r\n\r\n"
            )
            tls.sendall(request.encode("ascii"))
            tls.settimeout(timeout)
            response = http.client.HTTPResponse(tls)
            try:
                response.begin()
                status = response.status
                headers = {
                    str(name).lower(): str(value)
                    for name, value in response.getheaders()
                }
                body = response.read(MAX_BYTES + 64 * 1024)
            finally:
                try:
                    response.close()
                except Exception:  # noqa: BLE001 - socket may already be gone
                    pass
    if headers.get("content-encoding", "").strip().lower() == "gzip" and body:
        try:
            body = gzip.decompress(body)
        except (OSError, EOFError):
            pass
    return status, headers, body


def _download_text(url: str) -> str:
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),  # subscription is fetched directly
        _NoRedirect(),
    )
    current = url.strip()
    for _ in range(MAX_REDIRECTS + 1):
        if not current.lower().startswith(("http://", "https://")):
            raise ValueError("Only http/https links are supported")
        parts = urllib.parse.urlsplit(current)
        host = parts.hostname or ""
        port = parts.port or (443 if parts.scheme == "https" else 80)

        # Prefer a DoH-pinned https connection so a poisoned ISP resolver
        # cannot break fetching while the subscription host itself is reachable.
        data: Optional[bytes] = None
        if parts.scheme == "https" and host:
            ip = resolve_ipv4_resilient(host)
            if ip:
                try:
                    status, headers, body = _pinned_https_get(current, ip, 15)
                except (OSError, ssl.SSLError, http.client.HTTPException):
                    status, headers, body = 0, {}, b""
                if 300 <= status <= 399 and headers.get("location"):
                    current = urllib.parse.urljoin(current, headers["location"])
                    continue
                if 200 <= status < 300:
                    if len(body) > MAX_BYTES:
                        raise ValueError("Subscription is too large")
                    data = body
                # A non-2xx pinned reply (CDN / fingerprint / host policy) falls
                # through to the standard opener before giving up.

        if data is None:
            request = urllib.request.Request(
                current, headers={"User-Agent": "SchnellVPN-Windows/0.1"}
            )
            try:
                response = opener.open(request, timeout=15)
            except urllib.error.HTTPError as exc:
                if 300 <= exc.code <= 399:
                    location = exc.headers.get("Location")
                    if not location:
                        raise ValueError("Redirect without Location") from exc
                    current = urllib.parse.urljoin(current, location)
                    continue
                raise ValueError(f"HTTP {exc.code}") from exc
            except urllib.error.URLError as exc:
                raise ValueError(f"Network error: {exc.reason}") from exc

            with response:
                if not 200 <= response.status < 300:
                    raise ValueError(f"HTTP {response.status}")
                data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("Subscription is too large")

        return data.decode("utf-8", "replace")
    raise ValueError("Too many redirects")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001
        return None
