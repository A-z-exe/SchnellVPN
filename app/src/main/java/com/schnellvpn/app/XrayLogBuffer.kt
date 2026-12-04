package com.schnellvpn.app

import java.util.concurrent.ConcurrentLinkedDeque

/**
 * Thread-safe ring buffer that captures Xray-core status messages.
 * Feeded by SchnellVpnService's CoreCallbackHandler callbacks.
 * DebugCollector reads this to build diagnostic reports.
 */
object XrayLogBuffer {

    private const val MAX_ENTRIES = 200
    private val entries = ConcurrentLinkedDeque<String>()

    fun record(tag: String, message: String) {
        val line = "[${System.currentTimeMillis()}] $tag: $message"
        entries.addLast(line)
        while (entries.size > MAX_ENTRIES) entries.pollFirst()
    }

    fun snapshot(): List<String> = entries.toList()

    fun clear() = entries.clear()

    /** Formats the buffer as a human-readable block for sharing. */
    fun toText(): String = if (entries.isEmpty()) "(no Xray events recorded)" else entries.joinToString("\n")
}
