package com.schnellvpn.app

import org.json.JSONArray
import org.json.JSONObject

/**
 * Pure list logic (no Android classes) so it can be unit-tested on a plain JVM.
 */
object ServerListOps {

    /** `source` value for servers added from a QR code / single link. */
    const val MANUAL = "manual"

    /** Appends servers whose link isn't in [existing] yet; new ids continue after the current max. */
    fun addUnique(existing: List<VpnServer>, incoming: List<VpnServer>, source: String): List<VpnServer> {
        val seen = existing.map { linkKey(it) }.toHashSet()
        var nextId = (existing.maxOfOrNull { it.id } ?: 0) + 1
        val out = ArrayList<VpnServer>(existing)
        for (s in incoming) {
            if (!seen.add(linkKey(s))) continue
            out.add(s.copy(id = nextId++, source = source))
        }
        return out
    }

    /**
     * Result of re-downloading the saved subscriptions.
     * [fetched]: subscription URL -> its fresh servers, or null if that download failed.
     *
     *  - freshly downloaded servers replace the old servers of the same subscription
     *  - a failed subscription keeps its old servers (a network hiccup never wipes the list)
     *  - manually added servers (QR / single link) are always kept
     *  - servers saved by older versions (source == "") are kept too: their origin is
     *    unknown, so dropping them could delete servers the user added by hand
     *  - duplicates (same link) are removed, fresh entries win
     */
    fun mergeRefresh(existing: List<VpnServer>, fetched: Map<String, List<VpnServer>?>): List<VpnServer> {
        val kept = existing.filter { s ->
            when {
                s.source == MANUAL -> true
                s.source.isEmpty() -> true
                fetched.containsKey(s.source) -> fetched[s.source] == null
                else -> true // belongs to a subscription that is no longer saved
            }
        }

        val seen = HashSet<String>()
        val out = ArrayList<VpnServer>()
        for (list in fetched.values) {
            if (list == null) continue
            for (s in list) if (seen.add(dupKey(s))) out.add(s)
        }
        for (s in kept) if (seen.add(dupKey(s))) out.add(s)
        return out
    }

    /**
     * کلید حذف تکراری: کانفیگ‌های لوکال و ورودی‌های اطلاعاتی با نام متفاوت
     * باید جدا بمانند (مثلاً دو ورودی info با لینک یکسان که یکی نام فروشگاه
     * و دیگری حجم/روز باقی‌مانده را نشان می‌دهد).
     */
    fun linkKey(server: VpnServer): String =
        if (isLocalLink(server.link) || isInfoLink(server.link)) server.link + "|" + server.name
        else server.link

    private fun dupKey(s: VpnServer): String = linkKey(s)

    /** آیا این کانفیگ به آدرس لوکال اشاره می‌کند؟ (همیشه بالای لیست و بدون پینگ) */
    fun isLocalLink(link: String): Boolean = try {
        val h = XrayConfigBuilder.endpointOf(link)?.first
        h == "127.0.0.1" || h.equals("localhost", ignoreCase = true) || h == "::1" || h == "0.0.0.0"
    } catch (e: Exception) {
        false
    }

    /**
     * سرورهایی که در لینکشان `info.` دارند (دامنه، SNI یا رمارک) همیشه بالای
     * لیست می‌مانند — همان رفتار دسکتاپ.
     */
    fun isInfoPinned(link: String): Boolean = link.lowercase().contains("info.")

    /**
     * آیا میزبان این آدرس یک دامنه‌ی اطلاعاتی است (`info.*` یا `*.info`)؟
     * این‌ها فقط اطلاعات حساب کاربر را نشان می‌دهند و هرگز نباید پینگ یا برای
     * انتقال دیتا به آن‌ها وصل شد.
     */
    fun isInfoHost(host: String): Boolean {
        var h = host.trim().trimEnd('.').lowercase()
        if (h.startsWith("[") && h.contains("]")) {
            h = h.substring(1, h.indexOf("]"))
        } else if (h.count { it == ':' } == 1) {
            h = h.substringBefore(':')
        }
        return h.isNotEmpty() && h.split('.').any { it == "info" }
    }

