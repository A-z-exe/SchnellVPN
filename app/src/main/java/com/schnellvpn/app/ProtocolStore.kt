package com.schnellvpn.app

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONObject
import java.security.MessageDigest

/**
 * ذخیره‌سازی ترکیب برنده پروتکل به ازای هر سرور (بر اساس hash لینک).
 * کلید: SHA-256 hex اولین ۳۲ کاراکتر لینک.
 * مقدار: JSON با فیلدهای {variantKey, variantName, outboundJson, ms, ts}
 */
object ProtocolStore {

    private const val PREFS_NAME = "schnellvpn_protocol_store"
    private const val KEY_VARIANTS = "best_variants_v1"

    private fun prefs(context: Context): SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    /** محاسبه کلید یکتا برای لینک (SHA-256 hex 32 chars). */
    private fun linkKey(link: String): String {
        return try {
            val digest = MessageDigest.getInstance("SHA-256").digest(link.toByteArray())
            digest.joinToString("") { "%02x".format(it) }.substring(0, 32)
        } catch (e: Exception) {
            link.hashCode().toString()
        }
    }

    /** ذخیره ترکیب برنده برای یک لینک. */
    fun saveBest(
        context: Context,
        link: String,
        variant: ProtocolTuner.Variant,
        outboundJson: String,
        ms: Int
    ) {
        val key = linkKey(link)
        val store = loadAll(context).toMutableMap()
        store[key] = JSONObject().apply {
            put("variantKey", variant.key)
            put("variantName", variant.name)
            put("outboundJson", outboundJson)
            put("ms", ms)
            put("ts", System.currentTimeMillis())
        }
        saveAll(context, store)
    }

    /** دریافت outbound JSON ترکیب برنده (اگر وجود داشته باشد). */
    fun bestOutbound(context: Context, link: String): String? {
        val key = linkKey(link)
        val store = loadAll(context)
        return store[key]?.optString("outboundJson")?.takeIf { it.isNotBlank() }
    }

    /** اطلاعات نمایشی ترکیب برنده (نام + ms). */
    fun bestInfo(context: Context, link: String): Pair<String, Int>? {
        val key = linkKey(link)
        val store = loadAll(context)
        val obj = store[key] ?: return null
        val name = obj.optString("variantName", "نامشخص")
        val ms = obj.optInt("ms", -1)
        return if (ms > 0) name to ms else null
    }

    /** آیا برای این لینک ترکیبی ذخیره شده است؟ */
    fun hasStored(context: Context, link: String): Boolean {
        return bestOutbound(context, link) != null
    }

    /** حذف ترکیب ذخیره‌شده برای یک لینک. */
    fun clearFor(context: Context, link: String) {
        val key = linkKey(link)
        val store = loadAll(context).toMutableMap()
        store.remove(key)
        saveAll(context, store)
    }

    /** حذف تمام ترکیبات ذخیره‌شده. */
    fun clearAll(context: Context) {
        prefs(context).edit().remove(KEY_VARIANTS).apply()
    }

    // ---- Internal JSON map helpers ----

    private fun loadAll(context: Context): Map<String, JSONObject> {
        val json = prefs(context).getString(KEY_VARIANTS, null) ?: return emptyMap()
        return try {
            val obj = JSONObject(json)
            val map = mutableMapOf<String, JSONObject>()
            val keys = obj.keys()
            while (keys.hasNext()) {
                val k = keys.next()
                val v = obj.optJSONObject(k)
                if (v != null) map[k] = v
            }
            map
        } catch (e: Exception) {
            emptyMap()
        }
    }

    private fun saveAll(context: Context, map: Map<String, JSONObject>) {
        val obj = JSONObject()
        map.forEach { (k, v) -> obj.put(k, v) }
        prefs(context).edit().putString(KEY_VARIANTS, obj.toString()).apply()
    }
}