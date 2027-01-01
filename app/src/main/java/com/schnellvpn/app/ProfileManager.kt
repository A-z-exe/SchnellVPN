package com.schnellvpn.app

import android.content.Context
import android.content.SharedPreferences
import org.json.JSONArray
import org.json.JSONObject

/**
 * مدیریت ذخیره و بازیابی سرورها و تنظیمات
 * از SharedPreferences برای ذخیره‌سازی دائمی استفاده می‌کند
 */
object ProfileManager {

    private const val PREFS_NAME = "schnellvpn_profiles"
    private const val KEY_SERVERS = "servers"
    private const val KEY_LAST_SERVER_ID = "last_server_id"
    private const val KEY_SUBSCRIPTION_URL = "subscription_url"
    private const val KEY_AUTO_CONNECT = "auto_connect"
    private const val KEY_SELECTED_SERVER_ID = "selected_server_id"
    private const val KEY_SUBSCRIPTION_URLS = "subscription_urls"
    private const val KEY_GLASS = "glass_theme"
    private const val KEY_DISCONNECT_ON_LOCK = "disconnect_on_lock"
    private const val KEY_HOTSPOT_SHARE = "hotspot_share"
    private const val KEY_EXCLUDED_APPS = "excluded_apps"
    private const val KEY_TRIGGER_APPS = "trigger_apps"
    private const val KEY_LANGUAGE = "language"
    private const val KEY_SMART_CONNECT = "smart_connect"
    private const val KEY_SMART_PROTOCOL = "smart_protocol"
    private const val KEY_SPEED_OPTIMIZE = "speed_optimize"
    private const val KEY_MR_NETWORK = "mr_network"
    private const val KEY_CLEAR_INTERNET = "clear_internet"
    private const val KEY_NATIONAL_NETWORK = "national_network"
    private const val KEY_NEW_YEAR_SEEN = "new_year_seen"

    private fun prefs(context: Context): SharedPreferences =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    // ========== سرورها ==========

    fun saveServers(context: Context, servers: List<VpnServer>) {
        val array = JSONArray()
        servers.forEach { server ->
            val obj = JSONObject().apply {
                put("id", server.id)
                put("flag", server.flag)
                put("name", server.name)
                put("protocolLabel", server.protocolLabel)
                put("link", server.link)
                put("pingMs", server.pingMs ?: -1)
                put("source", server.source)
            }
            array.put(obj)
        }
        val sealed = runCatching { SecretBox.encrypt(context, array.toString()) }.getOrNull() ?: return
        prefs(context).edit()
            .putString(KEY_SERVERS, sealed)
            .apply()
    }

    fun loadServers(context: Context): List<VpnServer> {
        val stored = prefs(context).getString(KEY_SERVERS, null) ?: return emptyList()
        val json = SecretBox.decrypt(context, stored) ?: return emptyList()
        return try {
            val array = JSONArray(json)
            val result = mutableListOf<VpnServer>()
            for (i in 0 until array.length()) {
                val obj = array.getJSONObject(i)
                result.add(
                    VpnServer(
                        id = obj.getInt("id"),
                        flag = obj.getString("flag"),
                        name = obj.getString("name"),
                        protocolLabel = obj.getString("protocolLabel"),
                        link = obj.getString("link"),
                        pingMs = obj.getInt("pingMs").takeIf { it >= 0 },
                        source = obj.optString("source", "")
                    )
                )
            }
            result
        } catch (e: Exception) {
            emptyList()
        }
    }

    fun clearServers(context: Context) {
        prefs(context).edit()
            .remove(KEY_SERVERS)
            .remove(KEY_SELECTED_SERVER_ID)
            .apply()
    }

    // ========== سرور انتخاب شده ==========

    fun saveSelectedServerId(context: Context, id: Int) {
        prefs(context).edit()
            .putInt(KEY_SELECTED_SERVER_ID, id)
            .apply()
    }

    fun loadSelectedServerId(context: Context): Int {
        return prefs(context).getInt(KEY_SELECTED_SERVER_ID, -1)
    }

    fun loadSelectedServer(context: Context): VpnServer? {
        val id = loadSelectedServerId(context)
        if (id == -1) return null
        return loadServers(context).find { it.id == id }
    }

