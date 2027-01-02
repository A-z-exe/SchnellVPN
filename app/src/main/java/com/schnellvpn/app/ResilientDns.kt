package com.schnellvpn.app

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.Proxy
import java.net.URL
import java.net.URLEncoder

/**
 * Bootstrap DNS مقاوم برای دامنه‌ی سرورها.
 *
 * در فیلترینگ شدید، DNS اپراتور مسموم (پاسخ‌هایی مثل 10.10.34.34) یا کامل
 * مسدود می‌شود و DNS داخلی خود Xray (۱.۱.۱.۱:53 / ۸.۸.۸.۸:53) هم معمولاً
 * هجک می‌شود. این کلاس دامنه را از طریق DoH روی آدرس IP مستقیم (بدون نیاز به
 * DNS) حل می‌کند، سپس DNS سیستم و در نهایت آخرین IP سالم ذخیره‌شده را
 * برمی‌گرداند. IP فقط در outbound پین می‌شود و SNI/Host دست‌نخورده می‌ماند.
 */
object ResilientDns {

    private const val PREFS = "schnellvpn_dns_cache"
    private const val CACHE_MAX_AGE_MS = 24 * 3600 * 1000L
    private const val DOH_TIMEOUT_MS = 2000
    private const val OS_TIMEOUT_MS = 1500
    private const val MAX_BODY = 64 * 1024

    // DoH endpoints are addressed by IP literal, whose TLS certificate includes
    // the IP, so reaching them never depends on the (possibly poisoned) system DNS.
    private val DOH_ENDPOINTS = listOf(
        Triple("1.1.1.1", "https://1.1.1.1/dns-query?name=%s&type=A", "application/dns-json"),
        Triple("8.8.8.8", "https://8.8.8.8/resolve?name=%s&type=A", "application/json")
    )

    /** True for a globally routable IPv4 literal (rejects block pages / private ranges). */
    fun isPublicIpv4(value: String?): Boolean {
        val text = value?.trim().orEmpty()
        val parts = text.split('.')
        if (parts.size != 4) return false
        val octets = IntArray(4)
        for (i in 0..3) {
            val p = parts[i]
            if (p.isEmpty() || p.length > 3 || !p.all { it.isDigit() }) return false
            val n = p.toIntOrNull() ?: return false
            if (n !in 0..255) return false
            octets[i] = n
        }
        val a = octets[0]
        val b = octets[1]
        if (a == 0 || a == 10 || a == 127 || a >= 224) return false
        if (a == 100 && b in 64..127) return false
        if (a == 169 && b == 254) return false
        if (a == 172 && b in 16..31) return false
        if (a == 192 && b == 168) return false
        if (a == 192 && b == 0 && octets[2] == 0) return false
        if (a == 198 && b in 18..19) return false
        if (a == 192 && b == 0 && octets[2] == 2) return false
        if (a == 198 && b == 51 && octets[2] == 100) return false
        if (a == 203 && b == 0 && octets[2] == 113) return false
        return true
    }

    fun isIpLiteral(host: String): Boolean {
        val h = host.trim()
        if (h.isEmpty()) return false
        if (h.contains(':')) return true // IPv6 literal
        val parts = h.split('.')
        if (parts.size != 4) return false
        return parts.all { p -> p.isNotEmpty() && p.length <= 3 && p.all { it.isDigit() } && (p.toIntOrNull() ?: 256) in 0..255 }
    }

    /** Extract the first globally routable A record from a DoH JSON response. */
    fun parseDohAnswers(payload: String): String? {
        return try {
            val data = JSONObject(payload)
            val answers = data.optJSONArray("Answer") ?: return null
            for (i in 0 until answers.length()) {
                val answer = answers.optJSONObject(i) ?: continue
                if (answer.optInt("type", 0) != 1) continue
                val ip = answer.optString("data", "").trim()
                if (isPublicIpv4(ip)) return ip
            }
            null
        } catch (e: Exception) {
            null
        }
    }

