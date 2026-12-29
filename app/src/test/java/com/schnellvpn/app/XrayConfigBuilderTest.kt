package com.schnellvpn.app

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class XrayConfigBuilderTest {

    private val uuid = "11111111-2222-3333-4444-555555555555"

    private fun b64(s: String) = java.util.Base64.getEncoder().encodeToString(s.toByteArray(Charsets.UTF_8))

    private fun expectIllegalArgument(block: () -> Unit) {
        try {
            block()
        } catch (e: IllegalArgumentException) {
            return
        } catch (e: Exception) {
            fail("expected IllegalArgumentException but got ${e::class.java.simpleName}: ${e.message}")
        }
        fail("expected IllegalArgumentException")
    }

    private fun vnext(o: JSONObject) =
        o.getJSONObject("settings").getJSONArray("vnext").getJSONObject(0)

    private fun server(o: JSONObject) =
        o.getJSONObject("settings").getJSONArray("servers").getJSONObject(0)

    // ---------------------------------------------------------------- VLESS

    @Test
    fun vlessRealityWithSpacesAndUnicodeInFragment() {
        // java.net.URI throws on the space/unicode fragment — this is the real-world case.
        val link = "vless://$uuid@example.com:8443?type=tcp&security=reality&sni=www.microsoft.com" +
            "&fp=firefox&pbk=PUBKEY123&sid=ab12&flow=xtls-rprx-vision#My Server ✅ ایران"
        val o = XrayConfigBuilder.parseOutbound(link)

        assertEquals("vless", o.getString("protocol"))
        assertEquals("proxy", o.getString("tag"))
        assertEquals("example.com", vnext(o).getString("address"))
        assertEquals(8443, vnext(o).getInt("port"))
        val user = vnext(o).getJSONArray("users").getJSONObject(0)
        assertEquals(uuid, user.getString("id"))
        assertEquals("xtls-rprx-vision", user.getString("flow"))
        assertEquals("none", user.getString("encryption"))

        val ss = o.getJSONObject("streamSettings")
        assertEquals("reality", ss.getString("security"))
        val r = ss.getJSONObject("realitySettings")
        assertEquals("www.microsoft.com", r.getString("serverName"))
        assertEquals("PUBKEY123", r.getString("publicKey"))
        assertEquals("ab12", r.getString("shortId"))
        assertEquals("firefox", r.getString("fingerprint"))
    }

    @Test
    fun vlessRealityWithoutPublicKeyIsRejected() {
        expectIllegalArgument {
            XrayConfigBuilder.parseOutbound("vless://$uuid@example.com:443?security=reality&sni=a.com#x")
        }
    }

    @Test
    fun vlessWebSocketTls() {
        val link = "vless://$uuid@cdn.example.com:443?type=ws&security=tls&sni=front.example.com" +
            "&host=ws.example.com&path=%2Fchat%3Fed%3D2048&alpn=h2,http/1.1&fp=chrome#ws"
        val ss = XrayConfigBuilder.parseOutbound(link).getJSONObject("streamSettings")

        assertEquals("ws", ss.getString("network"))
        val ws = ss.getJSONObject("wsSettings")
        assertEquals("/chat?ed=2048", ws.getString("path"))
        assertEquals("ws.example.com", ws.getJSONObject("headers").getString("Host"))
        val tls = ss.getJSONObject("tlsSettings")
        assertEquals("front.example.com", tls.getString("serverName"))
        assertFalse(tls.getBoolean("allowInsecure"))
        assertEquals(2, tls.getJSONArray("alpn").length())
        assertEquals("h2", tls.getJSONArray("alpn").getString(0))
    }

    @Test
    fun vlessGrpcMultiMode() {
        val link = "vless://$uuid@g.example.com:443?type=grpc&security=tls&serviceName=svc&mode=multi#g"
        val grpc = XrayConfigBuilder.parseOutbound(link)
            .getJSONObject("streamSettings").getJSONObject("grpcSettings")
        assertEquals("svc", grpc.getString("serviceName"))
        assertTrue(grpc.getBoolean("multiMode"))
    }

    @Test
    fun vlessXhttpAndHttpUpgrade() {
        val x = XrayConfigBuilder.parseOutbound(
            "vless://$uuid@x.example.com:443?type=xhttp&security=tls&path=/x&host=h.example.com&mode=packet-up#x"
        ).getJSONObject("streamSettings")
        assertEquals("xhttp", x.getString("network"))
        assertEquals("packet-up", x.getJSONObject("xhttpSettings").getString("mode"))
        assertEquals("/x", x.getJSONObject("xhttpSettings").getString("path"))

        val h = XrayConfigBuilder.parseOutbound(
            "vless://$uuid@x.example.com:443?type=httpupgrade&security=tls&path=/up#u"
        ).getJSONObject("streamSettings")
        assertEquals("/up", h.getJSONObject("httpupgradeSettings").getString("path"))
    }

    @Test
    fun vlessIpv6HostWithBrackets() {
        val o = XrayConfigBuilder.parseOutbound("vless://$uuid@[2001:db8::1]:2053?security=none#v6")
        assertEquals("2001:db8::1", vnext(o).getString("address"))
        assertEquals(2053, vnext(o).getInt("port"))
    }

    @Test
    fun vlessDefaultsToPort443() {
        val o = XrayConfigBuilder.parseOutbound("vless://$uuid@example.com?security=none#d")
        assertEquals(443, vnext(o).getInt("port"))
    }

    @Test
    fun vlessInvalidPortAndMissingUuid() {
        expectIllegalArgument { XrayConfigBuilder.parseOutbound("vless://$uuid@example.com:99999?security=none") }
        expectIllegalArgument { XrayConfigBuilder.parseOutbound("vless://example.com:443?security=none") }
    }

    @Test
    fun vlessUnknownTransportIsRejected() {
        expectIllegalArgument { XrayConfigBuilder.parseOutbound("vless://$uuid@e.com:443?type=carrier-pigeon") }
    }

    // ---------------------------------------------------------------- VMess

    @Test
    fun vmessWebSocketTlsWithNumericPort() {
        val json = """{"v":"2","ps":"vm test","add":"vm.example.com","port":443,"id":"$uuid","aid":"0",
            "scy":"aes-128-gcm","net":"ws","type":"none","host":"ws.vm.com","path":"/vm","tls":"tls","sni":"sni.vm.com"}"""
        val o = XrayConfigBuilder.parseOutbound("vmess://" + b64(json))

        assertEquals("vmess", o.getString("protocol"))
        assertEquals("vm.example.com", vnext(o).getString("address"))
        assertEquals(443, vnext(o).getInt("port"))
        val user = vnext(o).getJSONArray("users").getJSONObject(0)
        assertEquals(uuid, user.getString("id"))
        assertEquals("aes-128-gcm", user.getString("security"))
        val ss = o.getJSONObject("streamSettings")
        assertEquals("tls", ss.getString("security"))
        assertEquals("sni.vm.com", ss.getJSONObject("tlsSettings").getString("serverName"))
        assertEquals("/vm", ss.getJSONObject("wsSettings").getString("path"))
    }

    @Test
    fun vmessGrpcUsesPathAsServiceName() {
        val json = """{"add":"vm.example.com","port":"443","id":"$uuid","net":"grpc","path":"mygrpc","tls":"tls"}"""
        val grpc = XrayConfigBuilder.parseOutbound("vmess://" + b64(json))
            .getJSONObject("streamSettings").getJSONObject("grpcSettings")
        assertEquals("mygrpc", grpc.getString("serviceName"))
    }

    @Test
    fun vmessBrokenBase64IsRejected() {
        expectIllegalArgument { XrayConfigBuilder.parseOutbound("vmess://%%%not-base64%%%") }
        expectIllegalArgument { XrayConfigBuilder.parseOutbound("vmess://" + b64("not json")) }
    }

    // ---------------------------------------------------------------- Trojan

    @Test
    fun trojanDecodesPasswordAndKeepsPlus() {
        val o = XrayConfigBuilder.parseOutbound(
            "trojan://p%40ss+word@t.example.com:443?sni=t.example.com&type=tcp#t"
        )
        assertEquals("trojan", o.getString("protocol"))
        assertEquals("p@ss+word", server(o).getString("password"))
        assertEquals("t.example.com", server(o).getString("address"))
        assertEquals("tls", o.getJSONObject("streamSettings").getString("security"))
    }

    // ---------------------------------------------------------------- Shadowsocks

    @Test
    fun shadowsocksSip002Base64UserInfo() {
        val link = "ss://" + b64("aes-256-gcm:pa55word") + "@ss.example.com:8388#name"
        val s = server(XrayConfigBuilder.parseOutbound(link))
        assertEquals("aes-256-gcm", s.getString("method"))
        assertEquals("pa55word", s.getString("password"))
        assertEquals("ss.example.com", s.getString("address"))
        assertEquals(8388, s.getInt("port"))
    }

    @Test
    fun shadowsocksLegacyWholeBodyBase64() {
        val link = "ss://" + b64("chacha20-ietf-poly1305:secret@legacy.example.com:1234") + "#legacy"
        val s = server(XrayConfigBuilder.parseOutbound(link))
        assertEquals("chacha20-ietf-poly1305", s.getString("method"))
        assertEquals("secret", s.getString("password"))
        assertEquals("legacy.example.com", s.getString("address"))
        assertEquals(1234, s.getInt("port"))
    }

    @Test
    fun shadowsocksPlainUserInfo() {
        val s = server(XrayConfigBuilder.parseOutbound("ss://aes-128-gcm:pw@1.2.3.4:443#plain"))
        assertEquals("aes-128-gcm", s.getString("method"))
        assertEquals("1.2.3.4", s.getString("address"))
    }

    @Test
    fun shadowsocksPluginIsRejectedInsteadOfSilentlyBroken() {
        expectIllegalArgument {
            XrayConfigBuilder.parseOutbound(
                "ss://" + b64("aes-256-gcm:pw") + "@h.example.com:443/?plugin=v2ray-plugin%3Btls#p"
            )
        }
    }

    // ---------------------------------------------------------------- generic

    @Test
    fun buildConfigHasSocksInboundAndProxyFirst() {
        val cfg = JSONObject(
            XrayConfigBuilder.buildConfig("vless://$uuid@example.com:443?security=none#x", 12345)
        )
        val inbound = cfg.getJSONArray("inbounds").getJSONObject(0)
        assertEquals("socks", inbound.getString("protocol"))
        assertEquals(12345, inbound.getInt("port"))
        assertEquals("127.0.0.1", inbound.getString("listen"))
        assertTrue(inbound.getJSONObject("settings").getBoolean("udp"))

        val outbounds = cfg.getJSONArray("outbounds")
        assertEquals("proxy", outbounds.getJSONObject(0).getString("tag"))
        assertEquals("freedom", outbounds.getJSONObject(1).getString("protocol"))
        assertNotNull(cfg.getJSONObject("dns"))
    }

    @Test
    fun jsonOutboundIsUsedAsIsAndRetagged() {
        val ob = """{"protocol":"vless","tag":"old","settings":{"vnext":[{"address":"j.example.com","port":443,
            "users":[{"id":"$uuid","encryption":"none"}]}]}}"""
        val cfg = JSONObject(XrayConfigBuilder.buildConfig(ob))
        assertEquals("proxy", cfg.getJSONArray("outbounds").getJSONObject(0).getString("tag"))
    }

    @Test
    fun delayProbeConfigHasOneInboundPerRemoteAndSkipsLocal() {
        val links = listOf(
            "vless://$uuid@example.com:8443?security=none#a",
            "vless://$uuid@127.0.0.1:1080?security=none#local",
            "vless://$uuid@second.example.com:443?security=none#b"
        )
        val (json, ports) = XrayConfigBuilder.buildDelayProbeConfig(links, 22000)
        val cfg = JSONObject(json)

        assertEquals(listOf(22000, null, 22001), ports)
        assertEquals(2, cfg.getJSONArray("inbounds").length())
        assertEquals(22000, cfg.getJSONArray("inbounds").getJSONObject(0).getInt("port"))
        assertEquals("delay_in_0", cfg.getJSONArray("inbounds").getJSONObject(0).getString("tag"))
        assertEquals(22001, cfg.getJSONArray("inbounds").getJSONObject(1).getInt("port"))

        val outbounds = cfg.getJSONArray("outbounds")
        assertEquals("delay_out_0", outbounds.getJSONObject(0).getString("tag"))
        assertEquals("delay_out_2", outbounds.getJSONObject(1).getString("tag"))
        assertEquals("freedom", outbounds.getJSONObject(2).getString("protocol"))

        val rules = cfg.getJSONObject("routing").getJSONArray("rules")
        assertEquals(2, rules.length())
        assertEquals("delay_out_0", rules.getJSONObject(0).getString("outboundTag"))
    }

    @Test
    fun infoLinksAreRejectedForTunnelAndDelayProbe() {
        val links = listOf(
            "vless://$uuid@info.example.com:443?type=tcp&security=tls#info",
            "vless://$uuid@example.info:443?type=tcp&security=tls#dotinfo",
            "vless://$uuid@1.2.3.4:443?type=tcp&security=tls&sni=info.example.com#sniinfo",
            "vless://$uuid@1.2.3.4:443?type=ws&security=tls&host=tracker.example.info#wsimfo",
            "vless://$uuid@example.com:443?type=tcp&security=tls#real"
        )
        links.take(4).forEach { link ->
            expectIllegalArgument { XrayConfigBuilder.buildConfig(link) }
        }
        val (json, ports) = XrayConfigBuilder.buildDelayProbeConfig(links, 23000)
        assertEquals(listOf(null, null, null, null, 23000), ports)
        val outbounds = JSONObject(json).getJSONArray("outbounds")
        // Only the real outbound plus freedom + blackhole.
        assertEquals(3, outbounds.length())
        assertEquals("delay_out_4", outbounds.getJSONObject(0).getString("tag"))
    }

    @Test
    fun endpointOfReturnsHostAndPort() {
        assertEquals(
            "example.com" to 8443,
            XrayConfigBuilder.endpointOf("vless://$uuid@example.com:8443?security=none#e")
        )
        assertEquals(
            "ss.example.com" to 8388,
            XrayConfigBuilder.endpointOf("ss://" + b64("aes-256-gcm:pw") + "@ss.example.com:8388")
        )
        assertEquals(
            "j.example.com" to 443,
            XrayConfigBuilder.endpointOf(
                """{"protocol":"vmess","settings":{"vnext":[{"address":"j.example.com","port":443,"users":[]}]}}"""
            )
        )
        assertNull(XrayConfigBuilder.endpointOf("garbage"))
    }

    @Test
    fun emptyAndUnsupportedLinksAreRejected() {
        expectIllegalArgument { XrayConfigBuilder.buildConfig("   ") }
        expectIllegalArgument { XrayConfigBuilder.buildConfig("http://example.com") }
        expectIllegalArgument { XrayConfigBuilder.buildConfig("{ not json") }
    }

    @Test
    fun muxIsOptInAndVisionNeverGetsIt() {
        val plain = XrayConfigBuilder.parseOutbound("vless://$uuid@example.com:443?security=tls#p")
        assertFalse(plain.getJSONObject("mux").getBoolean("enabled"))

        val vision = XrayConfigBuilder.parseOutbound(
            "vless://$uuid@example.com:443?security=reality&pbk=K&flow=xtls-rprx-vision&mux=8#v"
        )
        assertFalse(vision.getJSONObject("mux").getBoolean("enabled"))

        val muxed = XrayConfigBuilder.parseOutbound("vless://$uuid@example.com:443?security=tls&mux=8#m")
        assertTrue(muxed.getJSONObject("mux").getBoolean("enabled"))
        assertEquals(8, muxed.getJSONObject("mux").getInt("concurrency"))

        val vmess = b64("""{"add":"v.example.com","port":"443","id":"$uuid","net":"ws","tls":"tls"}""")
        assertFalse(XrayConfigBuilder.parseOutbound("vmess://$vmess").getJSONObject("mux").getBoolean("enabled"))

        val trojan = XrayConfigBuilder.parseOutbound("trojan://pw@t.example.com:443?mux=4")
        assertTrue(trojan.getJSONObject("mux").getBoolean("enabled"))
        assertEquals(4, trojan.getJSONObject("mux").getInt("concurrency"))
    }

    @Test
    fun tcpTransportsUseThe169Sockopt() {
        // 1.6.9 share-link sockopt: TFO + no Nagle. No UseIPv4/keepalive (those,
        // forced on every node, were part of the 1.7.x connection breakage).
        val ss = XrayConfigBuilder.parseOutbound("vless://$uuid@example.com:443?type=tcp#t")
            .getJSONObject("streamSettings")
        val sockopt = ss.getJSONObject("sockopt")
        assertTrue(sockopt.getBoolean("tcpFastOpen"))
        assertTrue(sockopt.getBoolean("tcpNoDelay"))
        assertFalse(sockopt.has("tcpKeepAliveInterval"))
        assertFalse(sockopt.has("domainStrategy"))
    }

    private fun jsonVless(flow: String = "", network: String = "tcp", extra: String = ""): String {
        val flowField = if (flow.isEmpty()) "" else ",\"flow\":\"$flow\""
        return """{"protocol":"vless","settings":{"vnext":[{"address":"j.example.com","port":443,
            "users":[{"id":"$uuid","encryption":"none"$flowField}]}]},
            "streamSettings":{"network":"$network","security":"reality"}$extra}"""
    }

    @Test
    fun subscriptionJsonIsUsedAsIs() {
        // 1.6.9 behavior: panel/subscription JSON is only retagged, never mutated.
        // (The 1.7.4 forced mux+sockopt here is what made every node "Timeout".)
        val tuned = XrayConfigBuilder.parseOutbound(jsonVless())
        assertEquals("proxy", tuned.getString("tag"))
        assertEquals("j.example.com", vnext(tuned).getString("address"))
        assertFalse(tuned.has("mux"))
        assertFalse(tuned.getJSONObject("streamSettings").has("sockopt"))
    }

    @Test
    fun subscriptionJsonKeepsExplicitMuxAsIs() {
        // An explicit mux from the panel is kept verbatim; we never force it on.
        val tuned = XrayConfigBuilder.parseOutbound(
            jsonVless(extra = ",\"mux\":{\"enabled\":false,\"concurrency\":-1}")
        )
        assertFalse(tuned.getJSONObject("mux").getBoolean("enabled"))
    }

    @Test
    fun subscriptionJsonNeverInjectsMux() {
        // No fabricated mux object for panel JSON, regardless of transport.
        assertFalse(XrayConfigBuilder.parseOutbound(jsonVless(flow = "xtls-rprx-vision")).has("mux"))
        assertFalse(XrayConfigBuilder.parseOutbound(jsonVless(network = "xhttp")).has("mux"))
        assertFalse(XrayConfigBuilder.parseOutbound(jsonVless()).has("mux"))
        val ss = """{"protocol":"shadowsocks","settings":{"servers":[{"address":"s.example.com",
            "port":8388,"method":"aes-256-gcm","password":"pw"}]}}"""
        assertFalse(XrayConfigBuilder.parseOutbound(ss).has("mux"))
    }

    @Test
    fun subscriptionJsonPreservesNullMuxAndSockopt() {
        // Panels sometimes serialize absent values as JSON null; 1.6.9 used the
        // JSON as-is, so those nulls are preserved and never turned into a live
        // mux/sockopt object.
        val raw = """{"protocol":"vless","settings":{"vnext":[{"address":"j.example.com","port":443,
            "users":[{"id":"$uuid","encryption":"none"}]}]},
            "streamSettings":{"network":"tcp","sockopt":null},"mux":null}"""
        val tuned = XrayConfigBuilder.parseOutbound(raw)
        assertEquals("proxy", tuned.getString("tag"))
        assertTrue(tuned.isNull("mux"))
        assertTrue(tuned.getJSONObject("streamSettings").isNull("sockopt"))
    }

    @Test
    fun socksLinksWithAndWithoutCredentials() {
        val plain = XrayConfigBuilder.parseOutbound("socks://127.0.0.1:1080#local")
        assertEquals("socks", plain.getString("protocol"))
        assertEquals("127.0.0.1", server(plain).getString("address"))
        assertEquals(1080, server(plain).getInt("port"))
        assertFalse(server(plain).has("users"))

        val withPass = XrayConfigBuilder.parseOutbound("socks://user:pa%40ss@s.example.com:1080#p")
        val user = server(withPass).getJSONArray("users").getJSONObject(0)
        assertEquals("user", user.getString("user"))
        assertEquals("pa@ss", user.getString("pass"))

        val base64Cred = XrayConfigBuilder.parseOutbound("socks://" + b64("u2:p2") + "@s.example.com:1081")
        assertEquals("u2", server(base64Cred).getJSONArray("users").getJSONObject(0).getString("user"))

        assertEquals(
            "s.example.com" to 1080,
            XrayConfigBuilder.endpointOf("socks://s.example.com:1080")
        )
    }

    @Test
    fun socksInboundDisallowsUnknownDestByDefault() {
        val config = XrayConfigBuilder.buildConfig("vless://$uuid@example.com:443#t")
        val inbounds = JSONObject(config).getJSONArray("inbounds")
        val socks = inbounds.getJSONObject(0)
        val settings = socks.getJSONObject("settings")
        assertFalse(settings.getBoolean("rejectUnknownDest"))
    }

    @Test
    fun tlsAllowsInsecureWhenParamSet() {
        val config = XrayConfigBuilder.buildConfig(
            "vless://$uuid@example.com:443?type=tcp&security=tls&allowInsecure=1#t"
        )
        val outbounds = JSONObject(config).getJSONArray("outbounds")
        val proxy = outbounds.getJSONObject(0)
        val tls = proxy.getJSONObject("streamSettings").getJSONObject("tlsSettings")
        assertTrue(tls.getBoolean("allowInsecure"))
    }

    @Test
    fun tlsDisallowsInsecureByDefault() {
        val config = XrayConfigBuilder.buildConfig(
            "vless://$uuid@example.com:443?type=tcp&security=tls#t"
        )
        val outbounds = JSONObject(config).getJSONArray("outbounds")
        val proxy = outbounds.getJSONObject(0)
        val tls = proxy.getJSONObject("streamSettings").getJSONObject("tlsSettings")
        assertFalse(tls.getBoolean("allowInsecure"))
    }
}