    // ========== لینک Subscription ==========

    fun saveSubscriptionUrl(context: Context, url: String) {
        val sealed = runCatching { SecretBox.encrypt(context, url) }.getOrNull() ?: return
        prefs(context).edit()
            .putString(KEY_SUBSCRIPTION_URL, sealed)
            .apply()
    }

    fun loadSubscriptionUrl(context: Context): String {
        val stored = prefs(context).getString(KEY_SUBSCRIPTION_URL, "") ?: ""
        return SecretBox.decrypt(context, stored) ?: ""
    }

    /** همه‌ی لینک‌های اشتراکی ذخیره‌شده (برای دکمه‌ی بروزرسانی). */
    fun loadSubscriptionUrls(context: Context): List<String> {
        val stored = prefs(context).getString(KEY_SUBSCRIPTION_URLS, null)
        val raw = SecretBox.decrypt(context, stored)
        if (raw != null) {
            try {
                val arr = JSONArray(raw)
                val list = (0 until arr.length()).map { arr.getString(it) }.filter { it.isNotBlank() }
                if (list.isNotEmpty()) return list
            } catch (e: Exception) {
                // خراب بود → می‌افتیم روی لینک تکی قدیمی
            }
        }
        val legacy = loadSubscriptionUrl(context)
        return if (legacy.isNotBlank()) listOf(legacy) else emptyList()
    }

    fun addSubscriptionUrl(context: Context, url: String) {
        val current = loadSubscriptionUrls(context)
        if (url in current) return
        val arr = JSONArray()
        (current + url).forEach { arr.put(it) }
        val sealed = runCatching { SecretBox.encrypt(context, arr.toString()) }.getOrNull() ?: return
        prefs(context).edit().putString(KEY_SUBSCRIPTION_URLS, sealed).apply()
    }

    fun clearSubscriptionUrls(context: Context) {
        prefs(context).edit()
            .remove(KEY_SUBSCRIPTION_URLS)
            .remove(KEY_SUBSCRIPTION_URL)
            .apply()
    }

    // ========== تنظیمات ==========

