package com.schnellvpn.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Tests added to verify connection-fixing patches (v1.7.0):
 *   - HevBridge no longer emits single-quoted IPv6 literals in YAML.
 *   - buildConfig no longer blocks UDP/443 (was breaking Instagram/Facebook QUIC).
 *   - DNS fallback servers (9.9.9.9, 1.0.0.1) are present alongside 1.1.1.1 / 8.8.8.8.
 */
class ConnectionFixTest {

    private val uuid = "11111111-2222-3333-4444-555555555555"

    // ---------------------------------------------------------------- HevBridge YAML

    @Test
    fun hevConfigIpv6HasNoSurroundingQuotes() {
        // HevBridge.writeConfig generates a YAML file; the ipv6 line must not wrap
        // the address in single quotes — that produces the literal string "'fd00::2'"
        // which the tunnel parser rejects on some Android versions.
        val confDir = java.nio.file.Files.createTempDirectory("hev_test").toFile().also {
            it.deleteOnExit()
        }
        val yamlPath = HevBridge.writeConfig(confDir, 10808, 1500, "10.0.0.2", "fd00::2").absolutePath
        val lines = java.io.File(yamlPath).readLines()
        val ipv6Line = lines.find { it.trim().startsWith("ipv6:") }
            ?: throw AssertionError("YAML missing 'ipv6:' key")
        // After `ipv6:` the value must be exactly fd00::2 — no surrounding quotes.
        val value = ipv6Line.substringAfter(":").trim()
        assertEquals("fd00::2", value)
        assertFalse("IPv6 value must not contain surrounding single quotes", value.startsWith("'"))
    }

    // ---------------------------------------------------------------- buildConfig structure

    @Test
    fun buildConfigHasFallbackDnsServers() {
        val link = "vless://$uuid@example.com:443?type=tcp&security=reality&pbk=KEY&sni=s.example.com#r"
        val config = JSONObject(XrayConfigBuilder.buildConfig(link))
        val dnsServers = config.getJSONObject("dns").getJSONArray("servers")
        // Must contain primary + fallback resolvers
        val values = (0 until dnsServers.length()).map { dnsServers.getString(it) }.toSet()
        assertTrue("Missing 1.1.1.1", values.contains("1.1.1.1"))
        assertTrue("Missing 8.8.8.8", values.contains("8.8.8.8"))
        assertTrue("Missing fallback 9.9.9.9", values.contains("9.9.9.9"))
        assertTrue("Missing fallback 1.0.0.1", values.contains("1.0.0.1"))
    }

    @Test
    fun buildConfigDoesNotBlockUdp443() {
        // The old rule blocked ALL UDP traffic on port 443, breaking Instagram/Facebook QUIC
        // and any server that serves real content over UDP/443.
        val link = "vless://$uuid@example.com:443?type=tcp&security=reality&pbk=KEY&sni=s.example.com#r"
        val config = JSONObject(XrayConfigBuilder.buildConfig(link))
        val rules = config.optJSONObject("routing")?.optJSONArray("rules")
        // No rules should have network=udp AND port=443 AND outboundTag=BLOCK
        val blockingRules = (rules ?: JSONArray()).let { arr ->
            var count = 0
            for (i in 0 until arr.length()) {
                val r = arr.getJSONObject(i)
                if (r.optString("network") == "udp" &&
                    r.optString("port") == "443" &&
                    r.optString("outboundTag") == "BLOCK"
                ) count++
            }
            count
        }
        assertEquals("UDP/443 should NOT be blocked", 0, blockingRules)
    }

}
