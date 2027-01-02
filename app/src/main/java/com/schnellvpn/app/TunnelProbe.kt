package com.schnellvpn.app

import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Socket
import java.net.SocketTimeoutException
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory

/**
 * بررسی واقعی عبور دیتا از تونل + اندازه‌گیری تأخیر.
 *
 * «پینگ» فقط می‌گوید پورت سرور از گوشی قابل دسترس است؛ ولی ممکن است کانفیگ
 * اشتباه باشد و دیتا رد نشود. این کلاس از طریق SOCKS محلی Xray یک درخواست
 * واقعی می‌فرستد تا هم سالم بودن مسیر و هم تأخیر واقعی آن اندازه‌گیری شود.
 *
 * مهم: اتصال از طریق SOCKS5 **دستی** انجام می‌شود (نه HttpURLConnection) تا
 * مطمئن باشیم ترافیک واقعاً از پورت محلی Xray و سرور راه دور عبور می‌کند.
 * HttpURLConnection روی بعضی نسخه‌های اندروید پروکسی SOCKS را نادیده می‌گرفت و
 * درخواست مستقیم (خارج از تونل) با عدد الکی ۱-۲ میلی‌ثانیه موفق می‌شد.
 *
 * نکته‌ی سرعت: [timeoutMs] یک «بودجه‌ی کل» است، نه زمان هر تلاش. هدف‌ها هم
 * سبک انتخاب شده‌اند (generate_204) تا یک رفت‌وبرگشت سریع اندازه‌گیری شود.
 */
object TunnelProbe {

    private data class HttpTarget(val host: String, val port: Int, val path: String)

    private val HTTP_ENDPOINTS = listOf(
        HttpTarget("www.gstatic.com", 443, "/generate_204"),   // هدف استاندارد تست تأخیر
        HttpTarget("cp.cloudflare.com", 443, "/generate_204"),
        HttpTarget("1.1.1.1", 443, "/"),                       // بدون نیاز به DNS
        HttpTarget("www.google.com", 443, "/generate_204"),
        HttpTarget("www.wikipedia.org", 443, "/"),
        HttpTarget("www.microsoft.com", 443, "/"),
        HttpTarget("www.apple.com", 443, "/library/test/success.html"),
        HttpTarget("detectportal.firefox.com", 443, "/success.txt")
    )

    /**
     * اهداف «کاوش سنگین» برای شبکهٔ ملی/فیلترشده: پاسخ واقعی بدنهٔ HTTPS
     * (چند کیلوبایت داده) دانلود می‌شود تا فقط باز شدن سوکت یا هدر پاسخ
     * ملاک نباشد. دو تبادل موفق لازم است تا یک مسیر نصفه‌کاره «سالم» اعلام نشود.
     */
    private val HEAVY_ENDPOINTS = listOf(
        HttpTarget("speed.cloudflare.com", 443, "/__down?bytes=32768"),
        HttpTarget("speed.cloudflare.com", 443, "/__down?bytes=16384"),
        HttpTarget("www.cloudflare.com", 443, "/"),
        HttpTarget("www.wikipedia.org", 443, "/"),
        HttpTarget("www.microsoft.com", 443, "/")
    )

    internal const val HEAVY_TIMEOUT_MS = 12000
    private const val HEAVY_MIN_BYTES = 8192
    private const val HEAVY_MIN_SUCCESSES = 2

