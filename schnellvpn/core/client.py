"""High-level tunnel controller used by the UI."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .bootstrap_dns import resolve_ipv4_resilient
from .config import HTTP_PORT, SOCKS_PORT, build_config
from .killswitch import KillSwitch
from .links import LinkError, endpoint_of, is_info_link
from .netprobe import probe_heavy as _probe_heavy
from .netprobe import (
    HEAVY_TIMEOUT_MS,
    WARMUP_MS,
    domestic_available,
    free_port,
    free_port_pair,
    internet_available,
    port_is_free,
    probe_http_proxy,
    probe_https_proxy,
    probe_with_latency,
    public_ip,
    tcp_reachable,
)
from .runner import XrayError, XrayProcess
from .sysproxy import SystemProxy, restore_stale


class TunnelError(RuntimeError):
    def __init__(self, key: str, detail: str = ""):
        super().__init__(detail or key)
        self.key = key
        self.detail = detail


class TunnelClient:
    def __init__(self, data_dir: Optional[Path] = None):
        self.runner = XrayProcess(data_dir=data_dir)
        self.proxy = SystemProxy(SOCKS_PORT + 1, data_dir=data_dir)
        self.kill_switch = KillSwitch(data_dir=data_dir)
        self.connected = False
        self.stats_port: Optional[int] = None
        # True while the tunnel is system-wide (TUN adapter). The WinINET
        # system proxy is skipped in that mode.
        self.tun_active = False
        # Ports actually in use. They normally match the settings and can move
        # to the next free pair when another program owns the preferred ports.
        self.socks_port = SOCKS_PORT
        self.http_port = HTTP_PORT

    @property
    def running(self) -> bool:
        return self.runner.running

    @property
    def stats_server(self) -> str:
        return f"127.0.0.1:{self.stats_port}" if self.stats_port else ""

    @staticmethod
    def _fallback_pair(
        socks_port: int, http_port: int
    ) -> Optional[tuple[int, int]]:
        """Next free SOCKS/HTTP pair next to the requested one.

        HTTP must stay SOCKS + 1 because the Linux system proxy derives the
        SOCKS port as http_port - 1.
        """
        if http_port == socks_port + 1:
            return free_port_pair(socks_port + 1)
        if port_is_free(http_port):
            alt = free_port(socks_port + 1)
            if alt is not None and alt != socks_port:
                return alt, http_port
        return None

    @staticmethod
    def _port_busy(exc: BaseException) -> bool:
        return "already in use" in str(exc)

    def connect(
        self,
        link: str,
        socks_port: int = SOCKS_PORT,
        http_port: int = HTTP_PORT,
        use_system_proxy: bool = True,
        probe_timeout: int = 15000,
        tun: bool = False,
        heavy: bool = False,
    ) -> int:
        if self.runner.running:
            if self.kill_switch.active:
                # Trader recovery: drop the dead core but keep the firewall /
                # dead-proxy protection until this new attempt succeeds.
                self.runner.stop()
            else:
                self.disconnect()
        if is_info_link(link):
            raise TunnelError("invalid_url", "Informational .info servers cannot be used")

        # Resolve the node once, then pin the IP in the outbound. Under heavy
        # filtering the OS resolver is poisoned or blocked and Xray's UDP DNS
        # is hijacked, so DoH (via IP-literal endpoints) and a last-known-good
        # cache are tried before relying on the system resolver. Pinning keeps
        # SNI/Host untouched, so TLS/Reality keep working.
        endpoint = endpoint_of(link)

        # "Do I have internet?" must not mean "can I reach 1.1.1.1:443".
        # Under severe Iranian filtering every foreign probe is blackholed
        # while the VPN node itself (often an Iranian IP) is reachable, and
        # Android only checks the OS network capability. Treat a reachable
        # node or any domestic site as a usable uplink too, otherwise Windows
        # refused to even start Xray with "no internet" for configs that work
        # fine in Happ and on Android.
        if not self.kill_switch.active and not internet_available():
            node_reachable = bool(
                endpoint and tcp_reachable(endpoint[0], endpoint[1], 1.5)
            )
            if not node_reachable and not domestic_available():
                raise TunnelError("no_internet")

        resolved = resolve_ipv4_resilient(endpoint[0]) if endpoint else None

        socks, http = socks_port, http_port
        fallback_checked = False
        api_port = socks + 2
        while True:
            api_port = free_port(socks + 2) or (socks + 3)
            try:
                config = build_config(
                    link, socks, http, api_port, resolved_address=resolved, tun=tun
                )
            except LinkError as exc:
                raise TunnelError("invalid_url", str(exc)) from exc

            try:
                self.runner.start(
                    config,
                    wait_ports=[socks, http, api_port],
                    timeout=12,
                )
            except XrayError as exc:
                # A foreign program holds the requested port (our own stale
                # core is already cleaned up inside start()). Move to the next
                # free pair instead of making the user hunt for the process.
                if self._port_busy(exc) and not fallback_checked:
                    fallback_checked = True
                    pair = self._fallback_pair(socks_port, http_port)
                    if pair is not None and pair != (socks, http):
                        socks, http = pair
                        continue
                raise TunnelError("xray_error", str(exc)) from exc
            break

        self.socks_port, self.http_port = socks, http

        # Split the 15 s connect budget: up to 9 s warms a cold tunnel
        # unmeasured (the first request pays for the fresh mux link plus the
        # remote-side TLS handshake), then the number returned is a second,
        # steady-state request on the warm link. Small budgets keep the old
        # single-phase liveness behavior, where the first endpoint takes the
        # whole budget.
        warmup = WARMUP_MS if probe_timeout >= 12000 else 0
        latency = probe_with_latency(socks, probe_timeout, warmup_ms=warmup)
        if latency is None:
            detail = self.runner.logs(3000).strip()
            self.runner.stop()
            raise TunnelError("probe_failed", detail)

        if heavy:
            # National / filtered mode: require two real HTTPS body downloads
            # (several KB each) through the tunnel before declaring success.
            heavy_latency = _probe_heavy(socks, HEAVY_TIMEOUT_MS)
            if heavy_latency is None:
                detail = self.runner.logs(3000).strip()
                self.runner.stop()
                raise TunnelError("probe_failed", detail)
            latency = heavy_latency

        # The socks probe above warmed the mux link; 8 s is a safety net for
        # the (rare) case where the idle link was closed in between.
        if probe_http_proxy(http, 8000) is None:
            self.runner.stop()
            raise TunnelError("proxy_probe_failed")

        # Plain http:// can pass while every https:// page hangs (a stale core
        # on the local ports, blocked remote egress, DPI). Verify the path a
        # browser actually uses before telling the user the tunnel works.
        if probe_https_proxy(http, 8000) is None:
            detail = self.runner.logs(3000).strip()
            self.runner.stop()
            raise TunnelError("https_probe_failed", detail)

        self.stats_port = api_port
        self.proxy.port = http
        # TUN already tunnels every app system-wide (including those that
        # ignore the WinINET proxy), so the system proxy is redundant.
        if tun:
            self.tun_active = True
        else:
            self.tun_active = False
            if use_system_proxy and not self.proxy.enable():
                # The tunnel works, but Windows traffic still bypasses it, so the
                # user's browser would keep failing while the UI says connected.
                self.proxy.disable()
                self.runner.stop()
                self.stats_port = None
                raise TunnelError("system_proxy_failed")
        self.connected = True
        return latency

    def disconnect(self) -> None:
        self.stats_port = None
        try:
            self.kill_switch.disable()
        finally:
            try:
                self.proxy.disable()
            finally:
                self.runner.stop()
                self.tun_active = False
                self.connected = False

    def blackhole(self, socks_port: int = SOCKS_PORT, http_port: int = HTTP_PORT) -> None:
        """Drop the tunnel while keeping the whole system cut off.

        Used by Trader mode when the tunnel fails: no packet may leak through
        the real IP until a fresh connect succeeds.  On Windows with elevation
        the firewall blocks all outbound traffic except the bundled core; in
        every case the system proxy stays pointed at the now-dead local port.
        """
        self.stats_port = None
        self.kill_switch.enable()
        self.proxy.port = http_port
        try:
            self.proxy.enable()
        except Exception:  # noqa: BLE001 - firewall may already cover this
            pass
        try:
            self.runner.stop()
        finally:
            self.tun_active = False
            self.connected = False

    def probe(self, socks_port: int = SOCKS_PORT, timeout_ms: int = 4000) -> Optional[int]:
        return probe_with_latency(socks_port, timeout_ms)

    def verify_public_ip(
        self, timeout: float = 6.0
    ) -> tuple[Optional[str], Optional[str]]:
        """(tunnel egress IP, direct egress IP); either side may be None.

        Both are best effort: the tunnel side goes through the local HTTP
        inbound (the address the tunnel egresses from), the direct side uses
        raw sockets that bypass the WinINET system proxy (the address a
        bypassing app would still show). The connect flow already proved the
        tunnel carries data; this only adds an egress address the UI can
        compare against what the user sees.
        """
        tunnel_ip = (
            public_ip(timeout=timeout, proxy_port=self.http_port)
            if self.http_port
            else None
        )
        return tunnel_ip, public_ip(timeout=timeout)

    def logs(self, max_bytes: int = 20000) -> str:
        return self.runner.logs(max_bytes)

    @staticmethod
    def restore_stale_proxy() -> bool:
        return restore_stale()

    @staticmethod
    def restore_stale_killswitch(data_dir: Optional[Path] = None) -> bool:
        return KillSwitch(data_dir).restore_stale()
