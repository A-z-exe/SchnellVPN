package com.schnellvpn.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ResilientDnsTest {

    @Test
    fun publicIpv4ValidationRejectsPoisonedAndLocalAnswers() {
        assertTrue(ResilientDns.isPublicIpv4("45.33.32.156"))
        assertTrue(ResilientDns.isPublicIpv4("93.184.216.34"))
        assertFalse(ResilientDns.isPublicIpv4("10.10.34.34"))
        assertFalse(ResilientDns.isPublicIpv4("127.0.0.1"))
        assertFalse(ResilientDns.isPublicIpv4("192.168.1.1"))
        assertFalse(ResilientDns.isPublicIpv4("224.0.0.1"))
        assertFalse(ResilientDns.isPublicIpv4("0.0.0.0"))
        assertFalse(ResilientDns.isPublicIpv4("not-an-ip"))
    }

    @Test
    fun parsesDohAnswersSkippingNonAddressRecords() {
        val body = JSONObject().apply {
            put("Status", 0)
            put("Answer", org.json.JSONArray().apply {
                put(JSONObject().put("type", 5).put("data", "alias.example.com"))
                put(JSONObject().put("type", 1).put("data", "10.10.34.34"))
                put(JSONObject().put("type", 1).put("data", "93.184.216.34"))
            })
        }.toString()
        assertEquals("93.184.216.34", ResilientDns.parseDohAnswers(body))
        assertNull(ResilientDns.parseDohAnswers("{\"Answer\":[]}"))
        assertNull(ResilientDns.parseDohAnswers("garbage"))
    }

    @Test
    fun ipLiteralDetection() {
        assertTrue(ResilientDns.isIpLiteral("1.2.3.4"))
        assertTrue(ResilientDns.isIpLiteral("2001:db8::1"))
        assertFalse(ResilientDns.isIpLiteral("edge.example.com"))
    }

    @Test
    fun resolvedAddressIsPinnedWhileSniStaysIntact() {
        val link = "vless://11111111-2222-3333-4444-555555555555@edge.example.com:443?type=tcp&security=tls&sni=sni.example.com#x"
        val pinned = JSONObject(
            XrayConfigBuilder.buildConfig(
                link, 10808, 0, null, smartRouting = false,
                resolvedAddress = "93.184.216.34"
            )
        )
        val proxy = pinned.getJSONArray("outbounds").let { arr ->
            (0 until arr.length()).map { arr.getJSONObject(it) }
                .first { it.optString("tag") == "proxy" }
        }
        val address = proxy.getJSONObject("settings")
            .getJSONArray("vnext").getJSONObject(0).getString("address")
        assertEquals("93.184.216.34", address)
        assertEquals(
            "sni.example.com",
            proxy.getJSONObject("streamSettings")
                .getJSONObject("tlsSettings").getString("serverName")
        )

        val unpinned = JSONObject(
            XrayConfigBuilder.buildConfig(
                link, 10808, 0, null, smartRouting = false,
                resolvedAddress = "10.10.34.34"
            )
        )
        val rawProxy = unpinned.getJSONArray("outbounds").let { arr ->
            (0 until arr.length()).map { arr.getJSONObject(it) }
                .first { it.optString("tag") == "proxy" }
        }
        assertEquals(
            "edge.example.com",
            rawProxy.getJSONObject("settings")
                .getJSONArray("vnext").getJSONObject(0).getString("address")
        )
    }
}