    private fun infoHostValue(value: Any?): Boolean {
        val text = value?.toString() ?: return false
        // Header-style values may be comma separated ("Host": "a.com, b.com").
        return text.split(',').any { isInfoHost(it.trim()) }
    }

    private fun collectHosts(value: Any?, out: MutableList<String>) {
        when (value) {
            is JSONArray -> for (i in 0 until value.length()) collectHosts(value.opt(i), out)
            is String -> out.add(value)
        }
    }

    /** True when the outbound's endpoint or any stream host/SNI points at `.info`. */
    fun isInfoOutbound(outbound: JSONObject): Boolean {
        val hosts = ArrayList<String>()
        val settings = outbound.optJSONObject("settings")
        for (key in listOf("vnext", "servers")) {
            val arr = settings?.optJSONArray(key) ?: continue
            for (i in 0 until arr.length()) {
                arr.optJSONObject(i)?.optString("address")?.let { hosts.add(it) }
            }
        }
        val ss = outbound.optJSONObject("streamSettings")
        if (ss != null) {
            for (key in listOf("tlsSettings", "realitySettings")) {
                ss.optJSONObject(key)?.optString("serverName")?.let { hosts.add(it) }
            }
            val ws = ss.optJSONObject("wsSettings")
            if (ws != null) {
                ws.optJSONObject("headers")?.opt("Host")?.let { collectHosts(it, hosts) }
                ws.opt("host")?.let { collectHosts(it, hosts) }
            }
            for (key in listOf("httpupgradeSettings", "xhttpSettings")) {
                ss.optJSONObject(key)?.opt("host")?.let { collectHosts(it, hosts) }
            }
            ss.optJSONObject("httpSettings")?.opt("host")?.let { collectHosts(it, hosts) }
            ss.optJSONObject("grpcSettings")?.optString("authority")?.let { hosts.add(it) }
            val tcpRequest = ss.optJSONObject("tcpSettings")
                ?.optJSONObject("header")?.optJSONObject("request")
            tcpRequest?.optJSONObject("headers")?.opt("Host")?.let { collectHosts(it, hosts) }
        }
        return hosts.any { infoHostValue(it) }
    }

    fun isInfoLink(link: String): Boolean {
        return try {
            isInfoOutbound(XrayConfigBuilder.parseOutbound(link))
        } catch (e: Exception) {
            false
        }
    }

    /**
     * `info.` ها اول، بعد لوکال (127.0.0.1)، بعد کمترین پینگ، و بدون پاسخ (null) آخر.
     * پینگ‌های برابر ترتیب قبلی را نگه می‌دارند.
     */
    fun sortByPing(list: List<VpnServer>): List<VpnServer> {
        val pinned = list.map { isInfoPinned(it.link) }
        val localFlags = list.map { isLocalLink(it.link) }
        return list.indices
            .sortedWith(
                compareBy<Int> { !pinned[it] }
                    .thenBy { !localFlags[it] && list[it].pingMs == null }
                    .thenBy { if (localFlags[it]) 0 else list[it].pingMs ?: Int.MAX_VALUE }
            )
            .map { list[it] }
    }

    /** Re-assigns ids 1..n in list order. Returns the list and the new id of [selectedLink] (or the first server). */
    fun renumber(list: List<VpnServer>, selectedLink: String?): Pair<List<VpnServer>, Int> {
        val numbered = list.mapIndexed { i, s -> s.copy(id = i + 1) }
        // ورودی‌های اطلاعاتی (info.* / *.info) قابل انتخاب برای اتصال نیستند.
        val selected = numbered.firstOrNull { it.link == selectedLink && !isInfoLink(it.link) }?.id
            ?: numbered.firstOrNull { !isInfoLink(it.link) }?.id
            ?: -1
        return numbered to selected
    }

