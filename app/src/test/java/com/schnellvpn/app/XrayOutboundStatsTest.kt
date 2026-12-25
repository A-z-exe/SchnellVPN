package com.schnellvpn.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class XrayOutboundStatsTest {

    @Test
    fun parsesEmptyAndMalformedDeltasAsZero() {
        assertEquals(XrayOutboundStats.Delta(0, 0), XrayOutboundStats.parseDelta(null))
        assertEquals(XrayOutboundStats.Delta(0, 0), XrayOutboundStats.parseDelta(""))
        assertEquals(XrayOutboundStats.Delta(0, 0), XrayOutboundStats.parseDelta("bad;proxy,uplink,;x,y,z;proxy,downlink,-5"))
    }

    @Test
    fun parsesUplinkAndDownlinkAcrossTags() {
        val delta = XrayOutboundStats.parseDelta(
            "proxy,uplink,100;proxy,downlink,250;DIRECT,UPLINK,7;proxy,downlink,50;"
        )
        assertEquals(107L, delta.tx)
        assertEquals(300L, delta.rx)
    }

    @Test
    fun accumulatorTurnsResettingDeltasIntoCumulativeTotals() {
        val acc = XrayOutboundStats.Accumulator()
        assertEquals(XrayOutboundStats.Delta(0, 0), acc.addAndGet(""))
        assertEquals(XrayOutboundStats.Delta(120, 400), acc.addAndGet("proxy,uplink,120;proxy,downlink,400;"))
        assertEquals(XrayOutboundStats.Delta(150, 520), acc.addAndGet("proxy,uplink,30;proxy,downlink,120;"))
        assertEquals(150L, acc.tx)
        assertEquals(520L, acc.rx)
    }

    @Test
    fun mainConfigEnablesOutboundTrafficStats() {
        val uuid = "11111111-2222-3333-4444-555555555555"
        val config = XrayConfigBuilder.buildConfig(
            "vless://$uuid@example.com:443?security=tls&type=ws&path=%2Fws#test",
            10808
        )
        val root = JSONObject(config)
        assertTrue(root.has("stats"))
        val policy = root.getJSONObject("policy")
        val system = policy.getJSONObject("system")
        assertTrue(system.getBoolean("statsOutboundUplink"))
        assertTrue(system.getBoolean("statsOutboundDownlink"))
        val level0 = policy.getJSONObject("levels").getJSONObject("0")
        assertTrue(level0.getBoolean("statsUserUplink"))
        assertTrue(level0.getBoolean("statsUserDownlink"))
    }
}