    fun saveGlass(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_GLASS, enabled).apply()
    }

    fun loadGlass(context: Context): Boolean = prefs(context).getBoolean(KEY_GLASS, true)

    fun saveLanguage(context: Context, code: String) {
        prefs(context).edit().putString(KEY_LANGUAGE, code).apply()
    }

    fun loadLanguage(context: Context): String =
        prefs(context).getString(KEY_LANGUAGE, "fa") ?: "fa"

    /** انتخاب هوشمند پروتکل: تست ترکیب‌های پروتکل و اعمال بهترین روی اتصال. */
    fun saveSmartProtocol(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_SMART_PROTOCOL, enabled).apply()
    }

    fun loadSmartProtocol(context: Context): Boolean =
        prefs(context).getBoolean(KEY_SMART_PROTOCOL, false)

    /** بهینه‌سازی سرعت: سایت‌های ایرانی مستقیم و بدون دور زدن VPN باز شوند. پیش‌فرض روشن. */
    fun saveSpeedOptimize(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_SPEED_OPTIMIZE, enabled).apply()
    }

    fun loadSpeedOptimize(context: Context): Boolean =
        prefs(context).getBoolean(KEY_SPEED_OPTIMIZE, true)

    /** آقای شبکه: دستیار هوشمند اتوماتیک — انتخاب بهترین سرور، سوئیچ خودکار در قطعی و تست سرعت. پیش‌فرض روشن. */
    fun saveMrNetwork(context: Context, enabled: Boolean) {
        // «اتصال هوشمند» تکی حذف شده و به آقای شبکه ادغام شد؛ کلید قدیمی هم همگام می‌شود.
        prefs(context).edit()
            .putBoolean(KEY_MR_NETWORK, enabled)
            .putBoolean(KEY_SMART_CONNECT, enabled)
            .apply()
    }

    /** اگر کاربر قدیمی «اتصال هوشمند» را روشن داشته باشد، آقای شبکه هم فعال حساب می‌شود. */
    fun loadMrNetwork(context: Context): Boolean =
        prefs(context).getBoolean(KEY_MR_NETWORK, true) ||
            prefs(context).getBoolean(KEY_SMART_CONNECT, false)

    /**
     * «کلیر اینترنت»: فقط سرور دستیِ انتخاب‌شده، بدون سوئیچ خودکار.
     * بعد از قطعی اینترنت دوباره فقط به همان سرور وصل می‌شود (مناسب ترید).
     */
    fun saveClearInternet(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_CLEAR_INTERNET, enabled).apply()
    }

    fun loadClearInternet(context: Context): Boolean =
        prefs(context).getBoolean(KEY_CLEAR_INTERNET, false)

    /**
     * «نت ملی» دستی: کاربر می‌داند روی شبکهٔ ملی/فیلترشده است و می‌خواهد
     * «آقای شبکه» با آزمایش واقعی عبور ترافیک سنگین مسیر سالم را پیدا کند.
     */
    fun saveNationalNetwork(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_NATIONAL_NETWORK, enabled).apply()
    }

    fun loadNationalNetwork(context: Context): Boolean =
        prefs(context).getBoolean(KEY_NATIONAL_NETWORK, false)

    /** فصلِ آخرین تبریک سال نو که نمایش داده شده (مثلاً ny-2026) تا فقط یک‌بار در هر فصل بیاید. */
    fun saveNewYearSeen(context: Context, seasonKey: String) {
        prefs(context).edit().putString(KEY_NEW_YEAR_SEEN, seasonKey).apply()
    }

    fun loadNewYearSeen(context: Context): String? =
        prefs(context).getString(KEY_NEW_YEAR_SEEN, null)

    fun saveAutoConnect(context: Context, enabled: Boolean) {
        prefs(context).edit()
            .putBoolean(KEY_AUTO_CONNECT, enabled)
            .apply()
    }

    fun loadAutoConnect(context: Context): Boolean {
        return prefs(context).getBoolean(KEY_AUTO_CONNECT, false)
    }

    fun saveDisconnectOnLock(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_DISCONNECT_ON_LOCK, enabled).apply()
    }

    fun loadDisconnectOnLock(context: Context): Boolean =
        prefs(context).getBoolean(KEY_DISCONNECT_ON_LOCK, false)

    fun saveHotspotShare(context: Context, enabled: Boolean) {
        prefs(context).edit().putBoolean(KEY_HOTSPOT_SHARE, enabled).apply()
    }

    fun loadHotspotShare(context: Context): Boolean =
        prefs(context).getBoolean(KEY_HOTSPOT_SHARE, false)

    /** پکیج‌هایی که نباید از VPN استفاده کنند (split tunneling). */
    fun saveExcludedPackages(context: Context, packages: Set<String>) {
        val arr = JSONArray()
        packages.forEach { arr.put(it) }
        prefs(context).edit().putString(KEY_EXCLUDED_APPS, arr.toString()).apply()
    }

    fun loadExcludedPackages(context: Context): Set<String> {
        val raw = prefs(context).getString(KEY_EXCLUDED_APPS, null) ?: return emptySet()
        return try {
            val arr = JSONArray(raw)
            (0 until arr.length())
                .mapNotNull { arr.optString(it, "").takeIf { s -> s.isNotBlank() } }
                .toSet()
        } catch (e: Exception) {
            emptySet()
        }
    }

    /** اپ‌هایی که با باز شدنشان، اگر VPN خاموش باشد خودکار روشن می‌شود. */
    fun saveTriggerApps(context: Context, packages: Set<String>) {
        val arr = JSONArray()
        packages.forEach { arr.put(it) }
        prefs(context).edit().putString(KEY_TRIGGER_APPS, arr.toString()).apply()
    }

    fun loadTriggerApps(context: Context): Set<String> {
        val raw = prefs(context).getString(KEY_TRIGGER_APPS, null) ?: return emptySet()
        return try {
            val arr = JSONArray(raw)
            (0 until arr.length())
                .mapNotNull { arr.optString(it, "").takeIf { s -> s.isNotBlank() } }
                .toSet()
        } catch (e: Exception) {
            emptySet()
        }
    }

    // ========== آمار ==========

    fun hasServers(context: Context): Boolean {
        return loadServers(context).isNotEmpty()
    }

    fun serverCount(context: Context): Int {
        return loadServers(context).size
    }
}
