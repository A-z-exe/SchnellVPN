package com.schnellvpn.app

import android.content.Context
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import libv2ray.CoreCallbackHandler
import libv2ray.CoreController
import libv2ray.Libv2ray
import java.io.ByteArrayOutputStream
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.SocketTimeoutException
import javax.net.ssl.SNIHostName
import javax.net.ssl.SSLSocket
import javax.net.ssl.SSLSocketFactory

/**
 * «تست سرعت» ساده و واقعی:
 * یک فایل کوچک (~۲ مگابایت) را از داخل تونل همان سرور دانلود می‌کند و
 * سرعت تقریبی دانلود (Mbps) را برمی‌گرداند.
 *
 * - اگر VPN وصل باشد و همان سرور انتخاب‌شده فعال باشد، از تونل فعلی (پورت SOCKS
 *   محلی سرویس) استفاده می‌شود.
 * - در غیر این صورت یک هسته‌ی موقت Xray فقط برای همان کانفیگ بالا می‌آید؛
 *   دقیقاً مثل RealDelayTester. هیچ تنظیم سیستمی یا ادعای الکی تغییر نمی‌دهد.
 */
object SpeedTester {

    private const val TAG = "SchnellVPN"
    private const val MAX_BYTES = 2_000_000
    private const val MIN_USEFUL_BYTES = 64 * 1024
    private const val TOTAL_TIMEOUT_MS = 16_000
    private const val PER_TARGET_TIMEOUT_MS = 9_000
    private const val CONNECT_TIMEOUT_MS = 6_000

    /** (host, path) — OVH اول (در ایران مستقیم هم جواب می‌دهد)، بعد Cloudflare. */
    private val DOWNLOAD_TARGETS = listOf(
        "proof.ovh.net" to "/files/1Mb.dat",
        "speed.cloudflare.com" to "/__down?bytes=$MAX_BYTES"
    )

    private val callback = object : CoreCallbackHandler {
        override fun startup(): Long = 0
        override fun shutdown(): Long = 0
        override fun onEmitStatus(code: Long, message: String?): Long = 0
    }

    /** دانلود آزمایشی از طریق یک پورت SOCKS محلی؛ خروجی Mbps یا null. */
    suspend fun downloadViaSocks(proxyPort: Int): Double? = withContext(Dispatchers.IO) {
        val deadline = System.nanoTime() + TOTAL_TIMEOUT_MS.toLong() * 1_000_000L
        for ((host, path) in DOWNLOAD_TARGETS) {
            val left = remainingMs(deadline)
            if (left < 1500) break
            val budget = minOf(left, PER_TARGET_TIMEOUT_MS)
            val mbps = try {
                downloadOne(proxyPort, host, path, budget)
            } catch (e: Exception) {
                Log.d(TAG, "speed target $host failed: ${e.message}")
                null
            }
            if (mbps != null) return@withContext mbps
        }
        null
    }

    /**
     * برای کانفیگ مشخص یک هسته‌ی موقت بالا می‌آورد و سرعت دانلود را می‌سنجد.
     * خروجی Mbps یا null (هسته بالا نیامد / دانلود ناموفق).
     */
    suspend fun downloadWithTempCore(context: Context, link: String): Double? =
        withContext(Dispatchers.IO) {
            val port = findFreePort() ?: return@withContext null
            val resolvedAddress = XrayConfigBuilder.endpointOf(link)?.first?.let {
                ResilientDns.resolve(context, it)
            }
            val config = try {
                XrayConfigBuilder.buildConfig(
                    link, port, 0, null, smartRouting = false,
                    resolvedAddress = resolvedAddress
                )
            } catch (e: Exception) {
                Log.w(TAG, "speed temp config failed: ${e.message}")
                return@withContext null
            }
            val controller = CoreController(callback)
            var started = false
            try {
                try {
                    Libv2ray.initCoreEnv(context.filesDir.absolutePath, "")
                } catch (e: Exception) {
                    Log.w(TAG, "initCoreEnv: ${e.message}")
                }
                controller.startLoop(config, 0)
                started = true
                var ready = false
                for (attempt in 0 until 40) {
                    if (canConnect(port)) { ready = true; break }
                    delay(100)
                }
                if (!ready) return@withContext null
                downloadViaSocks(port)
            } catch (e: Exception) {
                Log.w(TAG, "speed temp core failed: ${e.message}")
                null
            } finally {
                if (started) {
                    try { controller.stopLoop() } catch (e: Exception) {
                        Log.w(TAG, "stop speed temp core: ${e.message}")
                    }
                }
            }
        }

