"""Real data-flow probes and latency measurement.

A TCP connect only proves the server port is reachable; it says nothing about
whether the config actually carries traffic. These helpers push a real HTTP
request through the local SOCKS inbound, exactly like the Android client.
"""

from __future__ import annotations

import ipaddress
import socket
import ssl
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from urllib.parse import urlsplit

from .links import endpoint_of, is_info_link, is_local_host, security_of, server_name_of


def resolve_ipv4(host: str, timeout: float = 2.0) -> Optional[str]:
    """Resolve ``host`` with the OS resolver, hard-capped at ``timeout``.

    Xray's built-in resolver only knows the servers in ``dns.servers``; some
    ccTLDs (notably ``.ir``) answer NXDOMAIN there while the local resolver has
    the record. ``getaddrinfo`` can block for seconds on a broken network, so it
    runs in a daemon thread and this call never waits longer than ``timeout``.
    """
    host = (host or "").strip()
    if not host:
        return None
    try:
        ipaddress.ip_address(host)
        return None  # already an IP literal
    except ValueError:
        pass

    result: list[str] = []

    def _work() -> None:
        try:
            infos = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
        except OSError:
            return
        for info in infos:
            address = info[4][0]
            if address:
                result.append(address)
                return

    worker = threading.Thread(target=_work, name="schnellvpn-dns", daemon=True)
    worker.start()
    worker.join(timeout)
    return result[0] if result else None

# Latency probes use the smallest possible response (204 No Content) and
# prefer plain HTTP where TLS adds a full handshake to the measured time.
# Order matters: the first reachable endpoint wins, so cheap ones come first.
# Plain and TLS endpoints are interleaved on purpose: many VPN servers drop
# port 80, and when every http:// endpoint was tried first a single blocked
# path could burn the whole budget and report a working server as "no delay".
HTTP_ENDPOINTS = (
    "http://cp.cloudflare.com/generate_204",
    "https://cp.cloudflare.com/generate_204",
    "http://1.1.1.1/",
    "https://www.gstatic.com/generate_204",
    "http://neverssl.com/",
    "https://www.google.com/generate_204",
    "https://www.wikipedia.org/",
    "https://www.microsoft.com/",
    "https://www.apple.com/library/test/success.html",
    "http://detectportal.firefox.com/success.txt",
)
# Plain HTTP so a TLS-blocking server is not reported as a broken inbound.
PROXY_ENDPOINTS = (
    "http://cp.cloudflare.com/generate_204",
    "http://neverssl.com/",
    "http://detectportal.firefox.com/success.txt",
)
# Real https destinations for the strict check. The first host is a cheap,
# widely reachable endpoint; the next are what people actually open.
HTTPS_ENDPOINTS = (
    "www.gstatic.com",
    "www.youtube.com",
    "www.wikipedia.org",
    "www.google.com",
    "www.microsoft.com",
)
# Heavy probes used when the user explicitly enables the national-network mode
# (or filtering is detected): real HTTPS bodies of several kilobytes must flow
# twice before an exit is trusted, not just a status line.
HEAVY_ENDPOINTS = (
    "https://speed.cloudflare.com/__down?bytes=32768",
    "https://speed.cloudflare.com/__down?bytes=16384",
    "https://www.cloudflare.com/",
    "https://www.wikipedia.org/",
    "https://www.microsoft.com/",
)
HEAVY_TIMEOUT_MS = 12000
HEAVY_MIN_BYTES = 8192
HEAVY_MIN_SUCCESSES = 2
# A real HTTP round trip is slower than a bare ping; keep the ceiling honest
# but low enough that a sluggish endpoint cannot inflate every server's score.
# These are used for bare handshakes (a fast, bounded operation). A full HTTP
# exchange through a remote also pays the tunnel's RTT several times, so it
# gets its own, larger budget: a 600 ms slice made almost every probe on
# Windows report "no measurement", which is worse than a slightly slower one.
MAX_PING_MS = 1200
PROBE_SLICE_MS = 1500
# Warm-up budget for a cold tunnel. The first request through a fresh link
# pays for the mux setup plus the remote-side TLS handshake; on a congested
# path that takes ~9 s, while the *second* request rides the warm link and is
# a normal steady-state round trip. Cold-start probes (connect, delay table)
# spend this budget only to prove data flows, then measure the second request
# so the displayed number is not a cold-start cost.
WARMUP_MS = 9000


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < count:
        chunk = sock.recv(count - len(chunks))
        if not chunk:
            raise OSError("connection closed")
        chunks.extend(chunk)
    return bytes(chunks)


