package com.schnellvpn.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class NationalNetworkTest {

    private fun srv(id: Int, link: String, ping: Int? = null) =
        VpnServer(id, "", "n$id", "VLESS", link, ping, ServerListOps.MANUAL)

    private val xhttp = "vless://11111111-2222-3333-4444-555555555555@edge.example.com:443?type=xhttp&security=tls&host=cdn.example.com#x"
    private val wsFronted = "vless://11111111-2222-3333-4444-555555555555@edge.example.com:443?type=ws&security=tls&host=cdn.example.com&path=%2F#w"
    private val plain = "vless://11111111-2222-3333-4444-555555555555@plain.example.com:443?type=tcp&security=tls#p"
    private val reality = "vless://11111111-2222-3333-4444-555555555555@edge.example.com:443?type=tcp&security=reality&pbk=testkey#r"

    @Test
    fun classifyNetworkMatchesOpenNationalOffline() {
        assertEquals("open", NetworkUtils.classifyNetwork(foreignOk = true, domesticOk = true))
        assertEquals("open", NetworkUtils.classifyNetwork(foreignOk = true, domesticOk = false))
        assertEquals("national", NetworkUtils.classifyNetwork(foreignOk = false, domesticOk = true))
        assertEquals("offline", NetworkUtils.classifyNetwork(foreignOk = false, domesticOk = false))
    }

    @Test
    fun xhttpAndFrontedLinksAreNationalCompatible() {
        assertTrue(ServerListOps.isNationalCompatible(xhttp))
        assertTrue(ServerListOps.isNationalCompatible(wsFronted))
        assertFalse(ServerListOps.isNationalCompatible(plain))
        assertFalse(ServerListOps.isNationalCompatible(reality))
        assertFalse(ServerListOps.isNationalCompatible("hy2://pw@host:443#s"))
        assertTrue(ServerListOps.isHysteriaLink("hysteria2://pw@host:443#s"))
        assertTrue(ServerListOps.isHysteriaLink("hy2://pw@host:443#s"))
    }

    @Test
    fun preferCompatibleReordersStablyWithoutDropping() {
        val servers = listOf(srv(1, plain, 20), srv(2, xhttp, 200), srv(3, wsFronted, 150))
        assertEquals(listOf(2, 3, 1), ServerListOps.preferCompatible(servers).map { it.id })
    }

    @Test
    fun nextFailoverPrefersCompatibleWhenAsked() {
        val servers = listOf(srv(1, plain, 20), srv(2, xhttp, 200))
        assertEquals(1, ServerListOps.nextFailover(servers, "other", emptySet())?.id)
        assertEquals(2, ServerListOps.nextFailover(servers, "other", emptySet(), preferCompatible = true)?.id)
        assertNull(ServerListOps.nextFailover(servers, "other", setOf(plain, xhttp), preferCompatible = true))
    }
}
