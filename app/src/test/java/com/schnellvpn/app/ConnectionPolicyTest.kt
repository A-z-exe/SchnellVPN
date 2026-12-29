package com.schnellvpn.app

import org.junit.Assert.assertEquals
import org.junit.Test

class ConnectionPolicyTest {

    @Test
    fun clearInternetNeverFailsOver() {
        assertEquals(
            RecoveryAction.RECONNECT_SAME,
            ConnectionPolicy.onHealthFailure(mrNetwork = false, clearInternet = true, hasInternet = true)
        )
        // Even if the flag combo is somehow inconsistent, clear-internet wins.
        assertEquals(
            RecoveryAction.RECONNECT_SAME,
            ConnectionPolicy.onHealthFailure(mrNetwork = true, clearInternet = true, hasInternet = true)
        )
        assertEquals(
            RecoveryAction.WAIT_FOR_NETWORK,
            ConnectionPolicy.onConnectFailure(mrNetwork = false, clearInternet = true)
        )
        assertEquals(
            RecoveryAction.WAIT_FOR_NETWORK,
            ConnectionPolicy.onConnectFailure(mrNetwork = true, clearInternet = true)
        )
    }

    @Test
    fun clearInternetWaitsWhenPhoneHasNoInternet() {
        assertEquals(
            RecoveryAction.WAIT_FOR_NETWORK,
            ConnectionPolicy.onHealthFailure(mrNetwork = false, clearInternet = true, hasInternet = false)
        )
    }

    @Test
    fun mrNetworkFailsOverOnHealthAndConnectFailure() {
        assertEquals(
            RecoveryAction.FAILOVER,
            ConnectionPolicy.onHealthFailure(mrNetwork = true, clearInternet = false, hasInternet = true)
        )
        assertEquals(
            RecoveryAction.FAILOVER,
            ConnectionPolicy.onConnectFailure(mrNetwork = true, clearInternet = false)
        )
    }

    @Test
    fun manualModeStopsOnFailure() {
        assertEquals(
            RecoveryAction.STOP,
            ConnectionPolicy.onHealthFailure(mrNetwork = false, clearInternet = false, hasInternet = true)
        )
        assertEquals(
            RecoveryAction.STOP,
            ConnectionPolicy.onConnectFailure(mrNetwork = false, clearInternet = false)
        )
    }
}
