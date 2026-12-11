"""Pick the best server for smart connect and failover.

The ranking mirrors the table sort: a measured data-flow delay beats a bare
TCP/TLS ping, servers with no measurement go last, and ties keep the list
order stable by name.

Pinned servers (link contains ``info.``) are **demoted to the end** of the
automatic ranking: the network check (smart connect / Mr. Network) must not
pick an ``.info`` domain while a plain server is available. They are still
returned when nothing else is reachable, so the assistant prefers connecting
through a pinned exit over giving up entirely. Display order in the table
sorts separately and keeps pinned servers at the top.
"""

from __future__ import annotations

from typing import Iterable, Mapping, Optional

from .models import VpnServer


def server_score(
    server: VpnServer,
    pings: Mapping[int, Optional[int]],
    delays: Mapping[int, Optional[int]],
) -> Optional[int]:
    delay = delays.get(server.id)
    if delay is not None:
        return delay
    return pings.get(server.id)


def rank_servers(
    servers: Iterable[VpnServer],
    pings: Mapping[int, Optional[int]],
    delays: Mapping[int, Optional[int]],
    exclude: Optional[set] = None,
) -> list[VpnServer]:
    """Best first; servers in `exclude` (already failed) are left out."""
    skipped = exclude or set()
    candidates = [s for s in servers if s.link and s.id not in skipped]

    def key(server: VpnServer):
        score = server_score(server, pings, delays)
        # Pinned `info.` servers are demoted last: the network check never
        # picks them while any plain server is available.
        return (
            server.pinned,
            score is None,
            score if score is not None else 0,
            server.name.lower(),
            server.id,
        )

    return sorted(candidates, key=key)
