package com.schnellvpn.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Base64

/**
 * Pure-JVM tests for the smart protocol tuner (1.7.12).
 *
 * ProtocolTuner's decision logic (variant generation, applying tweaks, and
 * validating stored overrides) must be deterministic and safe: a broken
 * stored override must fall back to the original link, never to a half-applied
 * config. The `tune()` itself needs a live Xray core and is exercised on device.
 */
class ProtocolTunerTest {

    private val vlessTls =
        "vless://0f1f2f3f-4a5b-6c7d-8e9f-0a1b2c3d4e5f@203.0.113.10:443?" +
            "encryption=none&security=tls&sni=www.microsoft.com&fp=chrome&type=tcp#vless-tls"

    private val vlessFlow =
        "vless://0f1f2f3f-4a5b-6c7d-8e9f-0a1b2c3d4e5f@203.0.113.10:443?" +
            "encryption=none&security=reality&sni=www.microsoft.com&fp=chrome&type=tcp&" +
            "pbk=SbSKOJgo85G9WUz6CqERCFJbMn3kNRz3oZ5wZVcSmR26&flow=xtls-rprx-vision#vless-flow"

    private val vmessJson =
        """{"add":"203.0.113.20","port":"443","id":"b831381d-6324-4fc5-82ec-135f71999fcf","aid":"0","scy":"auto","net":"tcp","type":"none","tls":"none"}"""
    private val vmess = "vmess://" + Base64.getEncoder().encodeToString(vmessJson.toByteArray())

    private val shadowsocks = "ss://YmFzZTY0OnBhc3N3b3Jk@203.0.113.30:8388#ss-test"

    // ---------- generateVariants ----------

    @Test
    fun vlessTlsGetsFpMuxAndTfoVariants() {
        val variants = ProtocolTuner.generateVariants(vlessTls)
        val keys = variants.map { it.key }

        // base is always first, unchanged
        assertEquals("", variants.first().key)
        // fingerprint alternatives (current = chrome → firefox, safari)
        assertTrue(keys.contains("fp=firefox"))
        assertTrue(keys.contains("fp=safari"))
        assertFalse(keys.contains("fp=chrome"))
        // mux is off by default on this link → both 8 and 16 are proposed
        assertTrue(keys.contains("mux=8"))
        assertTrue(keys.contains("mux=16"))
        // sockopt has TFO on → off variant exists
        assertTrue(keys.contains("tfo=off"))
        // hard ceiling
        assertTrue(variants.size <= ProtocolTuner.MAX_VARIANTS)
    }

    @Test
    fun vlessWithFlowGetsFlowOffButNoMux() {
        val keys = ProtocolTuner.generateVariants(vlessFlow).map { it.key }
        assertTrue(keys.contains("flow=off"))
        // XTLS Vision never gets mux variants
        assertFalse(keys.any { it.startsWith("mux=") })
    }

    @Test
    fun vmessGetsMuxAndTfoButNoFingerprintVariants() {
        val keys = ProtocolTuner.generateVariants(vmess).map { it.key }
        assertTrue(keys.contains("mux=8"))
        assertTrue(keys.contains("mux=16"))
        assertTrue(keys.contains("tfo=off"))
        assertFalse(keys.any { it.startsWith("fp=") })
    }

    @Test
    fun shadowsocksHasNoVariantsBesidesBase() {
        val variants = ProtocolTuner.generateVariants(shadowsocks)
        assertEquals(1, variants.size)
        assertEquals("", variants[0].key)
    }

    @Test
    fun unparseableLinkYieldsBaseOnly() {
        val variants = ProtocolTuner.generateVariants("garbage://nope")
        assertEquals(1, variants.size)
        assertEquals("اصلی", variants[0].name)
    }

    // ---------- applyVariant ----------