    private fun readLimited(conn: HttpURLConnection): String {
        conn.inputStream.use { input ->
            val out = ByteArrayOutputStream()
            val buf = ByteArray(4096)
            var total = 0
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                total += n
                if (total > MAX_BODY) break
                out.write(buf, 0, n)
            }
            return String(out.toByteArray(), Charsets.UTF_8)
        }
    }

    private fun dohLookup(host: String, baseUrl: String, accept: String): String? {
        return try {
            val encoded = URLEncoder.encode(host, "UTF-8").replace("+", "%20")
            val url = URL(String.format(baseUrl, encoded))
            val conn = url.openConnection(Proxy.NO_PROXY) as HttpURLConnection
            try {
                conn.connectTimeout = DOH_TIMEOUT_MS
                conn.readTimeout = DOH_TIMEOUT_MS
                conn.setRequestProperty("User-Agent", "SchnellVPN-DNS/1.0")
                conn.setRequestProperty("Accept", accept)
                if (conn.responseCode != 200) return null
                parseDohAnswers(readLimited(conn))
            } finally {
                conn.disconnect()
            }
        } catch (e: Exception) {
            null
        }
    }

    private fun osLookup(host: String, timeoutMs: Int): String? {
        val holder = arrayOfNulls<String>(1)
        val worker = Thread({
            try {
                holder[0] = InetAddress.getByName(host).hostAddress
            } catch (_: Exception) {
            }
        }, "schnellvpn-dns")
        worker.isDaemon = true
        worker.start()
        try {
            worker.join(timeoutMs.toLong())
        } catch (_: InterruptedException) {
        }
        return holder[0]
    }

    private fun cached(context: Context, host: String, allowStale: Boolean): String? {
        val raw = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
            .getString(host, null) ?: return null
        val sep = raw.lastIndexOf('|')
        if (sep <= 0) return null
        val ip = raw.substring(0, sep)
        val ts = raw.substring(sep + 1).toLongOrNull() ?: return null
        if (!isPublicIpv4(ip)) return null
        val age = System.currentTimeMillis() - ts
        if (age < 0 || (!allowStale && age > CACHE_MAX_AGE_MS)) return null
        return ip
    }

    private fun remember(context: Context, host: String, ip: String) {
        try {
            context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .putString(host, "$ip|${System.currentTimeMillis()}").apply()
        } catch (_: Exception) {
        }
    }

    /**
     * Resolve [host] despite poisoned/blocked DNS: fresh cache -> DoH over IP
     * literals -> OS resolver -> stale cache. Returns null for IP literals or
     * when no answer is available. Blocking: call from an IO thread.
     */
    fun resolve(context: Context, host: String): String? {
        val name = host.trim()
        if (name.isEmpty() || isIpLiteral(name)) return null
        cached(context, name, allowStale = false)?.let { return it }

        for ((_, template, accept) in DOH_ENDPOINTS) {
            val ip = dohLookup(name, template, accept)
            if (ip != null) {
                remember(context, name, ip)
                return ip
            }
        }

        val osIp = osLookup(name, OS_TIMEOUT_MS)
        if (isPublicIpv4(osIp)) {
            remember(context, name, osIp!!)
            return osIp
        }
        return cached(context, name, allowStale = true)
    }

    /** Resolve many hosts concurrently (same resilience order, persisted cache shared). */
    suspend fun resolveAll(context: Context, hosts: Collection<String>): Map<String, String> =
        withContext(Dispatchers.IO) {
            val unique = hosts.map { it.trim() }.filter { it.isNotEmpty() && !isIpLiteral(it) }.distinct()
            if (unique.isEmpty()) return@withContext emptyMap()
            coroutineScope {
                unique.map { host ->
                    async {
                        val ip = resolve(context, host)
                        if (ip != null) host to ip else null
                    }
                }.awaitAll().filterNotNull().toMap()
            }
        }
}
