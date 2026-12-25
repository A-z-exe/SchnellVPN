package com.schnellvpn.app

/**
 * Parser for libv2ray's `CoreController.queryAllOutboundTrafficStats()`.
 *
 * libv2ray resets Xray's outbound counters on every call and returns one line:
 *   `tag,direction,value;tag,direction,value;`
 * where direction is `uplink` (client → server) or `downlink` (server → client).
 * Keep an [Accumulator] per connection to turn those per-poll deltas into
 * session totals.
 */
object XrayOutboundStats {

    data class Delta(val tx: Long, val rx: Long)

    /** Sums all outbound counters in one delta string; malformed entries are ignored. */
    fun parseDelta(text: String?): Delta {
        if (text.isNullOrBlank()) return Delta(0L, 0L)
        var tx = 0L
        var rx = 0L
        for (entry in text.split(';')) {
            val parts = entry.split(',')
            if (parts.size != 3) continue
            val value = parts[2].trim().toLongOrNull() ?: continue
            if (value <= 0L) continue
            when (parts[1].trim().lowercase()) {
                "uplink" -> tx += value
                "downlink" -> rx += value
            }
        }
        return Delta(tx, rx)
    }

    class Accumulator {
        var tx: Long = 0L
            private set
        var rx: Long = 0L
            private set

        fun add(delta: Delta) {
            if (delta.tx > 0L) tx += delta.tx
            if (delta.rx > 0L) rx += delta.rx
        }

        /** Adds a raw libv2ray delta string and returns the new cumulative totals. */
        fun addAndGet(text: String?): Delta {
            add(parseDelta(text))
            return Delta(tx, rx)
        }
    }
}
