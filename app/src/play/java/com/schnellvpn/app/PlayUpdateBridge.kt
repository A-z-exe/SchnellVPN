package com.schnellvpn.app

import android.app.Activity
import com.google.android.play.core.appupdate.AppUpdateManagerFactory
import com.google.android.play.core.install.model.AppUpdateType
import com.google.android.play.core.install.model.UpdateAvailability

/**
 * Google Play build: updates are delivered by Play itself through the
 * Play In-App Updates API (immediate flow). No APK is downloaded or
 * installed by the app, which is what Play policy requires.
 */
object PlayUpdateBridge {
    private const val PLAY_UPDATE_REQUEST_CODE = 71021

    fun isPlay(): Boolean = true

    fun checkAndStartUpdate(
        activity: Activity,
        onNoUpdate: () -> Unit,
        onFailed: (String) -> Unit
    ) {
        val manager = AppUpdateManagerFactory.create(activity)
        manager.appUpdateInfo.addOnSuccessListener { info ->
            val available =
                info.updateAvailability() == UpdateAvailability.UPDATE_AVAILABLE ||
                    info.updateAvailability() == UpdateAvailability.DEVELOPER_TRIGGERED_UPDATE_IN_PROGRESS
            if (!available || !info.isUpdateTypeAllowed(AppUpdateType.IMMEDIATE)) {
                onNoUpdate()
                return@addOnSuccessListener
            }
            try {
                manager.startUpdateFlowForResult(
                    info,
                    AppUpdateType.IMMEDIATE,
                    activity,
                    PLAY_UPDATE_REQUEST_CODE
                )
            } catch (e: Exception) {
                onFailed(e.message ?: "update failed")
            }
        }.addOnFailureListener { e ->
            onFailed(e.message ?: "update check failed")
        }
    }
}