def _read_head(sock: socket.socket, limit: int = 4096) -> bytes:
    """Read a full HTTP response head, including the blank line that ends it.

    A CONNECT tunnel hands the socket to TLS right after that blank line; if the
    trailing CRLF is left in the buffer, the TLS handshake reads it as a record
    header and every https check fails with "wrong version number".
    """
    head = bytearray()
    while not head.endswith(b"\r\n\r\n"):
        if len(head) >= limit:
            break
        chunk = sock.recv(1)
        if not chunk:
            break
        head.extend(chunk)
    return bytes(head)


def _status_code(head: bytes) -> Optional[int]:
    fields = head.split(b"\r\n", 1)[0].split()
    if len(fields) < 2 or not fields[0].startswith(b"HTTP/"):
        return None
    try:
        return int(fields[1])
    except ValueError:
        return None


def socks5_connect(
    host: str,
    port: int,
    socks_port: int = 10808,
    timeout: float = 3.0,
    socks_host: str = "127.0.0.1",
) -> socket.socket:
    sock = socket.create_connection((socks_host, socks_port), timeout=timeout)
    try:
        sock.settimeout(timeout)
        sock.sendall(b"\x05\x01\x00")
        if _recv_exact(sock, 2) != b"\x05\x00":
            raise OSError("SOCKS auth rejected")
        host_bytes = host.encode("idna")
        request = (
            b"\x05\x01\x00\x03"
            + bytes([len(host_bytes)])
            + host_bytes
            + struct.pack(">H", port)
        )
        sock.sendall(request)
        reply = _recv_exact(sock, 4)
        if reply[0] != 5 or reply[1] != 0:
            raise OSError(f"SOCKS connect failed (code {reply[1]})")
        address_type = reply[3]
        if address_type == 1:
            _recv_exact(sock, 4)
        elif address_type == 3:
            _recv_exact(sock, _recv_exact(sock, 1)[0])
        elif address_type == 4:
            _recv_exact(sock, 16)
        else:
            raise OSError("bad SOCKS address type")
        _recv_exact(sock, 2)
        return sock
    except Exception:
        sock.close()
        raise


def _http_get_through_socks(
    url: str, socks_port: int, timeout: float, min_body_bytes: int = 0
) -> Optional[int]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query

    started = time.monotonic()
    deadline = started + timeout
    sock = socks5_connect(host, port, socks_port, timeout)
    try:
        if parts.scheme == "https":
            context = ssl.create_default_context()
            sock = context.wrap_socket(sock, server_hostname=host)
        sock.settimeout(timeout)
        request = (
            f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
            "User-Agent: SchnellVPN-Windows\r\nConnection: close\r\n\r\n"
        )
        sock.sendall(request.encode("ascii"))
        code = _status_code(_read_head(sock))
        if code is None:
            return None
        if min_body_bytes > 0:
            if not 200 <= code < 300:
                return None
            received = 0
            while received < min_body_bytes:
                left = deadline - time.monotonic()
                if left <= 0:
                    break
                sock.settimeout(max(0.05, left))
                chunk = sock.recv(4096)
                if not chunk:
                    break
                received += len(chunk)
            if received < min_body_bytes:
                return None
            return max(1, int((time.monotonic() - started) * 1000))
        if 200 <= code < 400:
            return max(1, int((time.monotonic() - started) * 1000))
        return None
    finally:
        sock.close()