    /**
     * «تأخیر واقعی» فقط با یک درخواست HTTPS کامل از داخل تونل اندازه‌گیری می‌شود.
     *
     * قبلاً اگر HTTPS جواب نمی‌داد یک TCP CONNECT خالی از داخل SOCKS زده
     * می‌شد؛ ولی Xray به محض پذیرش SOCKS ممکن است قبل از برقراری اتصال واقعی
     * به مقصد پاسخ موفق بدهد و آن مسیر عدد الکی ۴ms برمی‌گرداند. برای همین
     * TCP-only fallback حذف شده و ملاک موفقیت/تأخیر، پاسخ واقعی HTTP است.
     */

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
    fun probeWithLatency(
        socksPort: Int,
        timeoutMs: Int = DEFAULT_PROBE_TIMEOUT_MS,
        heavy: Boolean = false
    ): Long? {
        val deadline = System.nanoTime() + timeoutMs.toLong() * 1_000_000L

        // ۱) یک درخواست HTTPS واقعی از داخل تونل (سریع‌ترین هدف اول)
        //    هر هدف سهم محدودی از بودجه دارد تا یک هدف مسدود کل بودجه را نبلعد؛
        //    ولی برای بودجه‌های بزرگ‌تر (اتصال/Real Delay) سهم هر هدف بیشتر است
        //    تا handshake سرد روی موبایل ایران الکی Timeout نشود.
        if (heavy) {
            // کاوش سنگین: باید دست‌کم دو تبادل واقعی با بدنهٔ چند کیلوبایتی
            // از داخل تونل موفق شود تا مسیر «سالم» اعلام شود.
            var successes = 0
            var lastLatency: Long? = null
            for (target in HEAVY_ENDPOINTS) {
                val left = remainingMs(deadline)
                if (left < 600) break
                val perTry = minOf(left, 5000)
                val started = System.nanoTime()
                val attemptDeadline = started + perTry.toLong() * 1_000_000L
                try {
                    socks5Connect(socksPort, target.host, target.port, perTry).use { tunnel ->
                        val tls = (SSLSocketFactory.getDefault() as SSLSocketFactory)
                            .createSocket(tunnel, target.host, target.port, true) as SSLSocket
                        tls.use { ssl ->
                            ssl.useClientMode = true
                            val params = ssl.sslParameters
                            params.endpointIdentificationAlgorithm = "HTTPS"
                            if (!isIpLiteral(target.host)) {
                                params.serverNames = listOf(SNIHostName(target.host))
                            }
                            ssl.sslParameters = params
                            ssl.soTimeout = remainingMs(attemptDeadline).coerceAtLeast(1)
                            ssl.startHandshake()

                            val request = "GET ${target.path} HTTP/1.1\r\n" +
                                "Host: ${target.host}\r\n" +
                                "User-Agent: SchnellVPN\r\n" +
                                "Accept: */*\r\n" +
                                "Connection: close\r\n\r\n"
                            ssl.outputStream.write(request.toByteArray(Charsets.US_ASCII))
                            ssl.outputStream.flush()

                            val statusLine = readStatusLine(ssl, attemptDeadline)
                            val code = parseHttpStatusCode(statusLine)
                            if (code != null && code in 200..299) {
                                val body = readBodyBytes(ssl, attemptDeadline, HEAVY_MIN_BYTES)
                                if (body >= HEAVY_MIN_BYTES) {
                                    successes++
                                    lastLatency = elapsedMs(started)
                                    if (successes >= HEAVY_MIN_SUCCESSES) return lastLatency
                                }
                            }
                        }
                    }
                } catch (_: Exception) {
                    // سراغ اندپوینت بعدی می‌رویم
                }
            }
            return null
        }

        val perTarget = if (timeoutMs >= 4000) minOf(timeoutMs / 2, 4000) else 1500
        for (target in HTTP_ENDPOINTS) {
            val left = remainingMs(deadline)
            if (left < 350) break
            val perTry = minOf(left, perTarget)
            val started = System.nanoTime()
            val attemptDeadline = started + perTry.toLong() * 1_000_000L
            try {
                socks5Connect(socksPort, target.host, target.port, perTry).use { tunnel ->
                    val tls = (SSLSocketFactory.getDefault() as SSLSocketFactory)
                        .createSocket(tunnel, target.host, target.port, true) as SSLSocket
                    tls.use { ssl ->
                        ssl.useClientMode = true
                        val params = ssl.sslParameters
                        params.endpointIdentificationAlgorithm = "HTTPS"
                        if (!isIpLiteral(target.host)) {
                            params.serverNames = listOf(SNIHostName(target.host))
                        }
                        ssl.sslParameters = params
                        ssl.soTimeout = remainingMs(attemptDeadline).coerceAtLeast(1)
                        ssl.startHandshake()

                        val request = "GET ${target.path} HTTP/1.1\r\n" +
                            "Host: ${target.host}\r\n" +
                            "User-Agent: SchnellVPN\r\n" +
                            "Accept: */*\r\n" +
                            "Connection: close\r\n\r\n"
                        ssl.outputStream.write(request.toByteArray(Charsets.US_ASCII))
                        ssl.outputStream.flush()

                        val statusLine = readStatusLine(ssl, attemptDeadline)
                        val code = parseHttpStatusCode(statusLine)
                        if (code != null && code in 200..399) {
                            return elapsedMs(started)
                        }
                    }
                }
            } catch (_: Exception) {
                // سراغ اندپوینت بعدی می‌رویم
            }
        }

        return null
    }

    /** Reads up to [minBytes] response body bytes; returns how many were received. */
    private fun readBodyBytes(socket: Socket, deadline: Long, minBytes: Int): Int {
        val input = socket.getInputStream()
        val buf = ByteArray(4096)
        var total = 0
        while (total < minBytes) {
            val left = remainingMs(deadline)
            if (left <= 0) break
            socket.soTimeout = left.coerceAtLeast(1)
            val r = input.read(buf)
            if (r < 0) break
            total += r
        }
        return total
    }

    fun probe(socksPort: Int, timeoutMs: Int = DEFAULT_PROBE_TIMEOUT_MS): Boolean =
        probeWithLatency(socksPort, timeoutMs) != null

    private fun remainingMs(deadlineNanos: Long): Int =
        ((deadlineNanos - System.nanoTime()) / 1_000_000L)
            .coerceIn(Int.MIN_VALUE.toLong(), Int.MAX_VALUE.toLong()).toInt()

    private fun elapsedMs(startedNanos: Long): Long =
        ((System.nanoTime() - startedNanos) / 1_000_000L).coerceAtLeast(1L)

    private fun isIpLiteral(host: String): Boolean =
        Regex("^\\d{1,3}(\\.\\d{1,3}){3}$").matches(host) || host.contains(':')

