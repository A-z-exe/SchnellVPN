package com.schnellvpn.app

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Tests added to verify connection-fixing patches (v1.7.0):
 *   - HevBridge publishes an IPv4-only TUN (no IPv6 address/route) in the YAML.
 *   - buildConfig no longer blocks UDP/443 (was breaking Instagram/Facebook QUIC).
 *   - DNS fallback servers (9.9.9.9, 1.0.0.1) are present alongside 1.1.1.1 / 8.8.8.8.
 */
class ConnectionFixTest {

    private val uuid = "11111111-2222-3333-4444-555555555555"

    // ---------------------------------------------------------------- HevBridge YAML

    @Test
    fun hevConfigIsIpv4Only() {
        // The TUN is IPv4-only by design. The proxy egress is IPv4-only, so publishing an
        // IPv6 address + `::/0` default route made QUIC flows that resolve AAAA blackhole
        // (YouTube "won't open", Instagram slow). writeConfig must therefore emit NO
        // `ipv6:` key, and the `ipv4:` value must be unquoted.
        val confDir = java.nio.file.Files.createTempDirectory("hev_test").toFile().also {
            it.deleteOnExit()
        }
        val yamlPath = HevBridge.writeConfig(confDir, 10808, 1500, "10.0.0.2").absolutePath
        val lines = java.io.File(yamlPath).readLines()
        val ipv4Line = lines.find { it.trim().startsWith("ipv4:") }
            ?: throw AssertionError("YAML missing 'ipv4:' key")
        val value = ipv4Line.substringAfter(":").trim()
        assertEquals("10.0.0.2", value)
        assertFalse("IPv4 value must not be single-quoted", value.startsWith("'"))
        assertFalse("YAML must not publish an IPv6 tunnel address", lines.any { it.trim().startsWith("ipv6:") })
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

    @Test
    fun smartRoutingDirectsIranianDomainsAndPrivateIps() {
        val link = "vless://$uuid@example.com:443?type=tcp&security=reality&pbk=KEY&sni=s.example.com#r"
        val config = JSONObject(XrayConfigBuilder.buildConfig(link, smartRouting = true))
        val rules = config.getJSONObject("routing").getJSONArray("rules")
        assertTrue("smart routing should add rules", rules.length() >= 2)

        val directDomainRule = (0 until rules.length())
            .map { rules.getJSONObject(it) }
            .firstOrNull { it.optString("outboundTag") == "DIRECT" && it.has("domain") }
            ?: throw AssertionError("Missing DIRECT domain rule")
        val domains = directDomainRule.getJSONArray("domain")
        val values = (0 until domains.length()).map { domains.getString(it) }
        assertTrue("Should route .ir domains directly", values.contains("domain:ir"))
        assertTrue("Should route digikala directly", values.contains("domain:digikala.com"))

        val privateIpRule = (0 until rules.length())
            .map { rules.getJSONObject(it) }
            .firstOrNull { it.optString("outboundTag") == "DIRECT" && it.has("ip") }
            ?: throw AssertionError("Missing DIRECT private-IP rule")
        val ips = privateIpRule.getJSONArray("ip")
        val ipValues = (0 until ips.length()).map { ips.getString(it) }
        assertTrue("Should route LAN directly", ipValues.contains("192.168.0.0/16"))
    }

    @Test
    fun smartRoutingDisabledHasNoRules() {
        val link = "vless://$uuid@example.com:443?type=tcp&security=reality&pbk=KEY&sni=s.example.com#r"
        val config = JSONObject(XrayConfigBuilder.buildConfig(link, smartRouting = false))
        val rules = config.getJSONObject("routing").optJSONArray("rules")
        assertEquals("No routing rules when smart routing is off", 0, rules?.length() ?: 0)
    }

}