def probe_with_latency(
    socks_port: int = 10808,
    timeout_ms: int = 1200,
    slice_ms: Optional[int] = None,
    warmup_ms: int = 0,
) -> Optional[int]:
    """Real request through the tunnel; total time never exceeds timeout_ms.

    Only a full HTTP exchange counts. A bare TCP/SOCKS connect is not proof of
    a working tunnel: a dead remote can still accept the dial and answer the
    SOCKS handshake while no data ever flows.

    `slice_ms` caps the time spent on a single endpoint. The delay test uses a
    short slice for a snappy number; the connection monitor passes a larger
    one so a slow-but-working server is not mistaken for a dead tunnel.

    When no slice is requested, the *first* endpoint may take the whole
    remaining budget: it pays for the fresh mux link and the remote-side
    TLS handshake, which on a congested path can take ~9 s while every
    later request rides the warm link. Capping it at the default 1.5 s
    slice made working slow servers report "no connection" at connect time.

    With `warmup_ms > 0` (and no slice) the budget is split in two phases.
    Phase 1 warms the tunnel without timing anything: the first endpoint
    keeps the full warm-up budget, later endpoints keep the cap. Phase 2
    times a second request on the endpoint that just answered, so the
    returned number is a steady-state round trip instead of the cold-start
    cost. If no endpoint answers inside the warm-up budget the tunnel is
    dead and the probe returns None rather than a warm-up time.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    cap = (slice_ms if slice_ms is not None else PROBE_SLICE_MS) / 1000

    if warmup_ms > 0 and slice_ms is None:
        warm_deadline = time.monotonic() + min(warmup_ms, timeout_ms) / 1000
        warmed_url: Optional[str] = None
        for index, url in enumerate(HTTP_ENDPOINTS):
            left = warm_deadline - time.monotonic()
            if left < 0.2:
                break
            per = left if index == 0 else min(left, cap)
            try:
                if _http_get_through_socks(url, socks_port, per) is not None:
                    warmed_url = url
                    break
            except (OSError, ssl.SSLError, ValueError):
                continue
        if warmed_url is None:
            # Nothing answered inside the warm-up budget: the tunnel does not
            # carry data. Report it as dead, not as slow.
            return None
        attempts = 2
        while attempts > 0:
            left = deadline - time.monotonic()
            if left < 0.35:
                break
            try:
                latency = _http_get_through_socks(warmed_url, socks_port, left)
            except (OSError, ssl.SSLError, ValueError):
                latency = None
            if latency is not None:
                return latency
            attempts -= 1
        return None

    for index, url in enumerate(HTTP_ENDPOINTS):
        left = deadline - time.monotonic()
        if left < 0.35:
            break
        if index == 0 and slice_ms is None:
            per = left
        else:
            per = min(left, cap)
        try:
            latency = _http_get_through_socks(url, socks_port, per)
            if latency is not None:
                return latency
        except (OSError, ssl.SSLError, ValueError):
            continue
    return None


def probe(socks_port: int = 10808, timeout_ms: int = 1200) -> bool:
    return probe_with_latency(socks_port, timeout_ms) is not None


def probe_heavy(
    socks_port: int = 10808, timeout_ms: int = HEAVY_TIMEOUT_MS
) -> Optional[int]:
    """Heavy real-traffic check for the national / filtered network mode.

    Downloads real HTTPS response bodies of at least ``HEAVY_MIN_BYTES`` from
    ``HEAVY_ENDPOINTS`` and only succeeds after ``HEAVY_MIN_SUCCESSES`` such
    exchanges, so a half-working path that opens a socket or returns headers
    without carrying data is rejected. The total time never exceeds
    ``timeout_ms``.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    successes = 0
    for url in HEAVY_ENDPOINTS:
        left = deadline - time.monotonic()
        if left < 0.5:
            break
        per = min(left, 5.0)
        try:
            latency = _http_get_through_socks(
                url, socks_port, per, min_body_bytes=HEAVY_MIN_BYTES
            )
        except (OSError, ssl.SSLError, ValueError):
            latency = None
        if latency is not None:
            successes += 1
            if successes >= HEAVY_MIN_SUCCESSES:
                return latency
    return None


