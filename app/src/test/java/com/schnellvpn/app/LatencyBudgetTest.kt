package com.schnellvpn.app

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Regression guard for the 1.7.3-1.7.9 Android timeouts.
 *
 * Those releases cut every latency budget to ~1.2 s. A cold TLS handshake to a
 * European node over Iranian mobile data regularly needs 2-3 s, so healthy
 * configs were all shown as "Timeout". The budgets below are the 1.6.9 values
 * that worked; lowering them again would bring the regression back.
 */
class LatencyBudgetTest {

    @Test
    fun pingCeilingStaysAtThe169Value() {
        assertEquals(4000, PingTester.MAX_PING_MS)
    }

    @Test
    fun tunnelProbeDefaultStaysAtThe169Value() {
        assertEquals(3000, TunnelProbe.DEFAULT_PROBE_TIMEOUT_MS)
    }

    @Test
    fun realDelayBudgetStaysAtThe169Value() {
        assertEquals(4000, RealDelayTester.MAX_MS)
    }
}
