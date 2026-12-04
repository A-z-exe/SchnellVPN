package com.schnellvpn.app

import android.content.Context
import android.os.Build
import android.content.pm.PackageManager

/**
 * Collects diagnostic information for support.
 * Generates a structured report that can be shared via Intent
 * (Telegram, email, etc.) or saved to a file.
 */
object DebugCollector {

    data class Report(
        val appVersion: String,
        val androidVersion: String,
        val deviceModel: String,
        val lastError: String?,
        val connected: Boolean,
        val dataFlowing: Boolean,
        val tunnelLatencyMs: Int,
        val currentServerLink: String?,
        val txBytes: Long,
        val rxBytes: Long,
        val xrayConfig: String?,
        val xrayLogs: String,
        val hevStats: String?,
        val timestamp: Long
    )

    /**
     * Builds a diagnostic report from the current VpnStatus + Xray log buffer.
     * [xrayConfig] is the last generated Xray config JSON (nullable if no connection attempted).
     */
    fun buildReport(context: Context, xrayConfig: String? = null): Report {
        val pm = context.packageManager
        val versionName = try {
            pm.getPackageInfo(context.packageName, 0).versionName ?: "unknown"
        } catch (e: Exception) { "unknown" }

        return Report(
            appVersion = versionName,
            androidVersion = "${Build.VERSION.RELEASE} (SDK ${Build.VERSION.SDK_INT})",
            deviceModel = "${Build.MANUFACTURER} ${Build.MODEL}",
            lastError = VpnStatus.lastError.value,
            connected = VpnStatus.isConnected.value,
            dataFlowing = VpnStatus.dataFlowing.value,
            tunnelLatencyMs = VpnStatus.tunnelLatencyMs.value,
            currentServerLink = VpnStatus.currentServerLink.value,
            txBytes = VpnStatus.txBytes.value,
            rxBytes = VpnStatus.rxBytes.value,
            xrayConfig = xrayConfig,
            xrayLogs = XrayLogBuffer.toText(),
            hevStats = HevBridge.getStats()?.let {
                "txPackets=${it[0]}, txBytes=${it[1]}, rxPackets=${it[2]}, rxBytes=${it[3]}"
            },
            timestamp = System.currentTimeMillis()
        )
    }

    /**
     * Formats the report as plain text for sharing.
     * Links are masked to protect user credentials.
     */
    fun formatForSharing(report: Report): String {
        val sb = StringBuilder()
        sb.appendLine("=== SchnellVPN Diagnostic Report ===")
        sb.appendLine("Time: ${report.timestamp}")
        sb.appendLine()
        sb.appendLine("App: v${report.appVersion}")
        sb.appendLine("Device: ${report.deviceModel} — Android ${report.androidVersion}")
        sb.appendLine()
        sb.appendLine("Status: connected=${report.connected}, dataFlowing=${report.dataFlowing}")
        sb.appendLine("Tunnel latency: ${report.tunnelLatencyMs}ms")
        sb.appendLine("Traffic: tx=${report.txBytes}B, rx=${report.rxBytes}B")
        sb.appendLine("HevBridge: ${report.hevStats ?: "not running"}")
        if (report.lastError != null) {
            sb.appendLine()
            sb.appendLine("Last error: ${report.lastError}")
        }
        if (report.currentServerLink != null) {
            sb.appendLine("Server: ${maskLink(report.currentServerLink)}")
        }
        sb.appendLine()
        sb.appendLine("=== Xray Config ===")
        sb.appendLine(report.xrayConfig ?: "(none)")
        sb.appendLine()
        sb.appendLine("=== Xray Event Log ===")
        sb.appendLine(report.xrayLogs)
        return sb.toString()
    }

    /**
     * Hides credentials (UUID, password, key) from a link while keeping
     * protocol + host visible so support can diagnose.
     */
    fun formatForSharingLink(link: String): String = maskLink(link)

    private fun maskLink(link: String): String {
        return try {
            when {
                link.startsWith("vless://") -> {
                    val rest = link.substringAfter("@", "")
                    "vless://[masked]$rest"
                }
                link.startsWith("trojan://") -> {
                    val rest = link.substringAfter("@", link)
                    "trojan://[masked]$rest"
                }
                link.startsWith("vmess://") -> {
                    // base64 blob — mask the whole thing
                    "vmess://[masked-b64]${link.takeLast(8)}"
                }
                link.startsWith("ss://") -> {
                    "ss://[masked]${link.substringAfterLast('@', "")}"
                }
                link.startsWith("socks://") -> {
                    val rest = link.substringAfter("@", link)
                    "socks://[masked]$rest"
                }
                else -> link.take(30) + "…"
            }
        } catch (e: Exception) {
            "[unmaskable]"
        }
    }
}
