package com.schnellvpn.app

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.net.VpnService
import android.os.Build
import android.os.ParcelFileDescriptor
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.*
import libv2ray.CoreCallbackHandler
import libv2ray.CoreController
import libv2ray.Libv2ray
import java.util.concurrent.atomic.AtomicBoolean

class SchnellVpnService : VpnService(), CoreCallbackHandler {

    companion object {
        const val ACTION_CONNECT = "com.schnellvpn.app.CONNECT"
        const val ACTION_DISCONNECT = "com.schnellvpn.app.DISCONNECT"
        /** «تریدر»: هسته را می‌خواباند ولی TUN را باز نگه می‌دارد تا اینترنت مسدود بماند. */
        const val ACTION_TRADER_BLOCK = "com.schnellvpn.app.TRADER_BLOCK"
        /** «تریدر»: جابه‌جایی دستی سرور بدون بستن TUN (بدون پنجره‌ی نشت IP). */
        const val ACTION_SWITCH = "com.schnellvpn.app.SWITCH"
        /** Tap on notification «قطع»: opens the app so «تریدر» can ask before releasing internet. */
        const val ACTION_NOTIFICATION_DISCONNECT = "com.schnellvpn.app.NOTIFICATION_DISCONNECT"
        const val EXTRA_LINK = "extra_link"

        private const val TAG = "SchnellVPN"
        private const val CHANNEL_ID = "schnellvpn_service"
        private const val NOTIF_ID = 1
        /** کانال جدا برای اعلان‌های شخصیتی «آقای شبکه» تا اعلانِ پیش‌زمینه‌ی VPN را پاک نکند. */
        private const val MR_CHANNEL_ID = "schnellvpn_mr_network"
        private const val MR_NOTIF_ID = 2
        const val SOCKS_PORT = 10808
        private const val TUN_IPV4 = "10.0.0.2"
        private const val TUN_MTU = 1500
        private const val STATS_INTERVAL_MS = 2_000L
        /** Screen off: nobody reads the speed chart, so poll rarely to spare the radio. */
        private const val STATS_INTERVAL_SCREEN_OFF_MS = 15_000L
        /** Probe often enough to drop a dead tunnel in ~16s instead of ~2 minutes. */
        private const val HEALTH_INTERVAL_MS = 8_000L
        private const val HEALTH_INTERVAL_SCREEN_OFF_MS = 20_000L
        /** Consecutive failed probes before recovery starts (connect was already verified). */
        private const val HEALTH_FAILURE_THRESHOLD = 2
        private const val CLEAR_RETRY_DELAY_MS = 3_000L
        private const val NOTIF_REFRESH_MIN_MS = 5_000L
        private const val HOTSPOT_HTTP_PORT = 10809
        /** Debug-only: simulate a dead tunnel via adb broadcast (never registered in release). */
        private const val DEBUG_TUNNEL_ACTION = "com.schnellvpn.app.DEBUG_TUNNEL"
    }

    private var tunPfd: ParcelFileDescriptor? = null
    @Volatile
    private var coreController: CoreController? = null
    private var statsJob: Job? = null
    private var healthJob: Job? = null
    private var connectJob: Job? = null
    /** «کلیر اینترنت»: waits for internet to return, then reconnects the exact same server. */
    private var clearWaitJob: Job? = null
    /** «کلیر اینترنت»: retries a failed connect to the exact same server. */
    private var clearRetryJob: Job? = null
    private var currentLink: String? = null
    /** سرورهایی که در همین جلسه امتحان شده‌اند تا سوئیچ خودکار بین دو سرور مرده بک‌اند‌فورث نشود. */
    private val failoverTried: MutableSet<String> = java.util.concurrent.ConcurrentHashMap.newKeySet()
    /** نام سروری که «آقای شبکه» پس از قطعی به آن سوئیچ کرد؛ برای اعلانِ «اتصال برقرار شد». */
    private var lastFailoverServer: String? = null

    private val isConnected = AtomicBoolean(false)
    private val isConnecting = AtomicBoolean(false)
    private val disconnectRequested = AtomicBoolean(false)
    private val isCleaning = AtomicBoolean(false)
    /** «تریدر»: کاربر خواسته اینترنت موقتاً مسدود بماند (TUN باز، هسته خاموش). */
    @Volatile
    private var traderBlockRequested = false

    private val serviceScope = CoroutineScope(Dispatchers.IO + SupervisorJob())

    /** آیکن رنگی اپ برای اعلان بازشده (آیکن نوار وضعیت از drawable تک‌رنگ می‌آید). */
    private val largeIcon: Bitmap? by lazy {
        try { BitmapFactory.decodeResource(resources, R.mipmap.ic_launcher) } catch (e: Exception) { null }
    }