    /** Writes ping results (keyed by the ids in [numbered]), sorts by ping and renumbers. */
    fun applyPings(
        numbered: List<VpnServer>,
        pings: Map<Int, Int?>,
        selectedLink: String?
    ): Pair<List<VpnServer>, Int> {
        val withPing = numbered.map { it.copy(pingMs = pings[it.id]) }
        return renumber(sortByPing(withPing), selectedLink)
    }

    /**
     * «آقای شبکه» — failover: candidate servers are non-blank links different from [currentLink],
     * not yet in [tried], and not local/info links; among them the lowest ping wins
     * (unreachable last). No candidate → null (nothing else to try).
     */
    fun nextFailover(
        servers: List<VpnServer>,
        currentLink: String,
        tried: Set<String>,
        preferCompatible: Boolean = false
    ): VpnServer? {
        val candidates = servers
            .filter {
                it.link.isNotBlank() &&
                    it.link != currentLink &&
                    it.link !in tried &&
                    !isLocalLink(it.link) &&
                    !isInfoLink(it.link)
            }
            .sortedBy { it.pingMs ?: Int.MAX_VALUE }
        return if (preferCompatible) preferCompatible(candidates).firstOrNull() else candidates.firstOrNull()
    }

    /**
     * Whether an exit is a good fit on the national whitelist network:
     * XHTTP, or a WebSocket/HTTPUpgrade/gRPC/TLS link fronted through a CDN or
     * a different SNI/Host. These are the exits most likely to pass.
     */
    fun isNationalCompatible(link: String): Boolean = try {
        if (isHysteriaLink(link)) {
            false
        } else {
            val outbound = XrayConfigBuilder.parseOutbound(link)
            val ss = outbound.optJSONObject("streamSettings")
            if (ss == null) {
                false
            } else {
                val network = ss.optString("network", "tcp").lowercase()
                val endpoint = XrayConfigBuilder.endpointOf(link)?.first.orEmpty()
                val hosts = ArrayList<String>()
                for (key in listOf("tlsSettings", "realitySettings")) {
                    ss.optJSONObject(key)?.optString("serverName")
                        ?.takeIf { it.isNotBlank() }?.let { hosts.add(it) }
                }
                val ws = ss.optJSONObject("wsSettings")
                if (ws != null) {
                    ws.optJSONObject("headers")?.opt("Host")?.let { collectHosts(it, hosts) }
                    ws.opt("host")?.let { collectHosts(it, hosts) }
                }
                for (key in listOf("httpupgradeSettings", "xhttpSettings")) {
                    ss.optJSONObject(key)?.opt("host")?.let { collectHosts(it, hosts) }
                }
                ss.optJSONObject("httpSettings")?.opt("host")?.let { collectHosts(it, hosts) }
                ss.optJSONObject("grpcSettings")?.optString("authority")
                    ?.takeIf { it.isNotBlank() }?.let { hosts.add(it) }
                val ep = endpoint.trim().trimEnd('.').lowercase()
                val fronted = hosts.any { h ->
                    h.split(',').any { part ->
                        val v = part.trim().trimEnd('.').lowercase()
                        v.isNotEmpty() && v != ep
                    }
                }
                network == "xhttp" || fronted
            }
        }
    } catch (e: Exception) {
        false
    }

    fun isHysteriaLink(link: String): Boolean {
        val l = link.trim().lowercase()
        return l.startsWith("hysteria2://") || l.startsWith("hy2://") ||
            l.startsWith("hysteria://") || l.startsWith("tuic://") ||
            l.startsWith("wireguard://") || l.startsWith("wg://")
    }

    /** Stable reorder: national-compatible exits first, preserving order inside each group. */
    fun preferCompatible(servers: List<VpnServer>): List<VpnServer> {
        val compatible = ArrayList<VpnServer>(servers.size)
        val rest = ArrayList<VpnServer>(servers.size)
        for (server in servers) {
            if (isNationalCompatible(server.link)) compatible.add(server) else rest.add(server)
        }
        compatible.addAll(rest)
        return compatible
    }
}