def _http_get_via_proxy(url: str, proxy_port: int, timeout: float) -> Optional[int]:
    """Plain HTTP request through the local Xray HTTP inbound.

    Browsers talk to that port with absolute-URI GETs and CONNECT; this mirrors
    the absolute-URI path so a dead HTTP inbound is caught before the app says
    "connected".
    """
    parts = urlsplit(url)
    host = parts.hostname or ""
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    started = time.monotonic()
    with socket.create_connection(("127.0.0.1", proxy_port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        request = (
            f"GET {url} HTTP/1.1\r\nHost: {host}\r\n"
            "User-Agent: SchnellVPN-Windows\r\nConnection: close\r\n\r\n"
        )
        sock.sendall(request.encode("ascii"))
        code = _status_code(_read_head(sock))
        if code is not None and 200 <= code < 400:
            return max(1, int((time.monotonic() - started) * 1000))
        return None


def _https_via_proxy(
    host: str, port: int, proxy_port: int, timeout: float
) -> Optional[int]:
    """CONNECT + TLS handshake through the HTTP inbound, like an https page."""
    started = time.monotonic()
    with socket.create_connection(("127.0.0.1", proxy_port), timeout=timeout) as sock:
        sock.settimeout(timeout)
        sock.sendall(
            (
                f"CONNECT {host}:{port} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n\r\n"
            ).encode("ascii")
        )
        code = _status_code(_read_head(sock))
        if code is None or not 200 <= code < 300:
            return None
        context = ssl.create_default_context()
        with context.wrap_socket(sock, server_hostname=host) as tls:
            tls.do_handshake()
        return max(1, int((time.monotonic() - started) * 1000))


def probe_http_proxy(proxy_port: int = 10809, timeout_ms: int = 4000) -> Optional[int]:
    """Real request through the HTTP inbound, like a browser would make.

    Plain-HTTP absolute URIs are tried first; some servers drop port 80
    entirely, so an https CONNECT (the path every https page takes) counts too.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    for url in PROXY_ENDPOINTS:
        left = deadline - time.monotonic()
        if left < 0.35:
            break
        try:
            latency = _http_get_via_proxy(url, proxy_port, min(left, 8.0))
            if latency is not None:
                return latency
        except (OSError, ValueError):
            continue
    for host in ("cp.cloudflare.com", "www.gstatic.com"):
        left = deadline - time.monotonic()
        if left < 0.5:
            break
        try:
            latency = _https_via_proxy(host, 443, proxy_port, min(left, 8.0))
            if latency is not None:
                return latency
        except (OSError, ssl.SSLError, ValueError):
            continue
    return None


def probe_https_proxy(proxy_port: int = 10809, timeout_ms: int = 3000) -> Optional[int]:
    """CONNECT + a real TLS handshake, the path every https page takes.

    A tunnel can carry plain http:// traffic while every https:// page hangs
    (broken remote egress, a stale core on the local ports, DPI on the server).
    The app must not call that "data verified", so this check runs separately
    from the plain-HTTP probe.
    """
    deadline = time.monotonic() + timeout_ms / 1000
    for host in HTTPS_ENDPOINTS:
        left = deadline - time.monotonic()
        if left < 0.5:
            break
        try:
            latency = _https_via_proxy(host, 443, proxy_port, min(left, 8.0))
            if latency is not None:
                return latency
        except (OSError, ssl.SSLError, ValueError):
            continue
    return None


def _sanitize(ms: int) -> Optional[int]:
    return ms if 1 <= ms <= MAX_PING_MS else None


def tcp_ping(host: str, port: int, timeout: float = 1.0) -> Optional[int]:
    started = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            pass
        return _sanitize(max(1, int((time.monotonic() - started) * 1000)))
    except OSError:
        return None


def handshake_ping(
    host: str,
    port: int,
    server_name: Optional[str],
    timeout: float = 1.0,
) -> Optional[int]:
    started = time.monotonic()
    try:
        raw = socket.create_connection((host, port), timeout=timeout)
    except OSError:
        return None
    try:
        raw.settimeout(timeout)
        context = ssl.create_default_context()
        with context.wrap_socket(raw, server_hostname=server_name or host) as tls:
            tls.do_handshake()
        return _sanitize(int((time.monotonic() - started) * 1000))
    except (OSError, ssl.SSLError):
        return None
    finally:
        try:
            raw.close()
        except OSError:
            pass


def ping_link(link: str) -> Optional[int]:
    if is_info_link(link):
        return None
    endpoint = endpoint_of(link)
    if not endpoint:
        return None
    host, port = endpoint
    if is_local_host(host):
        return 0
    security = security_of(link)
    if security in ("tls", "reality"):
        return handshake_ping(host, port, server_name_of(link)) or tcp_ping(host, port)
    return tcp_ping(host, port)


def ping_all(links: list[str], concurrency: int = 8) -> list[Optional[int]]:
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        return list(pool.map(ping_link, links))


# Several independent anycast/global endpoints on different ports: blocking
# 1.1.1.1:443 alone must not make an open internet look like the national
# whitelist (which would push users onto relay-only configs needlessly).
FOREIGN_PROBES = (
    ("1.1.1.1", 443),
    ("8.8.8.8", 53),
    ("1.1.1.1", 80),
    ("8.8.8.8", 443),
    ("9.9.9.9", 443),
    ("9.9.9.9", 53),
    ("208.67.222.222", 443),
    ("94.140.14.14", 443),
    ("4.2.2.1", 53),
    ("8.26.56.26", 53),
    ("64.6.64.6", 53),
    ("1.0.0.1", 443),
)


def tcp_reachable(host: str, port: int, timeout: float = 1.5) -> bool:
    """True when a plain TCP handshake to ``host:port`` succeeds in time."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _any_tcp_reachable(targets, timeout: float) -> bool:
    """Probe every target concurrently; return on the first success.

    The old sequential loop could spend 12 x 1.5 s = 18 s under filtering
    before deciding there was "no internet", stalling the connect button.
    A shared event bounds the whole check to one ``timeout``.
    """
    done = threading.Event()

    def worker(host: str, port: int) -> None:
        if tcp_reachable(host, port, timeout):
            done.set()

    for host, port in targets:
        threading.Thread(
            target=worker,
            args=(host, port),
            daemon=True,
            name="schnellvpn-netprobe",
        ).start()
    return done.wait(max(0.05, timeout))


def internet_available(timeout: float = 1.5) -> bool:
    return _any_tcp_reachable(FOREIGN_PROBES, timeout)


# Domestic sites that stay reachable on the national (whitelist) network.
DOMESTIC_HOSTS = (
    "www.aparat.com",
    "www.digikala.com",
    "www.snapp.ir",
    "www.torob.com",
    "www.balad.ir",
)


def _domestic_host_reachable(host: str, deadline: float, timeout: float) -> bool:
    left = deadline - time.monotonic()
    if left < 0.1:
        return False
    if tcp_reachable(host, 443, min(left, timeout)):
        return True
    # If the OS resolver is poisoned/down, resolve over DoH/cache and dial
    # the resulting IP directly (the TLS SNI stays the domain name).
    left = deadline - time.monotonic()
    if left < 0.3:
        return False
    try:
        from .bootstrap_dns import resolve_ipv4_resilient

        ip = resolve_ipv4_resilient(host, timeout=min(1.5, left))
    except Exception:  # noqa: BLE001 - detection is best effort
        ip = None
    if not ip:
        return False
    left = deadline - time.monotonic()
    return left > 0.1 and tcp_reachable(ip, 443, min(left, timeout))


def domestic_available(timeout: float = 1.5) -> bool:
    """True when any domestic site answers (name or DoH-resolved IP).

    All hosts are probed concurrently and the whole check is bounded, so a
    blocked/poisoned resolver cannot stall national-network detection.
    """
    done = threading.Event()
    deadline = time.monotonic() + max(1.5, timeout * 2)

    def worker(host: str) -> None:
        if _domestic_host_reachable(host, deadline, timeout):
            done.set()

    for host in DOMESTIC_HOSTS:
        threading.Thread(
            target=worker,
            args=(host,),
            daemon=True,
            name="schnellvpn-domestic",
        ).start()
    return done.wait(max(0.05, deadline - time.monotonic()))


def network_mode(timeout: float = 1.5) -> str:
    """Classify the current uplink: ``open``, ``national`` or ``offline``.

    ``national`` means the domestic whitelist works but free endpoints do not;
    the UI then guides the user to Mr. Network and compatible (relay/CDN)
    configs.  Detection is best-effort and never raises.
    """
    try:
        if internet_available(timeout):
            return "open"
        if domestic_available(timeout):
            return "national"
    except Exception:  # noqa: BLE001 - detection must never break the UI
        pass
    return "offline"


# Best-effort public-IP providers; the check survives any one of them being
# down. Only valid addresses are accepted, so an error page can never
# masquerade as an IP.
IP_PROVIDERS = ("api.ipify.org", "ifconfig.me", "icanhazip.com", "ipinfo.io")


def _read_http_body(sock: socket.socket, limit: int = 4096) -> bytes:
    """Read a small response body that ends with the server's close."""
    buf = b""
    while len(buf) < limit:
        chunk = sock.recv(1024)
        if not chunk:
            break
        buf += chunk
        sep = buf.find(b"\r\n\r\n")
        if sep != -1 and len(buf) > sep + 4:
            break
    sep = buf.find(b"\r\n\r\n")
    if sep == -1:
        return b""
    return buf[sep + 4:]


def _https_ip_body(
    host: str, timeout: float, proxy_port: Optional[int] = None
) -> bytes:
    """GET https://host/ , through the local HTTP inbound when given."""
    request = (
        f"GET / HTTP/1.1\r\nHost: {host}\r\n"
        "User-Agent: SchnellVPN-Windows\r\nConnection: close\r\n\r\n"
    ).encode("ascii")
    if proxy_port is not None:
        with socket.create_connection(("127.0.0.1", proxy_port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(
                (
                    f"CONNECT {host}:443 HTTP/1.1\r\n"
                    f"Host: {host}:443\r\n\r\n"
                ).encode("ascii")
            )
            code = _status_code(_read_head(sock))
            if code is None or not 200 <= code < 300:
                return b""
            context = ssl.create_default_context()
            with context.wrap_socket(sock, server_hostname=host) as tls:
                tls.settimeout(timeout)
                tls.sendall(request)
                return _read_http_body(tls)
    with socket.create_connection((host, 443), timeout=timeout) as raw:
        raw.settimeout(timeout)
        context = ssl.create_default_context()
        with context.wrap_socket(raw, server_hostname=host) as tls:
            tls.settimeout(timeout)
            tls.sendall(request)
            return _read_http_body(tls)


def public_ip(timeout: float = 6.0, proxy_port: Optional[int] = None) -> Optional[str]:
    """Best-effort public IP, optionally through the local HTTP inbound.

    The proxy-bound value is the tunnel's egress address; the direct value
    (raw sockets bypass the WinINET system proxy on Windows) is what the
    user's own traffic shows when it does not use the proxy at all.
    """
    for host in IP_PROVIDERS:
        try:
            body = _https_ip_body(host, timeout, proxy_port)
        except (OSError, ssl.SSLError, ValueError):
            continue
        text = body.decode("ascii", "ignore").strip()
        try:
            ipaddress.ip_address(text)
        except ValueError:
            continue
        return text
    return None


def can_connect(port: int, host: str = "127.0.0.1", timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def free_port(preferred: int, attempts: int = 20) -> Optional[int]:
    """First free port at or above `preferred` that can be bound on loopback."""
    for port in range(preferred, preferred + attempts):
        if port > 65535:
            break
        if port_is_free(port):
            return port
    return None


def port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    """Can a server bind this loopback port right now?

    A bind is stricter than can_connect(): it also catches a port reserved by
    a socket that is not listening yet. That is the check the tunnel needs
    before handing a port pair to Xray.
    """
    if not 1 <= port <= 65535:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def free_port_pair(preferred: int, attempts: int = 40) -> Optional[tuple[int, int]]:
    """First free SOCKS/HTTP pair at or above `preferred`.

    The two ports stay adjacent (HTTP = SOCKS + 1) because the Linux system
    proxy derives the SOCKS port as http_port - 1. The stats port (SOCKS + 2)
    is included so the caller does not then have to hunt for a third port.

    This is the escape hatch for 10808 being taken by a foreign program
    (v2rayN, for example, listens there by default). Killing that process
    would be wrong, so the tunnel moves to the next free pair instead.
    """
    limit = min(preferred + attempts, 65533)
    for socks in range(preferred, limit):
        if (
            port_is_free(socks)
            and port_is_free(socks + 1)
            and port_is_free(socks + 2)
        ):
            return socks, socks + 1
    return None


def free_base_port(count: int, attempts: int = 20) -> Optional[int]:
    for candidate in range(attempts):
        base = 22000 + candidate * 1000
        if base + count + 8 > 65535:
            break
        sockets: list[socket.socket] = []
        try:
            for port in range(base, base + count):
                probe_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                probe_socket.bind(("127.0.0.1", port))
                sockets.append(probe_socket)
            return base
        except OSError:
            continue
        finally:
            for probe_socket in sockets:
                probe_socket.close()
    return None