    /** وقتی صفحه قفل می‌شود و گزینه‌اش فعال باشد، اتصال قطع می‌شود. */
    private val screenOffReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == Intent.ACTION_SCREEN_OFF &&
                isConnected.get() &&
                ProfileManager.loadDisconnectOnLock(this@SchnellVpnService)
            ) {
                Log.d(TAG, "Screen off → disconnect")
                if (ProfileManager.loadClearInternet(this@SchnellVpnService)) {
                    // «تریدر»: با خاموش شدن صفحه اینترنت آزاد نشود؛ TUN به‌صورت سیاه‌چاله می‌ماند
                    // تا کاربر خودش دوباره وصل کند.
                    blockTrader("🔒 تریدر: با خاموش شدن صفحه اینترنت موقتاً مسدود شد")
                } else {
                    stopVpn()
                }
            }
        }
    }

    /** Debug-only: simulate a dead tunnel/SOCKS path. Never registered in release. */
    private val debugTunnelReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (!BuildConfig.DEBUG) return
            when (intent?.getStringExtra("op")) {
                "kill_hev" -> {
                    try { HevBridge.stopService() } catch (e: Exception) { Log.w(TAG, "debug kill hev: ${e.message}") }
                    Log.w(TAG, "DEBUG_TUNNEL killed hev; xray=${coreController != null}")
                }
                "kill_core" -> {
                    try { coreController?.stopLoop() } catch (e: Exception) { Log.w(TAG, "debug kill core: ${e.message}") }
                    coreController = null
                    Log.w(TAG, "DEBUG_TUNNEL killed core")
                }
                "status" -> Log.w(TAG, "DEBUG_TUNNEL connected=${isConnected.get()} running=${HevBridge.isRunning()} hev=${HevBridge.getStats()?.toList()}")
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        ensureChannel()
        try {
            ContextCompat.registerReceiver(
                this,
                screenOffReceiver,
                IntentFilter(Intent.ACTION_SCREEN_OFF),
                ContextCompat.RECEIVER_NOT_EXPORTED
            )
        } catch (e: Exception) {
            Log.w(TAG, "screen receiver register failed: ${e.message}")
        }
        if (BuildConfig.DEBUG) {
            try {
                ContextCompat.registerReceiver(
                    this, debugTunnelReceiver, IntentFilter(DEBUG_TUNNEL_ACTION),
                    ContextCompat.RECEIVER_EXPORTED
                )
            } catch (e: Exception) {
                Log.w(TAG, "debug receiver register failed: ${e.message}")
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_CONNECT -> {
                // The activity uses startForegroundService(): we MUST call startForeground()
                // within ~5s or Android kills the app (ForegroundServiceDidNotStartInTimeException).
                enterForeground("در حال اتصال…")
                val link = intent.getStringExtra(EXTRA_LINK)
                if (!link.isNullOrEmpty() && ServerListOps.isInfoLink(link)) {
                    // ورودی‌های info فقط اطلاعات حساب‌اند و هرگز نباید برای انتقال دیتا وصل شوند.
                    Log.w(TAG, "Refusing to connect to info-only entry")
                    VpnStatus.setLastError("این مورد اطلاعات حساب است، سرور اتصال نیست")
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf()
                } else if (!link.isNullOrEmpty()) {
                    cancelClearJobs()
                    failoverTried.clear()
                    lastFailoverServer = null
                    startVpn(link)
                } else {
                    Log.e(TAG, "Link is empty")
                    VpnStatus.setLastError("لینک سرور خالی است")
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf()
                }
            }
            ACTION_DISCONNECT -> stopVpn()
            ACTION_TRADER_BLOCK -> blockTrader("🛡 تریدر: اینترنت موقتاً مسدود است — برای اتصال دوباره، «اتصال» را بزن")
            ACTION_SWITCH -> {
                val link = intent.getStringExtra(EXTRA_LINK)
                if (!link.isNullOrEmpty() && !ServerListOps.isInfoLink(link)) {
                    switchTraderLink(link)
                }
            }
            else -> if (!isConnected.get() && !isConnecting.get()) stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        connectJob?.cancel()
        try { unregisterReceiver(screenOffReceiver) } catch (e: Exception) { /* already gone */ }
        if (BuildConfig.DEBUG) {
            try { unregisterReceiver(debugTunnelReceiver) } catch (e: Exception) { /* already gone */ }
        }
        // Best-effort synchronous release in case the system destroys us mid-connection.
        releaseResources()
        serviceScope.cancel()
        super.onDestroy()
    }

    override fun onRevoke() {
        Log.w(TAG, "VPN revoked by system")
        stopVpn()
        super.onRevoke()
    }

    private fun startVpn(link: String) {
        if (ServerListOps.isInfoLink(link)) {
            Log.w(TAG, "Refusing to start VPN for info-only entry")
            VpnStatus.setLastError("این مورد اطلاعات حساب است، سرور اتصال نیست")
            return
        }
        if (isConnected.get() || !isConnecting.compareAndSet(false, true)) {
            Log.w(TAG, "Already connected/connecting")
            return
        }
        disconnectRequested.set(false)
        traderBlockRequested = false
        currentLink = link
        VpnStatus.setCurrentServerLink(link)
        VpnStatus.setConnecting(true)
        VpnStatus.setLastError(null)

        connectJob = serviceScope.launch {
            try {
                Log.d(TAG, "========== VPN CONNECT START ==========")

                // 1. Xray config (throws IllegalArgumentException with a readable message)
                //    اگر «اشتراک روی هات‌اسپات» روشن باشد، یک پروکسی HTTP روی شبکه‌ی محلی هم اضافه می‌شود.
                val hotspotShare = ProfileManager.loadHotspotShare(this@SchnellVpnService)
                val hotspotPort = if (hotspotShare) HOTSPOT_HTTP_PORT else 0

                // انتخاب هوشمند پروتکل: اگر فعال باشد و برای این لینک ترکیبِ تست‌شده‌ای
                // ذخیره باشد، برایش استفاده می‌شود. override نامعتبر → به کانفیگ اصلی برمی‌گردد.
                val storedOverride = if (ProfileManager.loadSmartProtocol(this@SchnellVpnService)) {
                    ProtocolStore.bestOutbound(this@SchnellVpnService, link)
                } else null
                val outboundOverride = storedOverride
                    ?.takeIf { ProtocolTuner.isValidOutboundOverride(link, it) }
                if (storedOverride != null && outboundOverride == null) {
                    Log.w(TAG, "Stored smart-protocol override invalid; using original config")
                }
                val speedOptimize = ProfileManager.loadSpeedOptimize(this@SchnellVpnService)
                val resolvedAddress = XrayConfigBuilder.endpointOf(link)?.first?.let {
                    ResilientDns.resolve(this@SchnellVpnService, it)
                }
                val config = XrayConfigBuilder.buildConfig(
                    link, SOCKS_PORT, hotspotPort, outboundOverride,
                    smartRouting = speedOptimize, resolvedAddress = resolvedAddress
                )
                VpnStatus.setLastXrayConfig(config)
                XrayLogBuffer.clear()
                XrayLogBuffer.record(
                    "connect",
                    "hotspot=$hotspotShare smartProto=${outboundOverride != null} smartRouting=$speedOptimize"
                )

                // 2. Xray environment
                try {
                    Libv2ray.initCoreEnv(filesDir.absolutePath, "")
                } catch (e: Exception) {
                    Log.w(TAG, "initCoreEnv warning: ${e.message}")
                }

                // 3. TUN interface.
                // «تریدر» (kill switch): reuse the existing TUN so retries/reconnects never
                // open a leak window where the real IP is exposed.
                val tun = tunPfd ?: establishTun()
                ?: throw IllegalStateException("ساخت TUN ناموفق بود — مجوز VPN داده نشده")
                tunPfd = tun // keep a reference immediately so cleanup can always close it

                // 4. Xray-core + 5. hev-socks5-tunnel: start both, then verify real data flow.
                //    If a smart-protocol variant is in use and it fails, drop it and retry
                //    once with the original (untouched) config — 1.6.9 behavior is the floor.
                val tunnelMs = tryStartTunnel(tun, config, link, hotspotPort, outboundOverride)
                if (disconnectRequested.get()) throw CancellationException("Disconnected during connect")
                if (tunnelMs == null) {
                    throw IllegalStateException("اتصال برقرار شد ولی دیتا رد نمی‌شود — سرور یا کانفیگ را چک کن")
                }

                VpnStatus.setDataFlowing(true)
                VpnStatus.setTunnelLatency(tunnelMs.toInt())
                VpnStatus.setConnecting(false)
                VpnStatus.setConnected(true)
                VpnStatus.setKillSwitchActive(false)
                VpnStatus.setConnectStartMillis(System.currentTimeMillis())
                currentLink?.let { failoverTried.add(it) }
                withContext(Dispatchers.Main) { updateNotification("🟢 متصل شدید", true) }
                Log.d(TAG, "========== VPN CONNECTED ==========")

                cancelClearJobs()
                startStatsCollection()
                startHealthChecks()

            } catch (e: CancellationException) {
                Log.i(TAG, "قطع حین اتصال")
                if (traderBlockRequested && ProfileManager.loadClearInternet(this@SchnellVpnService)) {
                    retainKillSwitch()
                } else {
                    cleanupResources()
                }
            } catch (e: Exception) {
                Log.e(TAG, "VPN error: ${e.message}", e)
                val clear = ProfileManager.loadClearInternet(this@SchnellVpnService)
                val mr = ProfileManager.loadMrNetwork(this@SchnellVpnService) && !clear
                if (!disconnectRequested.get() && (clear || mr)) {
                    val failedLink = link
                    val next = if (mr) advanceToNextFailover(failedLink) else null
                    if (clear) {
                        // «تریدر» kill switch: keep the TUN open as a black hole and only stop
                        // the core/relay. The real IP is never exposed while retrying.
                        retainKillSwitch()
                    } else {
                        releaseResources()
                    }
                    isConnected.set(false)
                    VpnStatus.setConnected(false)
                    VpnStatus.setDataFlowing(false)
                    VpnStatus.setTunnelLatency(0)
                    when {
                        clear -> {
                            // «تریدر»: never switch; wait for internet and retry the same server.
                            VpnStatus.setConnecting(false)
                            VpnStatus.setCurrentServerLink(failedLink)
                            currentLink = failedLink
                            Log.w(TAG, "Trader connect failed; kill switch retained; retrying same server")
                            updateNotification("🔁 تریدر: تلاش مجدد برای همان سرور…", true)
                            scheduleClearRetry(failedLink)
                        }
                        next != null -> {
                            VpnStatus.setConnecting(true)
                            VpnStatus.setCurrentServerLink(next.link)
                            currentLink = next.link
                            updateNotification("⏳ سوئیچ به ${next.name}…", true)
                            mrNotice("سرور قبلی جواب نداد؛ سرور جایگزین (${next.name}) را انتخاب کردم")
                            serviceScope.launch {
                                delay(250)
                                startVpn(next.link)
                            }
                        }
                        else -> {
                            VpnStatus.setConnecting(false)
                            VpnStatus.setLastError("هیچ سرور دیگری جواب نداد — اتصال قطع شد")
                            cleanupResources()
                        }
                    }
                } else {
                    VpnStatus.setConnecting(false)
                    if (traderBlockRequested && clear) {
                        retainKillSwitch()
                    } else {
                        VpnStatus.setLastError(e.message ?: "Unknown error")
                        cleanupResources()
                    }
                }
            } finally {
                isConnecting.set(false)
                // «تریدر» با «فقط قطع کن؛ اینترنت مسدود بماند»: TUN باید باز بماند و
                // cleanupResources هرگز نباید آن را ببندد (وگرنه IP واقعی لو می‌رود).
                val keepBlocked = traderBlockRequested &&
                    ProfileManager.loadClearInternet(this@SchnellVpnService)
                if (disconnectRequested.get() && isConnected.get() && !keepBlocked) {
                    cleanupResources()
                }
            }
        }
    }

    private fun cancelClearJobs() {
        try { clearWaitJob?.cancel() } catch (_: Exception) { }
        clearWaitJob = null
        try { clearRetryJob?.cancel() } catch (_: Exception) { }
        clearRetryJob = null
    }

    /** Wait (cheap polling) until internet is back, then reconnect the same server. */
    private fun scheduleClearRetry(link: String) {
        if (disconnectRequested.get() || !ProfileManager.loadClearInternet(this)) return
        clearRetryJob?.cancel()
        clearRetryJob = serviceScope.launch {
            // The failed connect job is still unwinding (isConnecting is cleared in its
            // finally block), so give it a moment before retrying the same link.
            delay(CLEAR_RETRY_DELAY_MS)
            while (isActive && !disconnectRequested.get() &&
                ProfileManager.loadClearInternet(this@SchnellVpnService)
            ) {
                if (isConnected.get() || isConnecting.get()) return@launch
                if (NetworkUtils.hasInternet(this@SchnellVpnService)) {
                    Log.w(TAG, "Clear-internet retrying $link")
                    startVpn(link)
                    return@launch
                }
                delay(CLEAR_RETRY_DELAY_MS)
            }
            if (!isConnected.get() && !isConnecting.get() && !disconnectRequested.get()) {
                cleanupResources()
            }
        }
    }

    /** Clear-internet: tunnel died while phone is offline — wait for network, then same server. */
    private fun scheduleClearWait(link: String) {
        if (disconnectRequested.get() || !ProfileManager.loadClearInternet(this)) return
        clearWaitJob?.cancel()
        clearWaitJob = serviceScope.launch {
            while (isActive && !disconnectRequested.get() &&
                ProfileManager.loadClearInternet(this@SchnellVpnService)
            ) {
                if (isConnected.get() || isConnecting.get()) return@launch
                if (NetworkUtils.hasInternet(this@SchnellVpnService)) {
                    Log.w(TAG, "Clear-internet network back; reconnecting $link")
                    startVpn(link)
                    return@launch
                }
                delay(2_000L)
            }
            if (!isConnected.get() && !isConnecting.get() && !disconnectRequested.get()) {
                cleanupResources()
            }
        }
    }

    /** Tear down the dead tunnel and reconnect exactly [link] («تریدر» lock, TUN kept). */
    private suspend fun reconnectSameLink(link: String, notice: String) {
        retainKillSwitch()
        isConnected.set(false)
        isConnecting.set(false)
        VpnStatus.setConnected(false)
        VpnStatus.setDataFlowing(false)
        VpnStatus.setTunnelLatency(0)
        VpnStatus.setConnecting(true)
        VpnStatus.setCurrentServerLink(link)
        currentLink = link
        failoverTried.clear()
        failoverTried.add(link)
        Log.w(TAG, "Trader reconnecting same link; kill switch retained")
        updateNotification(notice, true)
        serviceScope.launch {
            delay(200)
            startVpn(link)
        }
    }

    /**
     * «تریدر» kill switch: stop the core/relay and counters, but keep the TUN open.
     * All system traffic keeps flowing into the (now dead) TUN and is dropped, so the
     * real IP cannot leak while we wait for / retry the same server.
     */
    private suspend fun retainKillSwitch() {
        statsJob?.cancel(); statsJob = null
        healthJob?.cancel(); healthJob = null
        stopCoreAndHev()
        if (tunPfd == null) {
            tunPfd = establishTun()
        }
        VpnStatus.setKillSwitchActive(tunPfd != null)
    }

    /** Build (or rebuild) the TUN interface. In «تریدر» mode IPv6 is routed into the
     *  same black hole so it can never bypass the kill switch. */
    private suspend fun establishTun(): ParcelFileDescriptor? = withContext(Dispatchers.Main) {
        val builder = Builder()
            .setSession("SchnellVPN")
            .setMtu(TUN_MTU)
            .addAddress(TUN_IPV4, 32)
            .addRoute("0.0.0.0", 0)
            .addDnsServer("1.1.1.1")
            .addDnsServer("8.8.8.8")
        if (ProfileManager.loadClearInternet(this@SchnellVpnService)) {
            try {
                builder.addAddress("fd00:1:fd00:1:fd00:1:fd00:1", 128)
                builder.addRoute("::", 0)
            } catch (e: Exception) {
                Log.w(TAG, "IPv6 black-hole route failed: ${e.message}")
            }
        }
        // خود اپ از VPN مستثنی می‌شود تا routing loop نشود
        try {
            builder.addDisallowedApplication(packageName)
        } catch (e: Exception) {
            Log.e(TAG, "addDisallowedApplication(self) failed: ${e.message}")
        }
        // اپ‌های انتخابی کاربر (split tunneling) هم از VPN عبور نمی‌کنند
        for (pkg in ProfileManager.loadExcludedPackages(this@SchnellVpnService)) {
            if (pkg == packageName) continue
            try {
                builder.addDisallowedApplication(pkg)
            } catch (e: Exception) {
                Log.w(TAG, "exclude $pkg failed: ${e.message}")
            }
        }
        builder.establish()
    }

    /**
     * Xray-core + hev-socks5-tunnel را بالا می‌آورد و بررسی می‌کند که واقعاً داده رد می‌شود.
     * اگر ترکیبِ هوشمندِ پروتکل (outboundOverride) استفاده شده باشد و داده‌ای رد نشود،
     * آن ترکیب را از ProtocolStore پاک می‌کند، هسته و رله‌ی SOCKS را با کانفیگ اصلی
     * (لینکِ دست‌نخورده، رفتار 1.6.9) دوباره بالا می‌آورد و یک‌بار دیگر probe می‌کند.
     *
     * @return تأخیر تونل (ms) یا null اگر هیچ‌کدام داده رد نشد.
     */
    private suspend fun tryStartTunnel(
        tun: ParcelFileDescriptor,
        config: String,
        link: String,
        hotspotPort: Int,
        outboundOverride: String?
    ): Long? {
        if (!startCoreAndHev(tun, config)) {
            throw IllegalStateException("راه‌اندازی hev-socks5-tunnel ناموفق بود")
        }
        if (disconnectRequested.get()) throw CancellationException("Disconnected during connect")
        isConnected.set(true)

        // تا وقتی مطمئن نشدیم دیتا واقعاً رد می‌شود، UI را «در حال اتصال» نگه می‌داریم.
        withContext(Dispatchers.Main) { updateNotification("⏳ بررسی عبور دیتا…", true) }
        var tunnelMs = probeTunnel()
        if (tunnelMs != null || disconnectRequested.get() || outboundOverride == null) return tunnelMs

        // Fallback: ترکیبِ هوشمندِ ذخیره‌شده کار نکرد؛ پاکش کن و با کانفیگ اصلی دوباره امتحان کن.
        Log.w(TAG, "Smart-protocol variant produced no data; retrying with original config")
        XrayLogBuffer.record("connect", "smart-protocol fallback to original config")
        ProtocolStore.clearFor(this, link)
        stopCoreAndHev()
        val fallbackPin = XrayConfigBuilder.endpointOf(link)?.first?.let {
            ResilientDns.resolve(this, it)
        }
        val fallbackConfig = XrayConfigBuilder.buildConfig(
            link, SOCKS_PORT, hotspotPort, null,
            smartRouting = ProfileManager.loadSpeedOptimize(this),
            resolvedAddress = fallbackPin
        )
        VpnStatus.setLastXrayConfig(fallbackConfig)
        if (!startCoreAndHev(tun, fallbackConfig)) {
            throw IllegalStateException("راه‌اندازی hev-socks5-tunnel ناموفق بود")
        }
        if (disconnectRequested.get()) return null
        return probeTunnel()
    }

    /** Xray-core + hev-socks5-tunnel را با [config] شروع می‌کند (TUN را دست نمی‌نماید). */
    private fun startCoreAndHev(tun: ParcelFileDescriptor, config: String): Boolean {
        // 4. Xray-core: local SOCKS5 inbound only. tunFd = 0 → Xray does NOT touch the TUN
        //    (hev-socks5-tunnel owns it; passing the same fd to both would conflict).
        val controller = CoreController(this)
        coreController = controller
        controller.startLoop(config, 0)

        // 5. hev-socks5-tunnel: TUN -> 127.0.0.1:SOCKS_PORT
        val hevConf = HevBridge.writeConfig(filesDir, SOCKS_PORT, TUN_MTU, TUN_IPV4)
        return HevBridge.startService(hevConf.absolutePath, tun.fd)
    }

    /** فقط هسته و رله‌ی SOCKS را می‌ایستاند (TUN را نه — برای restart دوباره لازم است). */
    private fun stopCoreAndHev() {
        try { HevBridge.stopService() } catch (e: Exception) { Log.w(TAG, "hev stop: ${e.message}") }
        try { coreController?.stopLoop() } catch (e: Exception) { Log.w(TAG, "Xray stop: ${e.message}") }
        coreController = null
    }

    /** فرصت کوتاه تا SOCKS محلی Xray بالا بیاید؛ سپس دو تست سریع با بودجه‌ی زمانی. */
    private suspend fun probeTunnel(): Long? {
        var tunnelMs: Long? = null
        for (attempt in 0 until 2) {
            delay(if (attempt == 0) 300L else 400L)
            if (disconnectRequested.get()) break
            // Xray's SOCKS listener can answer even when hev/TUN is dead; require the
            // TUN relay itself to be alive as well before declaring data flowing.
            if (!HevBridge.isRunning()) {
                Log.w(TAG, "Tunnel probe skipped: hev not running (attempt $attempt)")
                continue
            }
            val heavy = ProfileManager.loadMrNetwork(this) &&
                !ProfileManager.loadClearInternet(this) &&
                (ProfileManager.loadNationalNetwork(this) || NetworkUtils.lastMode == "national")
            val ms = TunnelProbe.probeWithLatency(
                SOCKS_PORT,
                if (heavy) TunnelProbe.HEAVY_TIMEOUT_MS
                else if (attempt == 0) 12000 else 4000,
                heavy = heavy
            )
            if (ms != null && HevBridge.isRunning()) {
                tunnelMs = ms
                break
            }
        }
        return tunnelMs
    }

    private fun stopVpn() {
        disconnectRequested.set(true)
        traderBlockRequested = false
        cancelClearJobs()
        // حتی اگر اتصال در جریان باشد، فوراً متوقفش کن تا کاربر روی «قطع» گیر نکند.
        connectJob?.cancel()
        isConnecting.set(false)
        serviceScope.launch { cleanupResources() }
    }

    /** Blocking, idempotent release of native resources (safe from any thread). */
    @Synchronized
    private fun releaseResources() {
        cancelClearJobs()
        statsJob?.cancel(); statsJob = null
        healthJob?.cancel(); healthJob = null
        try { HevBridge.stopService() } catch (e: Exception) { Log.w(TAG, "hev stop: ${e.message}") }
        try { coreController?.stopLoop() } catch (e: Exception) { Log.w(TAG, "Xray stop: ${e.message}") }
        coreController = null
        try { tunPfd?.close() } catch (e: Exception) { Log.w(TAG, "TUN close: ${e.message}") }
        tunPfd = null
        traderBlockRequested = false
        VpnStatus.setKillSwitchActive(false)
    }

    /**
     * «تریدر» manual choice / lock: stop the core but keep the TUN as a black hole
     * (internet stays blocked) until the user connects again.
     */
    private fun blockTrader(notice: String) {
        disconnectRequested.set(true)
        traderBlockRequested = true
        cancelClearJobs()
        val previous = connectJob
        isConnecting.set(false)
        connectJob = serviceScope.launch {
            // Wait for the old connect job to finish its own cancellation cleanup before
            // touching the TUN, so two cleanup paths can never create duplicate TUNs.
            previous?.cancelAndJoin()
            retainKillSwitch()
            isConnected.set(false)
            VpnStatus.setConnected(false)
            VpnStatus.setConnecting(false)
            VpnStatus.setDataFlowing(false)
            VpnStatus.setTunnelLatency(0)
            if (tunPfd != null) {
                updateNotification(notice, true)
            } else {
                traderBlockRequested = false
                cleanupResources()
            }
        }
    }

    /** «تریدر»: switch to a manually chosen link without ever closing the TUN. */
    private fun switchTraderLink(link: String) {
        disconnectRequested.set(false)
        traderBlockRequested = true
        cancelClearJobs()
        val previous = connectJob
        isConnecting.set(false)
        failoverTried.clear()
        connectJob = serviceScope.launch {
            previous?.cancelAndJoin()
            retainKillSwitch()
            isConnected.set(false)
            VpnStatus.setConnected(false)
            VpnStatus.setDataFlowing(false)
            VpnStatus.setTunnelLatency(0)
            VpnStatus.setConnecting(true)
            VpnStatus.setCurrentServerLink(link)
            currentLink = link
            updateNotification("⏳ سوئیچ به سرور جدید…", true)
            delay(150)
            startVpn(link)
        }
    }

    private suspend fun cleanupResources() {
        if (!isCleaning.compareAndSet(false, true)) return
        try {
            releaseResources()
            isConnected.set(false)
            VpnStatus.setConnecting(false)
            VpnStatus.setDataFlowing(false)
            VpnStatus.setCurrentServerLink(null)
            VpnStatus.reset()
            withContext(NonCancellable + Dispatchers.Main) {
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
            connectJob = null
            Log.d(TAG, "========== VPN STOPPED ==========")
        } finally {
            isCleaning.set(false)
        }
    }

    /**
     * Periodically validates the tunnel. Xray's SOCKS probe alone is not enough:
     * it goes straight to 127.0.0.1 and bypasses hev/TUN, so a dead TUN relay used
     * to keep the UI on «متصل» forever. We also require hev-socks5-tunnel to be
     * running with sane counters, and recover after 2 consecutive failures.
     */
    private fun startHealthChecks() {
        healthJob = serviceScope.launch {
            var failures = 0
            var lastHevTotal = -1L
            while (isActive && isConnected.get()) {
                delay(if (screenInteractive()) HEALTH_INTERVAL_MS else HEALTH_INTERVAL_SCREEN_OFF_MS)
                if (!isConnected.get()) break
                val hevStats = HevBridge.getStats()
                val hevRunning = HevBridge.isRunning()
                val hevTotal = hevStats?.let {
                    (it.getOrNull(1) ?: 0L) + (it.getOrNull(3) ?: 0L)
                } ?: -1L
                // Counters going backwards means hev silently died/restarted.
                val hevReset = lastHevTotal > 4096 && hevTotal in 0 until lastHevTotal - 4096
                if (hevTotal >= 0) lastHevTotal = hevTotal
                val hevOk = hevRunning && hevStats != null && !hevReset
                val ms = if (hevOk) TunnelProbe.probeWithLatency(SOCKS_PORT) else null
                if (ms != null) {
                    failures = 0
                    VpnStatus.setDataFlowing(true)
                    VpnStatus.setTunnelLatency(ms.toInt())
                    val rec = lastFailoverServer
                    if (rec != null && !ProfileManager.loadClearInternet(this@SchnellVpnService)) {
                        mrNotice("اتصال برقرار شد؛ سرور $rec")
                    }
                    lastFailoverServer = null
                } else {
                    failures++
                    VpnStatus.setDataFlowing(false)
                    if (failures >= HEALTH_FAILURE_THRESHOLD) {
                        val clear = ProfileManager.loadClearInternet(this@SchnellVpnService)
                        val mr = ProfileManager.loadMrNetwork(this@SchnellVpnService) && !clear
                        val hasNet = NetworkUtils.hasInternet(this@SchnellVpnService)
                        val action = ConnectionPolicy.onHealthFailure(mr, clear, hasNet)
                        val link = currentLink
                        Log.w(
                            TAG,
                            "Tunnel unhealthy x$failures (hevRunning=$hevRunning hevReset=$hevReset " +
                                "clear=$clear mr=$mr hasNet=$hasNet) → $action"
                        )
                        when (action) {
                            RecoveryAction.FAILOVER -> {
                                if (tryFailover()) break
                                mrNotice("همه سرورها در دسترس نبودند؛ اتصال را دستی برقرار کن")
                                VpnStatus.setLastError("هیچ سرور دیگری جواب نداد — اتصال قطع شد")
                                cleanupResources()
                                break
                            }
                            RecoveryAction.RECONNECT_SAME -> {
                                if (link != null) {
                                    mrNotice("اتصال افتاد؛ دوباره به همان سرور وصل می‌شوم")
                                    reconnectSameLink(link, "🔁 تریدر: اتصال مجدد به همان سرور…")
                                } else {
                                    cleanupResources()
                                }
                                break
                            }
                            RecoveryAction.WAIT_FOR_NETWORK -> {
                                if (link != null) {
                                    retainKillSwitch()
                                    isConnected.set(false)
                                    isConnecting.set(false)
                                    VpnStatus.setConnected(false)
                                    VpnStatus.setConnecting(false)
                                    VpnStatus.setDataFlowing(false)
                                    VpnStatus.setTunnelLatency(0)
                                    VpnStatus.setCurrentServerLink(link)
                                    currentLink = link
                                    updateNotification("📴 اینترنت قطع شد — منتظر بازگشت اینترنت…", true)
                                    scheduleClearWait(link)
                                } else {
                                    cleanupResources()
                                }
                                break
                            }
                            RecoveryAction.STOP -> {
                                VpnStatus.setLastError("داده‌ای از تونل رد نمی‌شود — اتصال قطع شد")
                                cleanupResources()
                                break
                            }
                        }
                    }
                }
            }
        }
    }

    /** Pick the next untried server, persist it as selected, and mark it tried. */
    private fun advanceToNextFailover(oldLink: String): VpnServer? {
        val profiles = ProfileStore.load(this)
        val activeId = ProfileStore.loadActiveId(this)
        val profile = profiles.find { it.id == activeId } ?: return null
        val preferCompatible = ProfileManager.loadMrNetwork(this) &&
            !ProfileManager.loadClearInternet(this) &&
            (NetworkUtils.lastMode == "national" || ProfileManager.loadNationalNetwork(this))
        val next = ServerListOps.nextFailover(profile.servers, oldLink, failoverTried, preferCompatible) ?: return null
        failoverTried.add(oldLink)
        failoverTried.add(next.link)
        ProfileStore.save(
            this,
            profiles.map { if (it.id == activeId) it.copy(selectedServerId = next.id) else it }
        )
        lastFailoverServer = next.name
        return next
    }

    /**
     * «آقای شبکه»: وقتی سرور فعلی جواب نمی‌دهد به سرور بعدی (کم‌ترین پینگ) سوئیچ می‌کند.
     * انتخاب پروفایل در ProfileStore ذخیره می‌شود تا UI هم همگام شود.
     */
    private fun tryFailover(): Boolean {
        val oldLink = currentLink ?: return false
        val next = advanceToNextFailover(oldLink) ?: return false
        Log.d(TAG, "Failover → ${next.name}")

        releaseResources()
        VpnStatus.setKillSwitchActive(false)
        isConnected.set(false)
        isConnecting.set(false)
        VpnStatus.setConnected(false)
        VpnStatus.setDataFlowing(false)
        VpnStatus.setTunnelLatency(0)
        VpnStatus.setConnecting(true)
        VpnStatus.setCurrentServerLink(next.link)
        currentLink = next.link
        updateNotification("⏳ سوئیچ به ${next.name}…", true)
        if (ProfileManager.loadMrNetwork(this)) {
            mrNotice("اتصال افتاد؛ سرور جایگزین (${next.name}) را برایت انتخاب کردم")
        }
        serviceScope.launch {
            delay(200)
            startVpn(next.link)
        }
        return true
    }

    private fun startStatsCollection() {
        statsJob = serviceScope.launch {
            var lastTx = 0L
            var lastRx = 0L
            var lastAt = System.currentTimeMillis()
            var lastNotifAt = 0L
            val xrayTotals = XrayOutboundStats.Accumulator()
            var hevZeroPolls = 0
            var loggedSource = false
            while (isActive && isConnected.get()) {
                val interactive = screenInteractive()

                // Xray outbound counters: libv2ray resets them on each query, so it
                // returns a delta that we accumulate here. Fallback for devices where
                // the hev JNI counters stay at zero.
                val controller = coreController
                if (controller != null) {
                    try {
                        xrayTotals.addAndGet(controller.queryAllOutboundTrafficStats())
                    } catch (t: Throwable) {
                        Log.w(TAG, "xray stats: ${t.message}")
                    }
                }

                // hev: [txPackets, txBytes, rxPackets, rxBytes] (cumulative since start)
                val s = HevBridge.getStats()
                val hevTx = if (s != null && s.size >= 4) s[1].coerceAtLeast(0L) else 0L
                val hevRx = if (s != null && s.size >= 4) s[3].coerceAtLeast(0L) else 0L
                val hevHasData = hevTx + hevRx > 0L

                val tx: Long
                val rx: Long
                if (hevHasData) {
                    tx = hevTx
                    rx = hevRx
                    hevZeroPolls = 0
                } else {
                    tx = xrayTotals.tx
                    rx = xrayTotals.rx
                    hevZeroPolls++
                }

                if (!loggedSource && tx + rx > 0L) {
                    loggedSource = true
                    val source = if (hevHasData) "hev" else "xray"
                    Log.d(TAG, "stats source=$source tx=$tx rx=$rx")
                    XrayLogBuffer.record("stats", "source=$source tx=$tx rx=$rx")
                }
                if (hevZeroPolls == 4 && xrayTotals.tx + xrayTotals.rx > 0L) {
                    Log.w(TAG, "hev stats still zero; using Xray outbound counters (${xrayTotals.tx + xrayTotals.rx} B)")
                }

                VpnStatus.setTxRx(tx, rx)
                val now = System.currentTimeMillis()
                val dtMs = (now - lastAt).coerceAtLeast(1L)
                val delta = (tx - lastTx).coerceAtLeast(0L) + (rx - lastRx).coerceAtLeast(0L)
                val speed = delta * 1000L / dtMs // bytes/sec
                lastTx = tx; lastRx = rx; lastAt = now

                // Notification rebuilds are throttled and skipped entirely while
                // the screen is off; the live UI keeps getting VpnStatus updates.
                if (interactive && now - lastNotifAt >= NOTIF_REFRESH_MIN_MS) {
                    val started = VpnStatus.connectStartMillis.value
                    val secs = if (started > 0L) ((now - started) / 1000L).toInt() else 0
                    updateNotificationRich(secs, speed, tx + rx)
                    lastNotifAt = now
                }
                delay(if (interactive) STATS_INTERVAL_MS else STATS_INTERVAL_SCREEN_OFF_MS)
            }
        }
    }

    private fun screenInteractive(): Boolean =
        (getSystemService(Context.POWER_SERVICE) as? PowerManager)?.isInteractive ?: true

    /** اعلان غنی: مدت اتصال + سرعت لحظه‌ای + حجم کل. */
    private fun updateNotificationRich(secs: Int, bytesPerSec: Long, totalBytes: Long) {
        val text = "⏱ ${fmtDuration(secs)}   ⬇ ${fmtSize(bytesPerSec)}/s   Σ ${fmtSize(totalBytes)}"
        updateNotification(text, true)
    }

    private fun fmtDuration(sec: Int): String {
        val h = sec / 3600; val m = (sec % 3600) / 60; val s = sec % 60
        return String.format(java.util.Locale.US, "%02d:%02d:%02d", h, m, s)
    }

    private fun fmtSize(bytes: Long): String {
        if (bytes < 1024L) return "$bytes B"
        val kb = bytes / 1024.0
        if (kb < 1024.0) return String.format(java.util.Locale.US, "%.1f KB", kb)
        val mb = kb / 1024.0
        if (mb < 1024.0) return String.format(java.util.Locale.US, "%.1f MB", mb)
        return String.format(java.util.Locale.US, "%.2f GB", mb / 1024.0)
    }

    // ========== CoreCallbackHandler ==========
    override fun startup(): Long {
        Log.d(TAG, "Xray callback: startup")
        XrayLogBuffer.record("xray", "startup")
        return 0
    }
    override fun shutdown(): Long {
        Log.d(TAG, "Xray callback: shutdown")
        XrayLogBuffer.record("xray", "shutdown")
        return 0
    }
    override fun onEmitStatus(code: Long, message: String?): Long {
        Log.d(TAG, "Xray status [$code]: $message")
        XrayLogBuffer.record("xray-status[$code]", message ?: "")
        return 0
    }

    // ========== Notification ==========
    private fun ensureChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "SchnellVPN", NotificationManager.IMPORTANCE_LOW)
            )
            nm.createNotificationChannel(
                NotificationChannel(MR_CHANNEL_ID, "آقای شبکه", NotificationManager.IMPORTANCE_DEFAULT)
            )
        }
    }

    private fun enterForeground(text: String) {
        val notification = buildNotification(text, true)
        try {
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(NOTIF_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED)
            } else {
                startForeground(NOTIF_ID, notification)
            }
        } catch (e: Exception) {
            Log.e(TAG, "startForeground failed: ${e.message}", e)
        }
    }

    private fun buildNotification(text: String, ongoing: Boolean): android.app.Notification {
        val lang = AppLanguage.fromCode(ProfileManager.loadLanguage(this))
        val pi = PendingIntent.getActivity(
            this, 0,
            Intent(this, MainActivity::class.java).apply { flags = Intent.FLAG_ACTIVITY_NEW_TASK },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        // «تریدر» needs a confirmation before releasing internet, and a Service cannot show
        // a dialog — route the action through MainActivity (singleTop → onNewIntent).
        val disconnectPi = PendingIntent.getActivity(
            this, 1,
            Intent(this, MainActivity::class.java).apply {
                action = ACTION_NOTIFICATION_DISCONNECT
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
            },
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("SchnellVPN")
            .setContentText(translateText(text, lang))
            .setSmallIcon(R.drawable.ic_stat_schnell)
            .setLargeIcon(largeIcon)
            .setOngoing(ongoing)
            .setContentIntent(pi)
            .addAction(
                android.R.drawable.ic_menu_close_clear_cancel,
                translateText("قطع", lang),
                disconnectPi
            )
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    private fun updateNotification(text: String, ongoing: Boolean) {
        try {
            getSystemService(NotificationManager::class.java)
                .notify(NOTIF_ID, buildNotification(text, ongoing))
        } catch (e: Exception) {
            Log.w(TAG, "Notif error: ${e.message}")
        }
    }

    /**
     * اعلانِ کوتاهِ شخصیت‌دار «آقای شبکه» — دقیقاً مثل نوتیفیکیشن تری دسکتاپ.
     * روی کانالِ جدا نمایش می‌شود و پس از چند ثانیه از بین می‌رود.
     */
    private fun mrNotice(message: String) {
        try {
            val lang = AppLanguage.fromCode(ProfileManager.loadLanguage(this))
            val pi = PendingIntent.getActivity(
                this, 2,
                Intent(this, MainActivity::class.java).apply { flags = Intent.FLAG_ACTIVITY_NEW_TASK },
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )
            val notification = NotificationCompat.Builder(this, MR_CHANNEL_ID)
                .setContentTitle("🧑‍💻 " + translateText("آقای شبکه", lang))
                .setContentText(translateText(message, lang))
                .setSmallIcon(R.drawable.ic_stat_schnell)
                .setLargeIcon(largeIcon)
                .setContentIntent(pi)
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .build()
            getSystemService(NotificationManager::class.java).notify(MR_NOTIF_ID, notification)
            Log.d(TAG, "Mr. Network: $message")
        } catch (e: Exception) {
            Log.w(TAG, "Mr. Network notif error: ${e.message}")
        }
    }
}