    private fun downloadOne(proxyPort: Int, host: String, path: String, timeoutMs: Int): Double? {
        val deadline = System.nanoTime() + timeoutMs.toLong() * 1_000_000L
        TunnelProbe.socks5Connect(
            proxyPort, host, 443,
            minOf(timeoutMs, CONNECT_TIMEOUT_MS)
        ).use { tunnel ->
            val tls = (SSLSocketFactory.getDefault() as SSLSocketFactory)
                .createSocket(tunnel, host, 443, true) as SSLSocket
            tls.use { ssl ->
                ssl.useClientMode = true
                val params = ssl.sslParameters
                params.endpointIdentificationAlgorithm = "HTTPS"
                params.serverNames = listOf(SNIHostName(host))
                ssl.sslParameters = params
                ssl.soTimeout = remainingMs(deadline).coerceAtLeast(1)
                ssl.startHandshake()

                val request = "GET $path HTTP/1.1\r\n" +
                    "Host: $host\r\n" +
                    "User-Agent: SchnellVPN\r\n" +
                    "Accept: */*\r\n" +
                    "Connection: close\r\n\r\n"
                ssl.outputStream.write(request.toByteArray(Charsets.US_ASCII))
                ssl.outputStream.flush()

                val input = ssl.inputStream
                val headerBuf = ByteArrayOutputStream()
                var tail = 0
                var headerDone = false
                while (!headerDone) {
                    val left = remainingMs(deadline)
                    if (left <= 0) return null
                    ssl.soTimeout = left
                    val b = input.read()
                    if (b < 0) return null
                    headerBuf.write(b)
                    tail = (tail shl 8) or (b and 0xFF)
                    if (tail == 0x0D0A0D0A) headerDone = true
                    if (headerBuf.size() > 16 * 1024) return null
                }
                val statusLine = headerBuf.toString("US-ASCII").lineSequence().firstOrNull().orEmpty()
                val code = TunnelProbe.parseHttpStatusCode(statusLine)
                if (code == null || code !in 200..299) return null

                val started = System.nanoTime()
                var total = 0
                val buf = ByteArray(16 * 1024)
                while (total < MAX_BYTES) {
                    val left = remainingMs(deadline)
                    if (left <= 0) break
                    ssl.soTimeout = left
                    val read = try {
                        input.read(buf)
                    } catch (e: SocketTimeoutException) {
                        -1
                    }
                    if (read < 0) break
                    total += read
                }
                val elapsedSec = (System.nanoTime() - started) / 1_000_000_000.0
                if (total < MIN_USEFUL_BYTES || elapsedSec < 0.02) return null
                return (total * 8.0 / elapsedSec) / 1_000_000.0
            }
        }
    }

    private fun remainingMs(deadlineNanos: Long): Int =
        ((deadlineNanos - System.nanoTime()) / 1_000_000L)
            .coerceIn(Int.MIN_VALUE.toLong(), Int.MAX_VALUE.toLong()).toInt()

    private fun canConnect(port: Int): Boolean = try {
        Socket().use { it.connect(InetSocketAddress("127.0.0.1", port), 250) }
        true
    } catch (e: Exception) {
        false
    }

    private fun findFreePort(): Int? {
        for (candidate in 0 until 20) {
            val port = 25000 + candidate * 137
            try {
                ServerSocket(port).use { }
                return port
            } catch (e: Exception) {
                // امتحان پورت بعدی
            }
        }
        return null
    }
}
