package com.schnellvpn.app

import android.content.Context
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import libv2ray.CoreCallbackHandler
import libv2ray.CoreController
import libv2ray.Libv2ray
import org.json.JSONObject
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket

/**
 * موتور «پازل پروتکل» (Protocol Puzzle Tuner):
 *
 * برای هر سرور، مجموعه‌ای از ترکیباتِ امن (variant) می‌سازد و آن‌ها را در یک
 * هسته‌ی موقت Xray (مشابه RealDelayTester) به‌صورت موازی تست می‌کند.
 * منطق امتیازدهی قطعی است:
 *   1. اولویت با موفقیت (non-null latency)
 *   2. در برابر تساوی، RTT کمتر برنده
 *   3. در برابر تساوی مجدد، ترتیبِ ترکیبات (deterministic)
 *
 * ترکیب برنده در ProtocolStore ذخیره می‌شود و در زمان اتصال واقعی
 * (اگر smartProtocol فعال باشد) روی کانفیگ اعمال می‌شود.
 * اگر اتصال با ترکیب ذخیره‌شده timeout خورد، به کانفیگ اصلی fallback می‌شود.
 */
object ProtocolTuner {

    private const val TAG = "ProtocolTuner"
    /**
     * سقف اندازه‌گیری هر ترکیب؛ با RealDelayTester.MAX_MS یکسان می‌ماند تا
     * بودجه‌ی 1.6.9 (4000ms) هرگز افت نکند (نگهبان: ProtocolTunerTest).
     */
    internal const val MAX_MS = 4000
    /** حداکثر تعداد ترکیبات برای هر سرور (امنیت عملکرد). */
    internal const val MAX_VARIANTS = 8
    /** پورت پایه جداگانه برای تست protocol tuner (از RealDelayTester جدا). */
    private const val BASE_PORT_START = 26000
    private const val BASE_PORT_CANDIDATES = 20

    // ================================================================
    // Model
    // ================================================================

    /** یک ترکیب تستی (تغییرات نسبت به outbound اصلی). */
    data class Variant(
        val name: String,                        // نام نمایشی: "Chrome", "No Flow", "Mux 8" …
        val tweaks: Map<String, String>          // کلیدها: "fp", "flow", "mux", "tfo"
    ) {
        /** کلیدِ یکتا برای ذخیره/مقایسه (مثال: "fp=chrome,mux=8,flow=off,tfo=on"). */
        val key: String
            get() = tweaks.entries.sortedBy { it.key }
                .joinToString(",") { "${it.key}=${it.value}" }

        override fun toString(): String = "$name ($key)"
    }

    /** نتیجه تست یک ترکیب. */
    data class VariantResult(
        val variant: Variant,
        val ok: Boolean,
        val ms: Int?
    )

    /** نتیجه نهایی tuner برای یک سرور. */
    data class TuneResult(
        val results: List<VariantResult>,
        val bestIndex: Int
    ) {
        val bestVariant: Variant = results[bestIndex].variant
        val bestOk: Boolean = results[bestIndex].ok
        val bestMs: Int? = results[bestIndex].ms
        /** true فقط وقتی برنده، کانفیگِ اصلیِ تغییرنکرده باشد. */
        val bestIsBase: Boolean = bestVariant.tweaks.isEmpty()
    }

    // ================================================================
    // Public API
    // ================================================================