    /**
     * Opens a TCP socket to 127.0.0.1:[proxyPort], performs the SOCKS5 no-auth
     * handshake and CONNECT to [targetHost]:[targetPort]. The target hostname is
     * sent as a domain name (ATYP=3) so DNS resolution also happens remotely.
     * Throws on any failure; the caller owns the returned connected socket.
     */
    internal fun socks5Connect(
        proxyPort: Int,
        targetHost: String,
        targetPort: Int,
        timeoutMs: Int
    ): Socket {
        val socket = Socket()
        val deadline = System.nanoTime() + timeoutMs.coerceAtLeast(1).toLong() * 1_000_000L
        try {
            socket.tcpNoDelay = true
            socket.soTimeout = timeoutMs.coerceAtLeast(1)
            socket.connect(InetSocketAddress("127.0.0.1", proxyPort), timeoutMs.coerceAtLeast(1))

            val out = socket.getOutputStream()
            val input = socket.getInputStream()

            // Greeting: VER=5, NMETHODS=1, METHOD=0 (no auth)
            out.write(byteArrayOf(0x05, 0x01, 0x00))
            out.flush()
            val greeting = readExactly(input, socket, 2, deadline)
            if (greeting[0].toInt() != 0x05 || greeting[1].toInt() != 0x00) {
                throw IOException("SOCKS5 authentication rejected")
            }

            out.write(encodeSocks5ConnectRequest(targetHost, targetPort))
            out.flush()
            readSocks5Reply(input, socket, deadline)

            socket.soTimeout = timeoutMs.coerceAtLeast(1) // caller sets its own timeouts
            return socket
        } catch (t: Throwable) {
            try { socket.close() } catch (_: Throwable) { }
            throw if (t is IOException) t
            else IOException("SOCKS5 connect failed: ${t.message}", t)
        }
    }

    internal fun encodeSocks5ConnectRequest(host: String, port: Int): ByteArray {
        val out = ByteArrayOutputStream()
        out.write(0x05) // VER
        out.write(0x01) // CMD = CONNECT
        out.write(0x00) // RSV
        val ipv4 = parseIpv4(host)
        if (ipv4 != null) {
            out.write(0x01) // ATYP = IPv4
            out.write(ipv4)
        } else {
            val bytes = host.toByteArray(Charsets.UTF_8)
            require(bytes.isNotEmpty() && bytes.size <= 255) { "Invalid SOCKS5 host" }
            out.write(0x03) // ATYP = domain name
            out.write(bytes.size)
            out.write(bytes)
        }
        out.write((port shr 8) and 0xFF)
        out.write(port and 0xFF)
        return out.toByteArray()
    }

    private fun parseIpv4(host: String): ByteArray? {
        val parts = host.split('.')
        if (parts.size != 4) return null
        val bytes = ByteArray(4)
        for (i in 0 until 4) {
            val part = parts[i]
            if (part.isEmpty() || part.length > 3 || !part.all { it.isDigit() }) return null
            val value = part.toIntOrNull() ?: return null
            if (value !in 0..255) return null
            bytes[i] = value.toByte()
        }
        return bytes
    }

    private fun readSocks5Reply(input: InputStream, socket: Socket, deadline: Long) {
        val head = readExactly(input, socket, 4, deadline)
        if (head[0].toInt() != 0x05) throw IOException("Not a SOCKS5 reply")
        if (head[1].toInt() != 0x00) throw IOException("SOCKS5 connect failed (rep=${head[1]})")
        val addrLen = when (head[3].toInt() and 0xFF) {
            0x01 -> 4
            0x04 -> 16
            0x03 -> readExactly(input, socket, 1, deadline)[0].toInt() and 0xFF
            else -> throw IOException("Bad SOCKS5 address type")
        }
        readExactly(input, socket, addrLen + 2, deadline) // BND.ADDR + BND.PORT
    }

    private fun readExactly(
        input: InputStream,
        socket: Socket,
        count: Int,
        deadline: Long
    ): ByteArray {
        val out = ByteArray(count)
        var read = 0
        while (read < count) {
            val left = remainingMs(deadline)
            if (left <= 0) throw SocketTimeoutException("SOCKS5 deadline")
            socket.soTimeout = left
            val r = input.read(out, read, count - read)
            if (r < 0) throw IOException("SOCKS5 connection closed")
            read += r
        }
        return out
    }

    private fun readStatusLine(socket: Socket, deadline: Long): String {
        val input = socket.getInputStream()
        val buf = ByteArrayOutputStream()
        while (buf.size() < 512) {
            val left = remainingMs(deadline)
            if (left <= 0) throw SocketTimeoutException("HTTP status deadline")
            socket.soTimeout = left
            val b = input.read()
            if (b < 0) break
            if (b == '\n'.code) break
            if (b != '\r'.code) buf.write(b)
        }
        return buf.toString("US-ASCII")
    }

    internal fun parseHttpStatusCode(statusLine: String): Int? {
        val parts = statusLine.trim().split(' ', limit = 3)
        if (parts.size < 2 || !parts[0].startsWith("HTTP/")) return null
        return parts[1].toIntOrNull()?.takeIf { it in 100..599 }
    }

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
