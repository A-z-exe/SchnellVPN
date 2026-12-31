"""Pick the best server for smart connect and failover.

The ranking mirrors the table sort: a measured data-flow delay beats a bare
TCP/TLS ping, servers with no measurement go last, and ties keep the list
order stable by name.

Informational ``.info`` servers (``info.*`` / ``*.info``) are **excluded**
from the automatic ranking entirely: the app must never connect to them, not
even when they are the only entries in the list. Display order in the table
sorts separately and keeps those informational rows at the top.
"""

from __future__ import annotations

from typing import Callable, Iterable, Mapping, Optional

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
    prefer: Optional[Callable[[VpnServer], bool]] = None,
) -> list[VpnServer]:
    """Best first; servers in `exclude` (already failed) are left out.

    ``prefer`` lets Mr. Network put compatible exits (relay / domain fronting
    / CDN transports) ahead of the rest when the national whitelist network is
    detected.  It only reorders; it never drops a server.
    """
    skipped = exclude or set()
    candidates = [
        s for s in servers if s.link and s.id not in skipped and not s.is_info
    ]

    def key(server: VpnServer):
        score = server_score(server, pings, delays)
        return (
            0 if (prefer is not None and prefer(server)) else (1 if prefer is not None else 0),
            score is None,
            score if score is not None else 0,
            server.name.lower(),
            server.id,
        )

    return sorted(candidates, key=key)
