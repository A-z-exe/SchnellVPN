package com.schnellvpn.app

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.Socket
import java.net.URL

/**
 * بررسی واقعی عبور دیتا از تونل + اندازه‌گیری تأخیر.
 *
 * «پینگ» فقط می‌گوید پورت سرور از گوشی قابل دسترس است؛ ولی ممکن است کانفیگ
 * اشتباه باشد و دیتا رد نشود. این کلاس از طریق SOCKS محلی Xray یک درخواست
 * واقعی می‌فرستد تا هم سالم بودن مسیر و هم تأخیر واقعی آن اندازه‌گیری شود.
 *
 * نکته‌ی سرعت: [timeoutMs] یک «بودجه‌ی کل» است، نه زمان هر تلاش. هدف‌ها هم
 * سبک انتخاب شده‌اند (generate_204) تا یک رفت‌وبرگشت سریع اندازه‌گیری شود.
 * قبلاً اولین هدف 1.1.1.1 بود که در بسیاری از شبکه‌ها کند/مسدود است و باعث
 * می‌شد زمان اتصال و پینگ الکی چند ثانیه شود.
 */
object TunnelProbe {

    private val HTTP_ENDPOINTS = listOf(
        "https://www.gstatic.com/generate_204",   // هدف استاندارد تست تأخیر
        "https://cp.cloudflare.com/generate_204",
        "https://1.1.1.1/"                        // بدون نیاز به DNS
    )

    private val TCP_TARGETS = listOf(
        "1.1.1.1" to 443,
        "8.8.8.8" to 53,
        "9.9.9.9" to 53
    )

    /**
     * بودجهٔ پیش‌فرض یک کاوش (1.6.9: 3000ms).
     *
     * 1.7.3-1.7.9 این مقدار را به 1200ms رسانده بود؛ روی موبایل ایران یک
     * درخواست واقعی از تونلِ تازه (mux/TLS سرد) اغلب بیشتر طول می‌کشد و
     * تونلِ سالم «مرده» اعلام می‌شد → Timeout در لیست و قطع‌های بی‌مورد.
     */
    internal const val DEFAULT_PROBE_TIMEOUT_MS = 3000

    /**
     * اگر تونل کار کند، تأخیر واقعی (میلی‌ثانیه) را برمی‌گرداند؛ در غیر این صورت null.
     * کل زمان صرف‌شده هرگز از [timeoutMs] بیشتر نمی‌شود.
     */
    fun probeWithLatency(socksPort: Int, timeoutMs: Int = DEFAULT_PROBE_TIMEOUT_MS): Long? {
        val proxy = Proxy(Proxy.Type.SOCKS, InetSocketAddress("127.0.0.1", socksPort))
        val deadline = System.currentTimeMillis() + timeoutMs

        // ۱) یک درخواست HTTP واقعی از داخل تونل (سریع‌ترین هدف اول)
        for (urlStr in HTTP_ENDPOINTS) {
            val left = (deadline - System.currentTimeMillis()).toInt()
            if (left < 350) break
            // مثل 1.6.9: هر هدف حداکثر 1500ms تا یک هدف مسدود کل بودجه را نبلعد.
            val perTry = minOf(left, 1500)
            val started = System.currentTimeMillis()
            try {
                val conn = URL(urlStr).openConnection(proxy) as HttpURLConnection
                conn.connectTimeout = perTry
                conn.readTimeout = perTry
                conn.instanceFollowRedirects = false
                conn.requestMethod = "GET"
                val code = conn.responseCode
                try { conn.inputStream?.close() } catch (_: Exception) { }
                conn.disconnect()
                if (code in 200..399) return (System.currentTimeMillis() - started).coerceAtLeast(1L)
            } catch (_: Exception) {
                // سراغ اندپوینت بعدی می‌رویم
            }
        }

        // ۲) اگر HTTP بسته بود، یک TCP CONNECT ساده از داخل تونل
        for ((host, port) in TCP_TARGETS) {
            val left = (deadline - System.currentTimeMillis()).toInt()
            if (left < 250) break
            val started = System.currentTimeMillis()
            try {
                Socket(proxy).use { s ->
                    s.connect(InetSocketAddress(host, port), minOf(left, 3000))
                    if (s.isConnected) return (System.currentTimeMillis() - started).coerceAtLeast(1L)
                }
            } catch (_: Exception) {
                // سراغ هدف بعدی می‌رویم
            }
        }
        return null
    }

    fun probe(socksPort: Int, timeoutMs: Int = DEFAULT_PROBE_TIMEOUT_MS): Boolean =
        probeWithLatency(socksPort, timeoutMs) != null

