package com.schnellvpn.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerListOpsTest {

    private fun srv(id: Int, link: String, ping: Int? = null, source: String = "") =
        VpnServer(id, "🌐", "n$id", "VLESS", link, ping, source)

    private val urlA = "https://a.example/sub"
    private val urlB = "https://b.example/sub"

    @Test
    fun sortByPingPutsLowestFirstAndUnreachableLast() {
        val sorted = ServerListOps.sortByPing(
            listOf(srv(1, "l1", null), srv(2, "l2", 300), srv(3, "l3", 40), srv(4, "l4", null), srv(5, "l5", 120))
        )
        assertEquals(listOf("l3", "l5", "l2", "l1", "l4"), sorted.map { it.link })
    }

    @Test
    fun sortByPingIsStableForEqualPings() {
        val sorted = ServerListOps.sortByPing(listOf(srv(1, "a", 50), srv(2, "b", 50), srv(3, "c", 50)))
        assertEquals(listOf("a", "b", "c"), sorted.map { it.link })
    }

    @Test
    fun localServersStayFirstAndNeedNoPing() {
        val local = "vless://11111111-2222-3333-4444-555555555555@127.0.0.1:1080?type=tcp#local"
        val sorted = ServerListOps.sortByPing(
            listOf(srv(1, "far", 40), srv(2, local, null), srv(3, "dead", null))
        )
        assertEquals(listOf(local, "far", "dead"), sorted.map { it.link })
        assertTrue(ServerListOps.isLocalLink(local))
        assertFalse(ServerListOps.isLocalLink("far"))
    }

    @Test
    fun infoServersStayPinnedAboveEverythingElse() {
        val info = "vless://11111111-2222-3333-4444-555555555555@info.example.com:443?type=tcp&security=tls#info-srv"
        val fast = "vless://11111111-2222-3333-4444-555555555555@fast.example.com:443?type=tcp&security=tls#fast"
        val dead = "vless://11111111-2222-3333-4444-555555555555@dead.example.com:443?type=tcp&security=tls#dead"
        val sorted = ServerListOps.sortByPing(
            listOf(srv(1, "fast", 30), srv(2, info, 900), srv(3, "dead", null))
        )
        assertEquals(listOf(info, "fast", "dead"), sorted.map { it.link })
        assertTrue(ServerListOps.isInfoPinned(info))
        assertFalse(ServerListOps.isInfoPinned("fast"))
    }

    /** `.info` is display-only: selection paths exclude it even if it has the lowest ping. */
    @Test
    fun infoServersAreNotPickedByLowestPingSelection() {
        val info = "vless://11111111-2222-3333-4444-555555555555@info.example.com:443?type=tcp&security=tls#info-srv"
        val fast = "vless://11111111-2222-3333-4444-555555555555@fast.example.com:443?type=tcp&security=tls#fast"
        val servers = listOf(srv(1, info, 1), srv(2, fast, 30))

        // smart-connect path: minByOrNull { pingMs } over non-info links
        val best = servers
            .filter {
                it.pingMs != null && !ServerListOps.isLocalLink(it.link) &&
                    !ServerListOps.isInfoLink(it.link)
            }
            .minByOrNull { it.pingMs ?: Int.MAX_VALUE }
        assertEquals(fast, best?.link)
        assertEquals(30, best?.pingMs)

        // failover path excludes info links
        val next = ServerListOps.nextFailover(servers, "other", emptySet())
        assertEquals(fast, next?.link)
        assertEquals(30, next?.pingMs)
    }

    /** Lowest ping wins even when the info server is unreachable and the fast one is reachable. */
    @Test
    fun lowestPingWinsOverUnreachableInfo() {
        val info = "vless://11111111-2222-3333-4444-555555555555@info.example.com:443?type=tcp&security=tls#info-srv"
        val fast = "vless://11111111-2222-3333-4444-555555555555@fast.example.com:443?type=tcp&security=tls#fast"
        val servers = listOf(srv(1, info, null), srv(2, fast, 40))

        val next = servers.sortedBy { it.pingMs ?: Int.MAX_VALUE }.firstOrNull()
        assertEquals(fast, next?.link)

        val best = servers.filter { it.pingMs != null && !ServerListOps.isLocalLink(it.link) }
            .minByOrNull { it.pingMs ?: Int.MAX_VALUE }
        assertEquals(fast, best?.link)
    }

    @Test
    fun nextFailoverPicksLowestPingAndSkipsCurrentTriedLocalAndInfo() {
        val local = "vless://11111111-2222-3333-4444-555555555555@127.0.0.1:1080?type=tcp#local"
        val servers = listOf(
            srv(1, "https://a.example/sub", 400, urlA),
            srv(2, "https://fast.example/sub", 30, urlA),
            srv(3, "https://slow.example/sub", 900, urlA),
            srv(4, local, null, urlA),
            srv(5, infoLink, 1, urlA),
            srv(6, "", 10, urlA)
        )

        val next = ServerListOps.nextFailover(servers, "https://a.example/sub", emptySet())
        assertEquals("https://fast.example/sub", next?.link)

        // current and already-tried candidates are skipped
        val skipped = ServerListOps.nextFailover(
            servers, "https://a.example/sub", setOf("https://fast.example/sub")
        )
        assertEquals("https://slow.example/sub", skipped?.link)

        // no candidate left → null (nothing else to try)
        val none = ServerListOps.nextFailover(
            listOf(srv(1, "https://a.example/sub"), srv(2, local), srv(3, infoLink)),
            "https://a.example/sub",
            emptySet()
        )
        assertEquals(null, none)
    }

    @Test
    fun applyPingsSortsRenumbersAndKeepsSelectionByLink() {
        val numbered = listOf(srv(1, "slow"), srv(2, "fast"), srv(3, "dead"), srv(4, "mid"))
        val pings: Map<Int, Int?> = mapOf(1 to 400, 2 to 30, 3 to null, 4 to 90)

        val (list, selected) = ServerListOps.applyPings(numbered, pings, "mid")

        assertEquals(listOf("fast", "mid", "slow", "dead"), list.map { it.link })
        assertEquals(listOf(1, 2, 3, 4), list.map { it.id })
        assertEquals(listOf<Int?>(30, 90, 400, null), list.map { it.pingMs })
        assertEquals(2, selected) // "mid" moved to position 2
    }

    @Test
    fun distinctInfoEntriesWithTheSameLinkAreKeptSeparate() {
        val infoA = VpnServer(1, "🌐", "Tch-shop · v4.1.6", "VLESS", infoLink, null, urlA)
        val infoB = VpnServer(2, "🌐", "45.36 GB · 0 days", "VLESS", infoLink, null, urlA)
        val real = VpnServer(3, "🌐", "real", "VLESS", realLink, null, urlA)

        val tidied = ProfileOps.tidy(ServerProfile(1, "p", listOf(infoA, infoB, real), 3, listOf(urlA)))
        assertEquals(3, tidied.servers.size)
        assertEquals(listOf("Tch-shop · v4.1.6", "45.36 GB · 0 days", "real"), tidied.servers.map { it.name })
        assertEquals(3, tidied.selectedServerId)

        // a refresh returning the same two info entries must not collapse them into one
        val merged = ServerListOps.mergeRefresh(
            listOf(infoA, infoB, real),
            mapOf(urlA to listOf(infoA, infoB, real))
        )
        assertEquals(3, merged.size)
        assertEquals(listOf("Tch-shop · v4.1.6", "45.36 GB · 0 days", "real"), merged.map { it.name })
    }

    @Test
    fun selectionFallsBackToFirstWhenLinkIsGone() {
        val (list, selected) = ServerListOps.renumber(listOf(srv(7, "x"), srv(9, "y")), "missing")
        assertEquals(listOf(1, 2), list.map { it.id })
        assertEquals(1, selected)
        assertEquals(-1, ServerListOps.renumber(emptyList(), null).second)
    }

    private val infoLink = "vless://11111111-2222-3333-4444-555555555555@info.chapjavan.ir:1030?type=xhttp#info"
    private val dotInfoLink = "vless://11111111-2222-3333-4444-555555555555@panel.example.info:443?type=tcp&security=tls#info2"
    private val realLink = "vless://11111111-2222-3333-4444-555555555555@node.example.ir:8080?type=tcp&security=reality#real"

    @Test
    fun infoDomainsAreDetectedByHost() {
        assertTrue(ServerListOps.isInfoLink(infoLink))
        assertTrue(ServerListOps.isInfoLink(dotInfoLink))
        assertTrue(ServerListOps.isInfoHost("INFO.Example.COM."))
        assertTrue(ServerListOps.isInfoHost("example.info:443"))
        assertFalse(ServerListOps.isInfoLink(realLink))
        assertFalse(ServerListOps.isInfoHost("infonet.example.com"))
        assertFalse(ServerListOps.isInfoHost(""))
        // SNI or transport host pointing at .info is also blocked.
        val sniInfo = "vless://11111111-2222-3333-4444-555555555555@1.2.3.4:443?type=tcp&security=tls&sni=info.example.com#x"
        val wsInfo = "vless://11111111-2222-3333-4444-555555555555@1.2.3.4:443?type=ws&security=tls&host=panel.example.info#x"
        assertTrue(ServerListOps.isInfoLink(sniInfo))
        assertTrue(ServerListOps.isInfoLink(wsInfo))
        assertFalse(ServerListOps.isInfoLink("vless://11111111-2222-3333-4444-555555555555@1.2.3.4:443?type=tcp&security=tls&sni=example.com#x"))
    }

    @Test
    fun infoEntriesAreNeverSelectedForConnection() {
        // even when the first entry is an info entry, selection falls to the first real server
        val (numbered, selected) = ServerListOps.renumber(
            listOf(srv(1, infoLink), srv(2, realLink)),
            null
        )
        assertEquals(listOf(1, 2), numbered.map { it.id })
        assertEquals(2, selected)

        // an explicit info link is rejected as a selection target
        val (_, selected2) = ServerListOps.renumber(listOf(srv(1, infoLink), srv(2, realLink)), infoLink)
        assertEquals(2, selected2)

        // applyPings keeps the real server selected even if info was selected before
        val (sorted, newSelected) = ServerListOps.applyPings(
            listOf(srv(1, infoLink), srv(2, realLink)),
            mapOf(1 to null, 2 to 120),
            infoLink
        )
        assertEquals(listOf(infoLink, realLink), sorted.map { it.link })
        assertEquals(2, newSelected)
    }

    @Test
    fun onlyInfoEntriesYieldNoSelection() {
        val (_, selected) = ServerListOps.renumber(listOf(srv(1, infoLink), srv(2, dotInfoLink)), null)
        assertEquals(-1, selected)
        val (_, selected2) = ServerListOps.renumber(listOf(srv(1, infoLink)), infoLink)
        assertEquals(-1, selected2)
        // Profile selectedServer must never fall back to an info entry.
        val profile = ServerProfile(1, "p", listOf(srv(1, infoLink)), 1, emptyList())
        assertEquals(null, profile.selectedServer)
    }

    @Test
    fun addUniqueSkipsKnownLinksAndContinuesIds() {
        val existing = listOf(srv(1, "a", source = urlA), srv(5, "b", source = urlA))
        val merged = ServerListOps.addUnique(existing, listOf(srv(1, "b"), srv(2, "c"), srv(3, "c"), srv(4, "d")), ServerListOps.MANUAL)

        assertEquals(listOf("a", "b", "c", "d"), merged.map { it.link })
        assertEquals(listOf(1, 5, 6, 7), merged.map { it.id })
        assertEquals(listOf(urlA, urlA, ServerListOps.MANUAL, ServerListOps.MANUAL), merged.map { it.source })
    }

    @Test
    fun refreshReplacesOldServersOfTheSameSubscriptionAndKeepsManualOnes() {
        val existing = listOf(
            srv(1, "old1", source = urlA),
            srv(2, "keep", source = urlA),
            srv(3, "qr", source = ServerListOps.MANUAL)
        )
        val fetched: Map<String, List<VpnServer>?> = mapOf(urlA to listOf(srv(1, "keep", source = urlA), srv(2, "new", source = urlA)))

        val merged = ServerListOps.mergeRefresh(existing, fetched)

        assertEquals(listOf("keep", "new", "qr"), merged.map { it.link }) // "old1" disappeared from the subscription
    }

    @Test
    fun failedDownloadKeepsItsOldServers() {
        val existing = listOf(srv(1, "a1", source = urlA), srv(2, "b1", source = urlB))
        val fetched: Map<String, List<VpnServer>?> = mapOf(urlA to null, urlB to listOf(srv(1, "b2", source = urlB)))

        val merged = ServerListOps.mergeRefresh(existing, fetched)

        assertEquals(listOf("b2", "a1"), merged.map { it.link })
    }

    @Test
    fun legacyServersSurviveARefreshButDuplicatesAreRemoved() {
        val legacy = listOf(srv(1, "old", source = ""))

        val ok = ServerListOps.mergeRefresh(legacy, mapOf(urlA to listOf(srv(1, "new", source = urlA))))
        assertEquals(listOf("new", "old"), ok.map { it.link })

        val duplicate = ServerListOps.mergeRefresh(legacy, mapOf(urlA to listOf(srv(1, "old", source = urlA))))
        assertEquals(listOf("old"), duplicate.map { it.link })

        val allFailed = ServerListOps.mergeRefresh(legacy, mapOf<String, List<VpnServer>?>(urlA to null))
        assertEquals(listOf("old"), allFailed.map { it.link })
    }

    @Test
    fun refreshRemovesDuplicateLinks() {
        val existing = listOf(srv(1, "dup", source = ServerListOps.MANUAL))
        val fetched: Map<String, List<VpnServer>?> = mapOf(urlA to listOf(srv(1, "dup", source = urlA), srv(2, "x", source = urlA)))

        val merged = ServerListOps.mergeRefresh(existing, fetched)

        assertEquals(listOf("dup", "x"), merged.map { it.link })
        assertEquals(urlA, merged[0].source) // fresh entry wins
    }
}
