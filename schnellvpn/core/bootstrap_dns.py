"""Censorship-resistant bootstrap DNS for node hostnames.

During heavy filtering the ISP resolver is commonly poisoned (10.10.34.34
style block pages) or dropped entirely, while the node itself is still
reachable by IP. Xray's own DNS list (1.1.1.1:53, 8.8.8.8:53) is often
hijacked too. This module resolves a node domain once over HTTPS (DoH via
IP-literal endpoints, so no bootstrap DNS is needed), falls back to the OS
resolver and finally to a persisted last-known-good IPv4 cache. The result
is pinned into the outbound by ``config.build_config``; SNI/Host stay intact,
so TLS and Reality are unaffected.
"""

from __future__ import annotations

import ipaddress
import json
import os
import threading
import time
import urllib.request
from pathlib import Path
from typing import Optional
from urllib.parse import quote

from .netprobe import resolve_ipv4
from .runner import app_data_dir

# DoH endpoints addressed by IP literal: TLS certificates for 1.1.1.1 and
# 8.8.8.8 include the IP, and no system DNS is involved in reaching them.
DOH_ENDPOINTS = (
    ("1.1.1.1", "/dns-query?name={name}&type=A", {"Accept": "application/dns-json"}),
    ("8.8.8.8", "/resolve?name={name}&type=A", {"Accept": "application/json"}),
)
DOH_TIMEOUT = 2.0
TOTAL_TIMEOUT = 5.0
CACHE_MAX_AGE = 24 * 3600.0

_cache_lock = threading.Lock()


def valid_public_ipv4(value: object) -> Optional[str]:
    """Return a canonical globally routable IPv4 string, or None."""
    try:
        ip = ipaddress.IPv4Address(str(value).strip())
    except (ValueError, AttributeError):
        return None
    if (
        not ip.is_global
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
    ):
        return None
    return str(ip)


def parse_doh_answers(payload: str) -> Optional[str]:
    """Extract the first usable A record from a DoH JSON response."""
    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    answers = data.get("Answer")
    if not isinstance(answers, list):
        return None
    for answer in answers:
        if not isinstance(answer, dict):
            continue
        if answer.get("type") != 1:
            continue
        ip = valid_public_ipv4(answer.get("data"))
        if ip:
            return ip
    return None


def _doh_lookup(
    host: str, server: str, path_template: str, headers: dict[str, str], timeout: float
) -> Optional[str]:
    url = f"https://{server}" + path_template.format(name=quote(host, safe=""))
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "SchnellVPN-DNS/1.0",
            "Accept": "application/dns-json",
            **headers,
        },
    )
    # Never route the bootstrap lookup through a (possibly dead) system proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(64 * 1024)
    except Exception:  # noqa: BLE001 - any failure means "try the next source"
        return None
    return parse_doh_answers(body.decode("utf-8", "replace"))


def _cache_path(cache_path: Optional[Path]) -> Path:
    return Path(cache_path) if cache_path else app_data_dir() / "dns_cache.json"


def _load_cache(path: Path) -> dict[str, dict[str, object]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def _save_cache(path: Path, cache: dict[str, dict[str, object]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        pass


def _cached_ip(entry: object) -> Optional[str]:
    if not isinstance(entry, dict):
        return None
    return valid_public_ipv4(entry.get("ip"))


def _is_fresh(entry: object, now: float) -> bool:
    if not isinstance(entry, dict):
        return False
    try:
        ts = float(entry.get("ts", 0))
    except (TypeError, ValueError):
        return False
    return 0 <= now - ts <= CACHE_MAX_AGE


def resolve_ipv4_resilient(
    host: str,
    timeout: float = TOTAL_TIMEOUT,
    cache_path: Optional[Path] = None,
    use_cache: bool = True,
) -> Optional[str]:
    """Resolve ``host`` despite poisoned/blocked DNS.

    Order: fresh persisted cache -> DoH over IP-literal HTTPS -> OS resolver ->
    stale cached IP. Only globally routable IPv4 answers are ever accepted.
    """
    host = (host or "").strip()
    if not host:
        return None
    try:
        ipaddress.ip_address(host)
        return None  # IP literal: nothing to resolve or pin
    except ValueError:
        pass

    path = _cache_path(cache_path)
    now = time.time()
    cache: dict[str, dict[str, object]] = {}
    if use_cache:
        with _cache_lock:
            cache = _load_cache(path)
        entry = cache.get(host)
        if _is_fresh(entry, now):
            ip = _cached_ip(entry)
            if ip:
                return ip

    deadline = time.monotonic() + max(0.1, timeout)
    for server, template, headers in DOH_ENDPOINTS:
        left = deadline - time.monotonic()
        if left < 0.2:
            break
        ip = _doh_lookup(host, server, template, headers, min(DOH_TIMEOUT, left))
        if ip:
            _remember(host, ip, path, use_cache)
            return ip

    left = deadline - time.monotonic()
    if left >= 0.2:
        ip = valid_public_ipv4(resolve_ipv4(host, timeout=min(1.5, left)))
        if ip:
            _remember(host, ip, path, use_cache)
            return ip

    # Last resort: a previously verified address keeps working when DNS is
    # completely dead. The IP pin still keeps SNI/Host unchanged.
    return _cached_ip(cache.get(host)) if use_cache else None


def _remember(host: str, ip: str, path: Path, use_cache: bool) -> None:
    if not use_cache:
        return
    try:
        with _cache_lock:
            cache = _load_cache(path)
            cache[host] = {"ip": ip, "ts": time.time()}
            _save_cache(path, cache)
    except Exception:  # noqa: BLE001 - cache is best effort
        pass
