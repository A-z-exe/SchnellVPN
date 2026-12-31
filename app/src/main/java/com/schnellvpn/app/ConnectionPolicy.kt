package com.schnellvpn.app

/**
 * Pure decision table for connection recovery (JVM-testable).
 *
 * - «تریدر»: never switch servers. Reconnect only the manually chosen
 *   link; while the phone has no internet, wait for it to come back.
 *   The TUN stays open as a black hole so the real IP never leaks meanwhile.
 * - «آقای شبکه»: try the next candidate server (failover).
 * - Both off: stop and report the error.
 */
enum class RecoveryAction {
    FAILOVER,
    RECONNECT_SAME,
    WAIT_FOR_NETWORK,
    STOP
}

object ConnectionPolicy {

    /** Tunnel is up but health checks failed (or hev/TUN died). */
    fun onHealthFailure(mrNetwork: Boolean, clearInternet: Boolean, hasInternet: Boolean): RecoveryAction =
        when {
            clearInternet && !hasInternet -> RecoveryAction.WAIT_FOR_NETWORK
            clearInternet -> RecoveryAction.RECONNECT_SAME
            mrNetwork -> RecoveryAction.FAILOVER
            else -> RecoveryAction.STOP
        }

    /** Initial connect (or a reconnect attempt) failed. */
    fun onConnectFailure(mrNetwork: Boolean, clearInternet: Boolean): RecoveryAction =
        when {
            clearInternet -> RecoveryAction.WAIT_FOR_NETWORK
            mrNetwork -> RecoveryAction.FAILOVER
            else -> RecoveryAction.STOP
        }
}