    /**
     * لیست ترکیبات امن برای یک لینک را تولید می‌کند (pure، قابل تست واحد).
     * ترتیب deterministic: base → fp variants → flow-off → mux variants → tfo-off.
     */
    fun generateVariants(link: String): List<Variant> {
        val variants = mutableListOf<Variant>()

        // 0. Base (خالص لینک اصلی، بدون تغییر)
        variants += Variant("اصلی", emptyMap())

        // parse outbound برای تصمیم‌گیری‌های شرطی
        val ob: JSONObject?
        try {
            ob = XrayConfigBuilder.parseOutbound(link)
        } catch (e: Exception) {
            // لینک قابل پارس نیست → فقط base برمی‌گردان
            return variants
        }

        val protocol = ob.optString("protocol", "")
        val ss = ob.optJSONObject("streamSettings")
        val security = ss?.optString("security", "none")
        val hasFlow = (protocol == "vless" && ob.optJSONObject("settings")
            ?.optJSONArray("vnext")?.optJSONObject(0)
            ?.optJSONArray("users")?.optJSONObject(0)
            ?.has("flow") == true)
        val currentFp = ss?.let {
            val tls = it.optJSONObject("tlsSettings")
            val reality = it.optJSONObject("realitySettings")
            tls?.optString("fingerprint")
                ?: reality?.optString("fingerprint")
                ?: "chrome"
        } ?: "chrome"
        val currentMux = ob.optJSONObject("mux")?.optBoolean("enabled") == true
        val hasSockopt = ss?.has("sockopt") == true
        val currentTfo = hasSockopt && ss.optJSONObject("sockopt")?.optBoolean("tcpFastOpen", true) == true

        // 1. Fingerprint variants (فقط برای TLS/Reality)
        if (security == "tls" || security == "reality") {
            val fps = listOf("chrome", "firefox", "safari").filter { it != currentFp }
            for (fp in fps) {
                if (variants.size >= MAX_VARIANTS) break
                variants += Variant(
                    name = when (fp) {
                        "chrome" -> "Chrome"
                        "firefox" -> "Firefox"
                        "safari" -> "Safari"
                        else -> fp
                    },
                    tweaks = mapOf("fp" to fp)
                )
            }
        }

        // 2. Flow off (برای VLESS با flow که برخی سرورها آن را رد می‌کنند)
        if (hasFlow && variants.size < MAX_VARIANTS) {
            variants += Variant("بدون Flow", mapOf("flow" to "off"))
        }

        // 3. Mux variants (برای پروتکل‌هایی که mux پشتیبانی می‌کنند)
        // panel JSON mux ندارد؛ share links فقط با ?mux=N فعال می‌شود.
        // ما هم mux=8 و هم mux=16 را تست می‌کنیم (اگر الان off است).
        val muxProtocols = setOf("vless", "vmess", "trojan")
        if (muxProtocols.contains(protocol) && !hasFlow && variants.size < MAX_VARIANTS) {
            // فقط اگر الان off است؛ اگر کاربر ?mux=8 داده است، variant اضافه نمی‌کنیم
            if (!currentMux) {
                if (variants.size < MAX_VARIANTS) {
                    variants += Variant("Mux 8", mapOf("mux" to "8"))
                }
                if (variants.size < MAX_VARIANTS) {
                    variants += Variant("Mux 16", mapOf("mux" to "16"))
                }
            }
        }

        // 4. TFO off (برخی سرورها/مسیریاب‌ها با TFO مشکل دارند)
        if (hasSockopt && currentTfo && variants.size < MAX_VARIANTS) {
            variants += Variant("بدون TFO", mapOf("tfo" to "off"))
        }

        return variants.take(MAX_VARIANTS)
    }

    /**
     * تغییرات یک Variant را روی outbound JSON اصلی اعمال می‌کند (pure).
     * بازگرداندن مقدار: JSON stringِ outbound کامل با tag="proxy".
     */
    fun applyVariant(baseLink: String, variant: Variant): String {
        val ob = XrayConfigBuilder.parseOutbound(baseLink)
        val ss = ob.optJSONObject("streamSettings") ?: JSONObject().also { ob.put("streamSettings", it) }

        variant.tweaks.forEach { (key, value) ->
            when (key) {
                "fp" -> {
                    // TLS
                    val tls = ss.optJSONObject("tlsSettings")
                    if (tls != null) {
                        tls.put("fingerprint", value)
                    }
                    // Reality
                    val reality = ss.optJSONObject("realitySettings")
                    if (reality != null) {
                        reality.put("fingerprint", value)
                    }
                }
                "flow" -> {
                    if (value == "off") {
                        val vnext = ob.optJSONObject("settings")?.optJSONArray("vnext")?.optJSONObject(0)
                        vnext?.optJSONArray("users")?.optJSONObject(0)?.remove("flow")
                    }
                }
                "mux" -> {
                    val concurrency = value.toIntOrNull() ?: 8
                    ob.put("mux", JSONObject().apply {
                        put("enabled", true)
                        put("concurrency", concurrency.coerceIn(1, 128))
                    })
                }
                "tfo" -> {
                    if (value == "off") {
                        val sockopt = ss.optJSONObject("sockopt") ?: JSONObject().also { ss.put("sockopt", it) }
                        sockopt.put("tcpFastOpen", false)
                        // tcpNoDelay را حفظ می‌کنیم
                    }
                }
            }
        }

        // همیشه tag = proxy برای سازگاری با builder
        ob.put("tag", "proxy")
        return ob.toString()
    }