    @Test
    fun fpTweakSetsFingerprintAndKeepsTagProxy() {
        val out = JSONObject(ProtocolTuner.applyVariant(vlessTls, ProtocolTuner.Variant("Firefox", mapOf("fp" to "firefox"))))
        assertEquals("proxy", out.getString("tag"))
        assertEquals("firefox", out.getJSONObject("streamSettings").getJSONObject("tlsSettings").getString("fingerprint"))
        // untouched parts survive
        assertEquals("www.microsoft.com", out.getJSONObject("streamSettings").getJSONObject("tlsSettings").getString("serverName"))
    }

    @Test
    fun flowOffRemovesFlowFromVlessUser() {
        val out = JSONObject(ProtocolTuner.applyVariant(vlessFlow, ProtocolTuner.Variant("بدون Flow", mapOf("flow" to "off"))))
        val user = out.getJSONObject("settings").getJSONArray("vnext").getJSONObject(0)
            .getJSONArray("users").getJSONObject(0)
        assertFalse(user.has("flow"))
        // id stays
        assertEquals("0f1f2f3f-4a5b-6c7d-8e9f-0a1b2c3d4e5f", user.getString("id"))
    }

    @Test
    fun muxTweakEnablesMuxWithConcurrency() {
        val out = JSONObject(ProtocolTuner.applyVariant(vlessTls, ProtocolTuner.Variant("Mux 8", mapOf("mux" to "8"))))
        val mux = out.getJSONObject("mux")
        assertTrue(mux.getBoolean("enabled"))
        assertEquals(8, mux.getInt("concurrency"))
    }

    @Test
    fun tfoOffKeepsNoDelay() {
        val out = JSONObject(ProtocolTuner.applyVariant(vmess, ProtocolTuner.Variant("بدون TFO", mapOf("tfo" to "off"))))
        val sockopt = out.getJSONObject("streamSettings").getJSONObject("sockopt")
        assertFalse(sockopt.getBoolean("tcpFastOpen"))
        assertTrue(sockopt.getBoolean("tcpNoDelay"))
    }

    // ---------- isValidOutboundOverride (the fallback gate) ----------

    @Test
    fun appliedVariantIsValidForItsOwnLink() {
        val override = ProtocolTuner.applyVariant(vlessTls, ProtocolTuner.Variant("Firefox", mapOf("fp" to "firefox")))
        assertTrue(ProtocolTuner.isValidOutboundOverride(vlessTls, override))
    }

    @Test
    fun protocolMismatchIsRejected() {
        val vlessOverride = ProtocolTuner.applyVariant(vlessTls, ProtocolTuner.Variant("base", emptyMap()))
        // applying a vless outbound to a vmess link must be rejected
        assertFalse(ProtocolTuner.isValidOutboundOverride(vmess, vlessOverride))
        // and vice versa
        val vmessOverride = ProtocolTuner.applyVariant(vmess, ProtocolTuner.Variant("Mux 8", mapOf("mux" to "8")))
        assertFalse(ProtocolTuner.isValidOutboundOverride(vlessTls, vmessOverride))
    }

    @Test
    fun malformedOverrideIsRejected() {
        assertFalse(ProtocolTuner.isValidOutboundOverride(vlessTls, "{not json"))
        assertFalse(ProtocolTuner.isValidOutboundOverride(vlessTls, ""))
    }

    @Test
    fun overrideWithoutSettingsIsRejected() {
        assertFalse(ProtocolTuner.isValidOutboundOverride(vlessTls, """{"protocol":"vless","tag":"proxy"}"""))
    }

    @Test
    fun sameProtocolWithoutSettingsFieldStillRejected() {
        val override = """{"protocol":"vless","tag":"proxy"}"""
        assertFalse(ProtocolTuner.isValidOutboundOverride(vlessTls, override))
    }

    // ---------- budget guard ----------

    /** Tuner must never outspend the locked 1.6.9 real-delay budget (RealDelayTester.MAX_MS). */
    @Test
    fun tunerBudgetMatchesRealDelayBudget() {
        assertEquals(RealDelayTester.MAX_MS, ProtocolTuner.MAX_MS)
        assertEquals(4000, ProtocolTuner.MAX_MS)
    }
}