    /**
     * DIAGNOSTIC UDP/QUIC test: does UDP traffic flow through the tunnel?
     *
     * YouTube and Instagram use QUIC (UDP) first. If the Xray UDP relay or the
     * server-side UDP forwarding is broken, these apps never open even though
     * TCP/HTTP works. This test sends a real DNS-over-UDP query (A google.com
     * to 1.1.1.1:53) through the local SOCKS5 UDP relay and checks for a valid
     * DNS response. It returns the round-trip latency or null (UDP broken).
     *
     * This is a diagnostic only — it is NOT used for the connect/health check,
     * so it can never report "timeout" as success on the main path.
     */
    fun probeUdp(socksPort: Int, timeoutMs: Int = 4000): Long? {
        val control = try {
            Socket(InetAddress.getByName("127.0.0.1"), socksPort)
        } catch (e: Exception) {
            return null
        }
        val udp = try {
            DatagramSocket()
        } catch (e: Exception) {
            try { control.close() } catch (_: Exception) {}
            return null
        }
        control.use { c ->
            c.soTimeout = 3000
            udp.soTimeout = (timeoutMs / 2).coerceIn(500, 8000)
            try {
                // 1) SOCKS5 UDP ASSOCIATE over a plain TCP control channel.
                val req = byteArrayOf(
                    0x05, 0x02, 0x00, 0x01,  // VER=5 CMD=2 RSV=0 ATYP=IPv4
                    0, 0, 0, 0, 0, 0          // DstAddr=0.0.0.0 DstPort=0
                )
                c.getOutputStream().write(req)
                c.getOutputStream().flush()
                val head = readFully(c.getInputStream(), 4)
                if (head.size < 4 || head[0].toInt() != 5 || head[1].toInt() != 0) return null

                // 2) DNS A query for google.com, framed for SOCKS5 UDP, to 1.1.1.1:53.
                val dns = buildDnsQuery()
                val payload = ByteArray(10 + dns.size).also {
                    it[0] = 0x00; it[1] = 0x05; it[2] = 0x00; it[3] = 0x01
                    it[4] = 0x01; it[5] = 0x01; it[6] = 0x01; it[7] = 0x53 // 1.1.1.1:53
                    it[8] = ((dns.size shr 8) and 0xFF).toByte()
                    it[9] = (dns.size and 0xFF).toByte()
                    dns.copyInto(it, 10)
                }
                val started = System.currentTimeMillis()
                udp.send(DatagramPacket(payload, payload.size, InetSocketAddress("127.0.0.1", socksPort)))

                // 3) Read the SOCKS5-framed DNS reply and verify it is a real answer.
                val buf = ByteArray(512)
                val pkt = DatagramPacket(buf, buf.size)
                udp.receive(pkt)
                if (!isValidDnsReply(pkt)) return null
                return (System.currentTimeMillis() - started).coerceAtLeast(1L)
            } catch (e: Exception) {
                return null
            } finally {
                try { udp.close() } catch (_: Exception) {}
            }
        }
    }

    /** Reads up to [n] bytes without blocking past a single available chunk (Android-safe). */
    private fun readFully(inStream: java.io.InputStream, n: Int): ByteArray {
        val out = ByteArray(n)
        var read = 0
        while (read < n) {
            val r = inStream.read(out, read, n - read)
            if (r < 0) break
            read += r
        }
        return if (read == n) out else out.copyOf(read)
    }

    private fun buildDnsQuery(): ByteArray = byteArrayOf(
        0x12, 0x34,   // ID
        0x01, 0x00,   // RD
        0x00, 0x01,   // QD
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x07, 'g'.code.toByte(), 'o'.code.toByte(), 'o'.code.toByte(), 'g'.code.toByte(),
        'l'.code.toByte(), 'e'.code.toByte(), 0x03, 'c'.code.toByte(), 'o'.code.toByte(),
        'm'.code.toByte(), 0x00,
        0x00, 0x01,   // QTYPE A
        0x00, 0x01    // QCLASS IN
    )

    private fun isValidDnsReply(reply: DatagramPacket): Boolean {
        // The reply may be SOCKS5-framed (10-byte header) or raw DNS; accept both.
        val bytes = ByteArray(reply.length).also { b ->
            System.arraycopy(reply.data, reply.offset, b, 0, reply.length)
        }
        if (bytes.size < 12) return false
        var offset = 0
        if (bytes.size >= 16 && bytes[0].toInt() == 0 && bytes[1].toInt() == 5) {
            // SOCKS5 UDP reply: strip the framing header.
            val len = ((bytes[8].toInt() and 0xFF) shl 8) or (bytes[9].toInt() and 0xFF)
            if (bytes.size < 10 + len) return false
            offset = 10
            if (offset + 12 > bytes.size) return false
        }
        val dns = bytes.copyOfRange(offset, bytes.size)
        if (dns.size < 12) return false
        // ID must match, QR=1 (response).
        val id = ((dns[0].toInt() and 0xFF) shl 8) or (dns[1].toInt() and 0xFF)
        val qr = (dns[2].toInt() and 0xFF) shr 4
        return id == 0x1234 && qr == 1
    }
}