    /**
     * اعتبارسنجی outbound ذخیره‌شده در ProtocolStore (pure، قابل تست واحد):
     * باید JSON معتبر باشد، پروتکلش با لینک اصلی یکسان باشد و settings داشته باشد.
     * اگر رد شود، سرویس به کانفیگ اصلی (بدون override) برمی‌گردد.
     */
    fun isValidOutboundOverride(link: String, override: String): Boolean = try {
        val base = XrayConfigBuilder.parseOutbound(link)
        val stored = JSONObject(override)
        val p1 = base.optString("protocol", "")
        val p2 = stored.optString("protocol", "")
        p1.isNotEmpty() && p1 == p2 && stored.has("settings")
    } catch (e: Exception) {
        false
    }

    /**
     * اجرای تست کامل برای یک لینک در هسته‌ی موقت.
     * برمی‌گرداند TuneResult یا null اگر هسته بالا نیامد.
     */
    suspend fun tune(
        context: Context,
        link: String
    ): TuneResult? = withContext(Dispatchers.IO) {
        val variants = generateVariants(link)
        if (variants.size <= 1) {
            Log.d(TAG, "Only base variant for $link, skipping tune")
            return@withContext null
        }

        // تبدیل variantها به outbound JSON strings برای delay probe config
        val variantLinks = variants.map { applyVariant(link, it) }
        val basePort = findFreeBasePort(variantLinks.size) ?: return@withContext null
        val hosts = variantLinks.mapNotNull { XrayConfigBuilder.endpointOf(it)?.first }
        val resolvedHosts = ResilientDns.resolveAll(context, hosts)

        val (config, ports) = try {
            XrayConfigBuilder.buildDelayProbeConfig(variantLinks, basePort, resolvedHosts)
        } catch (e: Exception) {
            Log.w(TAG, "delay config failed: ${e.message}")
            return@withContext null
        }

        val callback = object : CoreCallbackHandler {
            override fun startup(): Long = 0
            override fun shutdown(): Long = 0
            override fun onEmitStatus(code: Long, message: String?): Long = 0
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

            // صبر تا بالا آمدن SOCKS ports
            val usedPorts = ports.filterNotNull()
            var ready = false
            for (attempt in 0 until 40) {
                if (usedPorts.all { canConnect(it) }) { ready = true; break }
                delay(100)
            }
            if (!ready && usedPorts.none { canConnect(it) }) return@withContext null

            // تست موازی با Semaphore (حداکثر ۴ هم‌زمان)
            val gate = Semaphore(4)
            val results = coroutineScope {
                variantLinks.mapIndexed { idx, _ ->
                    async(Dispatchers.IO) {
                        val port = ports[idx] ?: return@async VariantResult(variants[idx], false, null)
                        gate.withPermit {
                            try {
                                val ms = TunnelProbe.probeWithLatency(port, timeoutMs = MAX_MS)
                                // timeout/null هرگز «موفقیت» حساب نمی‌شود؛ فقط RTT معتبر می‌برد.
                                val ok = ms != null && ms in 1L..MAX_MS.toLong()
                                VariantResult(variants[idx], ok, ms?.toInt())
                            } catch (e: Exception) {
                                VariantResult(variants[idx], false, null)
                            }
                        }
                    }
                }.awaitAll()
            }

            // امتیازدهی قطعی: ok اول، بعد ms کم، بعد index
            val indexed = results.mapIndexed { i, r -> i to r }
            val sorted = indexed.sortedWith(compareByDescending<Pair<Int, VariantResult>> { it.second.ok }
                .thenBy { it.second.ms ?: Int.MAX_VALUE }
                .thenBy { it.first })

            TuneResult(results, sorted.first().first)

        } catch (e: Exception) {
            Log.w(TAG, "Protocol tune failed: ${e.message}")
            null
        } finally {
            if (started) {
                try { controller.stopLoop() } catch (e: Exception) { Log.w(TAG, "stop temp core: ${e.message}") }
            }
        }
    }

    // ================================================================
    // Helpers
    // ================================================================

    private fun canConnect(port: Int): Boolean = try {
        Socket().use { it.connect(InetSocketAddress("127.0.0.1", port), 250) }
        true
    } catch (e: Exception) {
        false
    }

    private fun findFreeBasePort(count: Int): Int? {
        for (candidate in 0 until BASE_PORT_CANDIDATES) {
            val base = BASE_PORT_START + candidate * 1000
            if (base + count + 8 > 65535) break
            var ok = true
            for (p in base until base + count) {
                try { ServerSocket(p).use { } } catch (e: Exception) { ok = false; break }
            }
            if (ok) return base
        }
        return null
    }
}