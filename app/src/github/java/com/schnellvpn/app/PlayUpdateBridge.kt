package com.schnellvpn.app

import android.app.Activity

/**
 * GitHub (direct APK) build: updates come from GitHub Releases, handled by
 * [UpdateManager]. This stub keeps the shared call sites compiling.
 */
object PlayUpdateBridge {
    fun isPlay(): Boolean = false

    fun checkAndStartUpdate(
        activity: Activity,
        onNoUpdate: () -> Unit,
        onFailed: (String) -> Unit
    ) {
        onNoUpdate()
    }
}
