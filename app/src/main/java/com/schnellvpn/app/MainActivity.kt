package com.schnellvpn.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.net.Uri
import android.net.VpnService
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.tween
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.CreditCard
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

const val CHECKOUT_URL = "https://a-z-exe.github.io/SchnellVPN/checkout.html"
const val BOT_URL = "https://t.me/SchnellVPN_Support_bot"
const val CHANNEL_URL = "https://t.me/SchnellVPN"

// ---------------- رنگ‌ها (پالتِ نیلی/بنفش به سبک Happ — همگام با دسکتاپ) ----------------
data class AppColors(
    val bg: Color, val surface: Color, val surface2: Color, val border: Color,
    val text: Color, val textDim: Color,
    val accent: Color,              // بنفش #6C6BF5 / #5B5BD6
    val success: Color,             // سبز #34D399
    val danger: Color               // قرمز #F87171
)

val DarkColors = AppColors(
    bg = Color(0xFF17173F),
    surface = Color(0xFF26265E),
    surface2 = Color(0xFF30307A),
    border = Color(0xFF3A3A8A),
    text = Color(0xFFF2F2FF),
    textDim = Color(0xFFB0B0DC),
    accent = Color(0xFF7C7BFF),   // بنفش Happ
    success = Color(0xFF34D399),
    danger = Color(0xFFF87171)
)
val LightColors = AppColors(
    bg = Color(0xFFF1F2FC),
    surface = Color(0xFFFFFFFF),
    surface2 = Color(0xFFECECFF),
    border = Color(0xFFD5D7F5),
    text = Color(0xFF191940),
    textDim = Color(0xFF6B6D96),
    accent = Color(0xFF5B5BD6),   // بنفش تیره
    success = Color(0xFF10B981),
    danger = Color(0xFFEF4444)
)

enum class Tab { HOME, SERVERS, APPS, SETTINGS }

data class ShareData(val title: String, val text: String)

class MainActivity : ComponentActivity() {

    // لیست واقعی سرورها — خالی شروع می‌شه، فقط با لینک Subscription واقعی پر می‌شه
    private val servers = mutableStateListOf<VpnServer>()

    private var loggedIn by mutableStateOf(false)
    private var isDark by mutableStateOf(true)
    private var currentTab by mutableStateOf(Tab.HOME)

    private var selectedServerId by mutableStateOf(-1)
    private var connected by mutableStateOf(false)
    private var connecting by mutableStateOf(false)
    private var durationSec by mutableStateOf(0)
    private var subLink by mutableStateOf("")
    private var searchQuery by mutableStateOf("")
    private var toastText by mutableStateOf<String?>(null)
    private var loginLoading by mutableStateOf(false)
    private var glass by mutableStateOf(true)
    private var refreshing by mutableStateOf(false)
    private var refreshingProfileId by mutableStateOf(-1)
    private val collapsedProfiles = mutableStateListOf<Int>()

    // تنظیمات جدید
    private var autoConnect by mutableStateOf(false)
    private var disconnectOnLock by mutableStateOf(false)
    private var hotspotShare by mutableStateOf(false)
    private var excludedPackages by mutableStateOf<Set<String>>(emptySet())
    private var triggerApps by mutableStateOf<Set<String>>(emptySet())
    private var shareData by mutableStateOf<ShareData?>(null)
    private var updateState by mutableStateOf<UpdateUiState>(UpdateUiState.Idle)
    private var language by mutableStateOf(AppLanguage.FA)
    private var smartProtocol by mutableStateOf(false)
    private var speedOptimize by mutableStateOf(true)
    private var speedTesting by mutableStateOf(false)
    private var speedResult by mutableStateOf<String?>(null)
    private var mrNetwork by mutableStateOf(true)
    private var clearInternet by mutableStateOf(false)
    private var nationalNetwork by mutableStateOf(false)
    // «نت ملی» دستی از تنظیمات: مستقل از تشخیص خودکار، آقای شبکه را مجبور
    // می‌کند مسیر سالم را با کاوش ترافیک سنگین روی شبکهٔ ملی پیدا کند.
    private var nationalMode by mutableStateOf(false)
    private var tuningProtocol by mutableStateOf(false)
    private var showHotspotInfo by mutableStateOf(false)
    private var hotspotIps by mutableStateOf<List<String>>(emptyList())
    private var pendingNotices by mutableStateOf<List<AppNotice>>(emptyList())
    private var showDebug by mutableStateOf(false)

    // پروفایل‌های مستقل (پروفایل ۱، ۲، ۳ …) — هر کدام سرورها و اشتراک خودش را دارد
    private val profiles = mutableStateListOf<ServerProfile>()
    private var activeProfileId by mutableStateOf(-1)
    private var showSplash by mutableStateOf(true)

    private var showAddLinkDialog by mutableStateOf(false)
    private var addLinkInput by mutableStateOf("")
    private var addLinkLoading by mutableStateOf(false)

    private var editingServerId by mutableStateOf(-1)
    private var editServerName by mutableStateOf("")
    private var editServerLink by mutableStateOf("")

    // ==================== مجوز VPN ====================
    private var pendingLink: String? = null

    // «تریدر»: قبل از آزاد کردن اینترنت از کاربر تأیید می‌گیریم
    private var traderConfirmMessage by mutableStateOf("")
    private var traderConfirmAction by mutableStateOf<(() -> Unit)?>(null)
    private var traderConfirmAllowBlock by mutableStateOf(true)

    private val vpnPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) {
            pendingLink?.let { startVpnService(it) }
        } else {
            // کاربر مجوز رو رد کرد (انصراف/دنای)
            toastText = "مجوز VPN داده نشد — دوباره تلاش کن"
            lifecycleScope.launch {
                delay(2600)
                if (toastText == "مجوز VPN داده نشد — دوباره تلاش کن") toastText = null
            }
        }
        pendingLink = null
    }

    // ==================== اسکن QR ====================
    private val scanLauncher = registerForActivityResult(ScanContract()) { result ->
        val text = result.contents
        if (text != null) onQrScanned(text)
    }

    private val cameraPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) launchScanner() else showToast(lifecycleScope, "برای اسکن QR باید دسترسی دوربین رو بدی")
    }

    // Android 13+: without this the VPN notification (and its Disconnect button) is hidden.
    private val notificationPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { /* the VPN works either way; nothing to do */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // نمایش crash قبلی (یک‌بار، خارج از composition)
        val crashFile = java.io.File(filesDir, "last_crash.txt")
        if (crashFile.exists()) {
            val msg = runCatching { crashFile.readText().take(400) }.getOrDefault("")
            crashFile.delete()
            if (msg.isNotEmpty()) {
                android.widget.Toast.makeText(this, "Crash: $msg", android.widget.Toast.LENGTH_LONG).show()
            }
        }

        // بارگذاری پروفایل‌ها از حافظه (با مهاجرت از نسخه‌ی تک‌لیستی قدیمی)
        val savedProfiles = ProfileStore.load(this)
        if (savedProfiles.isNotEmpty()) {
            // نواقص نسخه‌های قبل را جبران کن: سرورهای یک اشتراک که وارد چند پروفایل شده‌اند
            // به پروفایل درستشان برمی‌گردند و تکراری‌ها حذف می‌شوند.
            val repaired = ProfileOps.repair(savedProfiles)
            if (repaired != savedProfiles) ProfileStore.save(this, repaired)
            profiles.addAll(repaired)
            val savedActive = ProfileStore.loadActiveId(this)
            activeProfileId = if (repaired.any { it.id == savedActive }) savedActive
            else repaired.first().id
        } else {
            val legacyServers = ProfileManager.loadServers(this)
            if (legacyServers.isNotEmpty()) {
                profiles.add(
                    ServerProfile(
                        id = 1,
                        name = "پروفایل 1",
                        servers = legacyServers,
                        selectedServerId = ProfileManager.loadSelectedServerId(this),
                        subscriptionUrls = ProfileManager.loadSubscriptionUrls(this)
                    )
                )
                activeProfileId = 1
                ProfileStore.save(this, profiles.toList())
                ProfileStore.saveActiveId(this, 1)
            }
        }
        val active = profiles.find { it.id == activeProfileId }
        if (active != null) {
            servers.addAll(active.servers)
            selectedServerId = active.selectedServerId
                .takeIf { id -> active.servers.any { it.id == id && !ServerListOps.isInfoLink(it.link) } }
                ?: active.servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.id
                ?: -1
            subLink = active.subscriptionUrls.firstOrNull() ?: ""
        }
        if (profiles.isNotEmpty()) loggedIn = true
        // Debug-only test hook: launch with --ez debug_connect true to connect the saved selection.
        if (BuildConfig.DEBUG && intent?.getBooleanExtra("debug_connect", false) == true) {
            val link = servers.find { it.id == selectedServerId }?.link
            if (!link.isNullOrEmpty() && VpnService.prepare(this) == null) {
                startVpnService(link)
            }
        }
        glass = ProfileManager.loadGlass(this)
        autoConnect = ProfileManager.loadAutoConnect(this)
        disconnectOnLock = ProfileManager.loadDisconnectOnLock(this)
        hotspotShare = ProfileManager.loadHotspotShare(this)
        excludedPackages = ProfileManager.loadExcludedPackages(this)
        triggerApps = ProfileManager.loadTriggerApps(this)
        language = AppLanguage.fromCode(ProfileManager.loadLanguage(this))
        Localization.language.value = language
        smartProtocol = ProfileManager.loadSmartProtocol(this)
        speedOptimize = ProfileManager.loadSpeedOptimize(this)
        clearInternet = ProfileManager.loadClearInternet(this)
        mrNetwork = ProfileManager.loadMrNetwork(this) && !clearInternet
        nationalMode = ProfileManager.loadNationalNetwork(this) && mrNetwork && !clearInternet
        if (nationalMode != ProfileManager.loadNationalNetwork(this)) {
            ProfileManager.saveNationalNetwork(this, nationalMode)
        }
        handleIntentAction(intent)

        setContent {
            val colors = if (isDark) DarkColors else LightColors
            val scope = rememberCoroutineScope()
            val lifecycleOwner = LocalLifecycleOwner.current
            val inNewYearSeason = remember { NewYear.isNewYearSeason() }
            var showNewYearGreeting by remember { mutableStateOf(false) }
            var greetingPending by remember {
                mutableStateOf(
                    NewYear.shouldShowGreeting(
                        System.currentTimeMillis(),
                        ProfileManager.loadNewYearSeen(this@MainActivity)
                    )
                )
            }
            LaunchedEffect(showSplash) {
                if (!showSplash && greetingPending) {
                    showNewYearGreeting = true
                    greetingPending = false
                }
            }

            // sync وضعیت اتصال با سرویس — منبع حقیقت: VpnStatus (نه متغیر محلی UI)
            LaunchedEffect(Unit) {
                lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                while (true) {
                    val svc = VpnStatus.isConnected.value
                    val svcConnecting = VpnStatus.isConnecting.value
                    if (connected != svc) {
                        connected = svc
                        // هر زمان وضعیت نهایی شد، «در حال اتصال» باید پاک شود
                        connecting = false
                        if (!svc) { durationSec = 0 }
                    }
                    if (svcConnecting != connecting) connecting = svcConnecting
                    VpnStatus.lastError.value?.let { err ->
                        connecting = false
                        toastText = "خطا: $err"
                        VpnStatus.setLastError(null)
                    }

                    // همگام‌سازی انتخاب سرور با سوئیچ خودکار + پینگ واقعی تونل
                    if (connected) {
                        VpnStatus.currentServerLink.value?.let { link ->
                            val idx = servers.indexOfFirst {
                                it.link == link && !ServerListOps.isInfoLink(it.link)
                            }
                            if (idx >= 0 && servers[idx].id != selectedServerId) {
                                selectedServerId = servers[idx].id
                                syncActiveProfile()
                            }
                        }
                        val liveLatency = VpnStatus.tunnelLatencyMs.value
                        if (liveLatency > 0) {
                            val idx = servers.indexOfFirst { it.id == selectedServerId }
                            if (idx >= 0 && servers[idx].pingMs != liveLatency) {
                                servers[idx] = servers[idx].copy(pingMs = liveLatency)
                                syncActiveProfile()
                            }
                        }
                    }
                    delay(500)
                }
                }
            }

            // تایمر مدت اتصال، فقط وقتی واقعاً متصلیم
            // (حجم مصرفی مستقیم از VpnStatus خوانده می‌شود تا همیشه تازه بماند.)
            LaunchedEffect(connected) {
                if (connected) {
                    durationSec = 0
                    lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                        while (connected) {
                            delay(1000)
                            durationSec++
                        }
                    }
                }
            }

            // پنهان کردن اسپلش بعد از انیمیشن ورود لوگو
            LaunchedEffect(Unit) {
                delay(1900)
                showSplash = false
            }

            // Background probe: open / national / offline. Never blocks the UI;
            // runs only while the screen is visible and slows down once connected
            // so idle CPU stays near zero and nothing wakes up with the screen off.
            LaunchedEffect(Unit) {
                lifecycleOwner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
                    while (true) {
                        nationalNetwork = withContext(Dispatchers.IO) {
                            runCatching { NetworkUtils.probeNetworkMode() }.getOrDefault("open") == "national"
                        }
                        delay(if (connected) 60000L else 20000L)
                    }
                }
            }

            // اعلان‌های استاتیک صفحه‌ی پروژه + پیام/فرمان‌های Worker ادمین؛ هر اعلان یک‌بار
            LaunchedEffect(Unit) {
                delay(2500)
                val lang = language.code
                val known = NoticeFetcher.seen(this@MainActivity)
                // Static page and admin Worker are independent: run them together.
                val (static, hello) = coroutineScope {
                    val staticDeferred = async(Dispatchers.IO) {
                        runCatching { NoticeFetcher.fetchUnseen(this@MainActivity) }
                            .getOrDefault(emptyList())
                    }
                    val helloDeferred = async(Dispatchers.IO) {
                        runCatching { AdminClient.hello(this@MainActivity, lang) }.getOrNull()
                    }
                    staticDeferred.await() to helloDeferred.await()
                }
                val remote = hello?.notices.orEmpty().filter { it.id !in known }
                val merged = (static + remote).distinctBy { it.id }
                if (merged.isNotEmpty()) {
                    merged.forEach { NoticeFetcher.markSeen(this@MainActivity, it.id) }
                    pendingNotices = pendingNotices + merged
                }
                hello?.commands?.forEach { handleRemoteCommand(scope, it) }
            }

            val layoutDirection =
                if (language == AppLanguage.FA) LayoutDirection.Rtl else LayoutDirection.Ltr
            CompositionLocalProvider(LocalLayoutDirection provides layoutDirection) {
            MaterialTheme {
                // با targetSdk 36، روی اندروید ۱۵ به بعد UI پشت نوارهای سیستم کشیده می‌شود؛
                // این padding باعث می‌شود نوار اتصال/ناوبری پایین و محتوای بالای صفحه
                // همیشه جلوی دکمه‌های home/back و نوار وضعیت بمانند (روی نسخه‌های قدیمی بی‌اثر است)
                Surface(color = colors.bg, modifier = Modifier.fillMaxSize().systemBarsPadding()) {
                    Box(Modifier.fillMaxSize()) {
                        if (showSplash) {
                            SplashScreen(colors)
                        } else if (!loggedIn) {
                            LoginScreen(
                                colors = colors,
                                subLink = subLink,
                                loading = loginLoading,
                                glass = glass,
                                isDark = isDark,
                                onSubLinkChange = { subLink = it },
                                onImport = { importSubscription(scope, subLink, isInitialLogin = true) },
                                onScanQr = { startQrScan() },
                                onBuy = { this@MainActivity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(CHECKOUT_URL))) }
                            )
                        } else {
                            Column(Modifier.fillMaxSize()) {
                                Box(Modifier.weight(1f)) {
                                    AnimatedContent(
                                        targetState = currentTab,
                                        transitionSpec = {
                                            (fadeIn(tween(220)) + slideInHorizontally { it / 14 }) togetherWith
                                                (fadeOut(tween(160)) + slideOutHorizontally { -it / 14 })
                                        },
                                        label = "tab"
                                    ) { tab ->
                                    when (tab) {
                                        Tab.HOME -> HomeScreen(
                                            colors = colors,
                                            servers = servers,
                                            selectedId = selectedServerId,
                                            connected = connected,
                                            connecting = connecting,
                                            durationSec = durationSec,
                                            dataMB = VpnStatus.totalMB,
                                            glass = glass,
                                            isDark = isDark,
                                            mrNetwork = mrNetwork,
                                            clearInternet = clearInternet,
                                            nationalNetwork = nationalNetwork || nationalMode,
                                            profiles = profiles,
                                            activeProfileId = activeProfileId,
                                            onSwitchProfile = { switchProfile(it) },
                                            onToggleConnect = { toggleConnect(scope) },
                                            onMrNetwork = { mrNetworkConnect(scope) },
                                            onOpenServers = { currentTab = Tab.SERVERS },
                                            onOpenSettings = { currentTab = Tab.SETTINGS },
                                            onAddLink = { addLinkInput = ""; showAddLinkDialog = true }
                                        )
                                        Tab.SERVERS -> ServersScreen(
                                            colors = colors,
                                            glass = glass,
                                            isDark = isDark,
                                            profiles = profiles,
                                            activeProfileId = activeProfileId,
                                            selectedId = selectedServerId,
                                            refreshing = refreshing,
                                            refreshingProfileId = refreshingProfileId,
                                            mrNetwork = mrNetwork,
                                            collapsedProfileIds = collapsedProfiles,
                                            onToggleProfile = { toggleProfileCollapsed(it) },
                                            onSwitchProfile = { switchProfile(it) },
                                            onShareProfile = { id ->
                                                profiles.find { it.id == id }?.let { p ->
                                                    shareData = ShareData("اشتراک‌گذاری ${p.name}", shareTextFor(p))
                                                }
                                            },
                                            onShareServer = { s ->
                                                shareData = ShareData("اشتراک‌گذاری کانفیگ", s.link)
                                            },
                                            onDeleteServer = { pid, sid -> deleteServer(pid, sid) },
                                            onRefresh = { refreshSubscriptions(scope) },
                                            onRefreshProfile = { refreshSubscriptions(scope, it) },
                                            onSelect = { pid, sid ->
                                                val target = profiles.find { it.id == pid }?.servers?.find { it.id == sid }
                                                if (target != null && ServerListOps.isInfoLink(target.link)) {
                                                    showToast(scope, "این مورد اطلاعات حساب است و برای اتصال استفاده نمی‌شود")
                                                } else {
                                                    if (pid != activeProfileId) switchProfile(pid)
                                                    selectedServerId = sid
                                                    syncActiveProfile()
                                                    // اگر متصل است، سرور جدید را جایگزین می‌کند (قطع → اتصال)
                                                    if (connected || connecting) {
                                                        servers.find { it.id == sid }?.link?.let { link ->
                                                            connectAfterDisconnect(scope, link)
                                                        }
                                                    }
                                                }
                                            },
                                            onTestPings = {
                                                if (!NetworkUtils.hasInternet(this@MainActivity)) {
                                                    for (i in servers.indices) {
                                                        servers[i] = servers[i].copy(pingMs = null)
                                                    }
                                                    syncActiveProfile()
                                                    showToast(scope, "اینترنت گوشی وصل نیست — پینگ امکان‌پذیر نیست")
                                                } else {
                                                    scope.launch {
                                                        showToast(scope, "در حال تست تأخیر واقعی کانفیگ‌ها…")
                                                        val results = measurePings(servers.toList())
                                                        if (results == null) {
                                                            showToast(scope, "تست تأخیر واقعی انجام نشد — دوباره تلاش کن")
                                                            return@launch
                                                        }
                                                        val selectedLink = servers.find { it.id == selectedServerId }?.link
                                                        val (sorted, newSelected) = ServerListOps.applyPings(
                                                            servers.toList(), results, selectedLink
                                                        )
                                                        servers.clear(); servers.addAll(sorted)
                                                        selectedServerId = newSelected
                                                        syncActiveProfile()
                                                        val ok = results.values.count { it != null }
                                                        showToast(scope, "پینگ: $ok از ${results.size} سرور پاسخ دادند")
                                                    }
                                                }
                                            },
                                            onMrNetwork = { mrNetworkConnect(scope) },
                                            onEditServer = { s ->
                                                editingServerId = s.id
                                                editServerName = s.name
                                                editServerLink = s.link
                                            },
                                            onImport = { addLinkInput = ""; showAddLinkDialog = true },
                                            onScanQr = { startQrScan() }
                                        )
                                        Tab.APPS -> AppsScreen(
                                            colors = colors,
                                            glass = glass,
                                            isDark = isDark,
                                            excluded = excludedPackages,
                                            triggers = triggerApps,
                                            onToggleExcluded = { pkg ->
                                                excludedPackages =
                                                    if (pkg in excludedPackages) excludedPackages - pkg
                                                    else excludedPackages + pkg
                                                ProfileManager.saveExcludedPackages(this@MainActivity, excludedPackages)
                                            },
                                            onToggleTrigger = { pkg ->
                                                triggerApps =
                                                    if (pkg in triggerApps) triggerApps - pkg
                                                    else triggerApps + pkg
                                                ProfileManager.saveTriggerApps(this@MainActivity, triggerApps)
                                            },
                                            onOpenAccessibilitySettings = {
                                                runCatching {
                                                    startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                                                }.onFailure {
                                                    showToast(scope, "باز کردن تنظیمات دسترسی ممکن نشد")
                                                }
                                            }
                                        )
                                        Tab.SETTINGS -> SettingsScreen(
                                            colors = colors,
                                            isDark = isDark,
                                            onToggleDark = { isDark = !isDark },
                                            glass = glass,
                                            onToggleGlass = {
                                                glass = !glass
                                                ProfileManager.saveGlass(this@MainActivity, glass)
                                            },
                                            autoConnect = autoConnect,
                                            onToggleAutoConnect = {
                                                autoConnect = !autoConnect
                                                ProfileManager.saveAutoConnect(this@MainActivity, autoConnect)
                                            },
                                            smartProtocol = smartProtocol,
                                            onToggleSmartProtocol = {
                                                smartProtocol = !smartProtocol
                                                ProfileManager.saveSmartProtocol(this@MainActivity, smartProtocol)
                                            },
                                            speedOptimize = speedOptimize,
                                            onToggleSpeedOptimize = {
                                                speedOptimize = !speedOptimize
                                                ProfileManager.saveSpeedOptimize(this@MainActivity, speedOptimize)
                                                showToast(
                                                    scope,
                                                    if (speedOptimize) "بهینه‌سازی سرعت روشن شد — برای اعمال، اتصال را دوباره وصل کن"
                                                    else "بهینه‌سازی سرعت خاموش شد — برای اعمال، اتصال را دوباره وصل کن"
                                                )
                                            },
                                            speedTesting = speedTesting,
                                            speedResult = speedResult,
                                            onSpeedTest = { runSpeedTest(scope) },
                                            mrNetwork = mrNetwork,
                                            onToggleMrNetwork = {
                                                mrNetwork = !mrNetwork
                                                ProfileManager.saveMrNetwork(this@MainActivity, mrNetwork)
                                                if (!mrNetwork && nationalMode) {
                                                    nationalMode = false
                                                    ProfileManager.saveNationalNetwork(this@MainActivity, false)
                                                }
                                                if (mrNetwork && clearInternet) {
                                                    clearInternet = false
                                                    ProfileManager.saveClearInternet(this@MainActivity, false)
                                                    showToast(scope, "آقای شبکه فعال شد — تریدر خاموش شد")
                                                }
                                            },
                                            clearInternet = clearInternet,
                                            onToggleClearInternet = {
                                                clearInternet = !clearInternet
                                                ProfileManager.saveClearInternet(this@MainActivity, clearInternet)
                                                if (clearInternet) {
                                                    if (mrNetwork) {
                                                        mrNetwork = false
                                                        ProfileManager.saveMrNetwork(this@MainActivity, false)
                                                    }
                                                    if (nationalMode) {
                                                        nationalMode = false
                                                        ProfileManager.saveNationalNetwork(this@MainActivity, false)
                                                    }
                                                    showToast(scope, "تریدر روشن شد — فقط به سرور انتخابی وصل می‌شود و در قطعی، اینترنت مسدود می‌ماند")
                                                } else {
                                                    showToast(scope, "تریدر خاموش شد")
                                                }
                                            },
                                            nationalMode = nationalMode,
                                            onToggleNationalMode = {
                                                nationalMode = !nationalMode
                                                ProfileManager.saveNationalNetwork(this@MainActivity, nationalMode)
                                                if (nationalMode) {
                                                    if (!mrNetwork) {
                                                        mrNetwork = true
                                                        ProfileManager.saveMrNetwork(this@MainActivity, true)
                                                    }
                                                    if (clearInternet) {
                                                        clearInternet = false
                                                        ProfileManager.saveClearInternet(this@MainActivity, false)
                                                    }
                                                    showToast(scope, "نت ملی روشن شد — آقای شبکه مسیر سالم را با آزمایش ترافیک سنگین پیدا می‌کند")
                                                } else {
                                                    showToast(scope, "نت ملی خاموش شد")
                                                }
                                            },
                                            tuningProtocol = tuningProtocol,
                                            onRunProtocolTune = { runProtocolTune(scope) },
                                            onProbeUdpTunnel = { probeUdpTunnel(scope) },
                                            disconnectOnLock = disconnectOnLock,
                                            onToggleDisconnectOnLock = {
                                                disconnectOnLock = !disconnectOnLock
                                                ProfileManager.saveDisconnectOnLock(this@MainActivity, disconnectOnLock)
                                            },
                                            hotspotShare = hotspotShare,
                                            onToggleHotspotShare = {
                                                hotspotShare = !hotspotShare
                                                ProfileManager.saveHotspotShare(this@MainActivity, hotspotShare)
                                                if (hotspotShare) {
                                                    hotspotIps = NetworkUtils.localIpv4Addresses()
                                                    showHotspotInfo = true
                                                }
                                            },
                                            onShowHotspotInfo = {
                                                hotspotIps = NetworkUtils.localIpv4Addresses()
                                                showHotspotInfo = true
                                            },
                                            onShareProfile = { id ->
                                                profiles.find { it.id == id }?.let { p ->
                                                    shareData = ShareData("اشتراک‌گذاری ${p.name}", shareTextFor(p))
                                                }
                                            },
                                            updateState = updateState,
                                            onUpdateClick = { onUpdateClick(scope) },
                                            language = language,
                                            onLanguageChange = { lang ->
                                                language = lang
                                                Localization.language.value = lang
                                                ProfileManager.saveLanguage(this@MainActivity, lang.code)
                                            },
                                            profiles = profiles,
                                            activeProfileId = activeProfileId,
                                            onSwitchProfile = { switchProfile(it) },
                                            onDeleteProfile = { deleteProfile(it) },
                                            onLogout = {
                                                requireTraderRelease("خروج از حساب در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟") {
                                                    stopVpn()
                                                    ProfileManager.clearServers(this@MainActivity)
                                                    ProfileManager.clearSubscriptionUrls(this@MainActivity)
                                                    ProfileStore.clear(this@MainActivity)
                                                    profiles.clear()
                                                    activeProfileId = -1
                                                    subLink = ""
                                                    servers.clear()
                                                    selectedServerId = -1
                                                    loggedIn = false
                                                    currentTab = Tab.HOME
                                                }
                                            },
                                            nationalNetwork = nationalNetwork,
                                            onOpenDebug = { showDebug = true }
                                        )
                                    }
                                    }
                                }
                                ConnectBar(
                                    colors = colors,
                                    glass = glass,
                                    isDark = isDark,
                                    serverName = servers.find { it.id == selectedServerId }?.name
                                        ?: active?.selectedServer?.name
                                        ?: servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.name,
                                    connected = connected,
                                    connecting = connecting,
                                    onPing = { pingSelected(scope) },
                                    onToggle = { toggleConnect(scope) }
                                )
                                BottomNav(colors = colors, current = currentTab, onSelect = { currentTab = it })
                            }
                        }

                        if (inNewYearSeason) {
                            SnowOverlay(Modifier.fillMaxSize())
                        }

                        if (editingServerId >= 0) {
                            EditServerDialog(
                                colors = colors,
                                name = editServerName,
                                link = editServerLink,
                                onNameChange = { editServerName = it },
                                onLinkChange = { editServerLink = it },
                                onSave = { saveEditedServer(scope) },
                                onDismiss = { editingServerId = -1 }
                            )
                        }

                        if (showAddLinkDialog) {
                            AddLinkDialog(
                                colors = colors,
                                value = addLinkInput,
                                loading = addLinkLoading,
                                onChange = { addLinkInput = it },
                                onConfirm = { importSubscription(scope, addLinkInput, isInitialLogin = false) },
                                onDismiss = { if (!addLinkLoading) showAddLinkDialog = false }
                            )
                        }

                        shareData?.let { data ->
                            ShareDialog(colors, data.title, data.text, onDismiss = { shareData = null })
                        }

                        pendingNotices.firstOrNull()?.let { item ->
                            NoticeDialog(
                                colors = colors,
                                notice = item,
                                onDismiss = { pendingNotices = pendingNotices.drop(1) },
                                onUpdate = {
                                    pendingNotices = pendingNotices.drop(1)
                                    updateNow(scope)
                                }
                            )
                        }

                        if (showHotspotInfo) {
                            HotspotInfoDialog(
                                colors = colors,
                                ips = hotspotIps,
                                port = 10809,
                                onDismiss = { showHotspotInfo = false }
                            )
                        }

                        if (showDebug) {
                            DebugScreen(
                                colors = colors,
                                isDark = isDark,
                                glass = glass,
                                onBack = { showDebug = false }
                            )
                        }

                        traderConfirmAction?.let { releaseAction ->
                            TraderConfirmDialog(
                                colors = colors,
                                message = traderConfirmMessage,
                                allowBlock = traderConfirmAllowBlock,
                                onRelease = {
                                    traderConfirmAction = null
                                    releaseAction()
                                },
                                onKeepBlocked = {
                                    traderConfirmAction = null
                                    blockTrader()
                                },
                                onDismiss = { traderConfirmAction = null }
                            )
                        }

                        if (showNewYearGreeting) {
                            NewYearGreetingDialog(
                                colors = colors,
                                onDismiss = {
                                    showNewYearGreeting = false
                                    ProfileManager.saveNewYearSeen(
                                        this@MainActivity,
                                        NewYear.seasonKey()
                                    )
                                }
                            )
                        }

                        toastText?.let { msg ->
                            Box(
                                Modifier
                                    .align(Alignment.BottomCenter)
                                    .padding(bottom = 96.dp, start = 18.dp, end = 18.dp)
                                    .fillMaxWidth()
                                    .background(colors.surface2, RoundedCornerShape(14.dp))
                                    .border(1.dp, colors.accent, RoundedCornerShape(14.dp))
                                    .padding(12.dp)
                            ) {
                                Text(msg, color = colors.text, fontSize = 12.5.sp, modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.Center)
                            }
                        }
                    }
                }
            }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handleIntentAction(intent)
    }

    /** Notification «قطع» comes here (singleTop) so «تریدر» can confirm first. */
    private fun handleIntentAction(intent: Intent?) {
        if (intent?.action == SchnellVpnService.ACTION_NOTIFICATION_DISCONNECT) {
            if (clearInternet) {
                requestTraderDisconnect("اینترنت موقتاً مسدود بماند یا آزاد شود؟")
            } else {
                stopVpn()
            }
        }
    }

    private fun isVpnActive(): Boolean =
        connected || connecting || VpnStatus.isConnected.value || VpnStatus.isConnecting.value ||
            VpnStatus.killSwitchActive.value

    /** «تریدر»: ask before a manual disconnect releases the internet. */
    private fun requestTraderDisconnect(message: String = "قطع اتصال در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟") {
        traderConfirmMessage = message
        traderConfirmAllowBlock = true
        traderConfirmAction = {
            stopVpn()
            showToast(lifecycleScope, "اتصال قطع شد — اینترنت آزاد شد")
        }
    }

    /** «تریدر»: ask before an action that necessarily tears the tunnel down. */
    private fun requireTraderRelease(message: String, action: () -> Unit) {
        if (clearInternet && isVpnActive()) {
            traderConfirmMessage = message
            traderConfirmAllowBlock = false
            traderConfirmAction = action
        } else {
            action()
        }
    }

    private fun blockTrader() {
        val i = Intent(this, SchnellVpnService::class.java).apply {
            action = SchnellVpnService.ACTION_TRADER_BLOCK
        }
        runCatching { startService(i) }
        connecting = false
        VpnStatus.setConnecting(false)
        showToast(lifecycleScope, "تریدر: اینترنت تا اتصال دوباره مسدود می‌ماند")
    }

    // ==================== به‌روزرسانی ====================
    private fun onUpdateClick(scope: kotlinx.coroutines.CoroutineScope) {
        if (PlayUpdateBridge.isPlay()) {
            startPlayUpdate(scope)
            return
        }
        when (val st = updateState) {
            is UpdateUiState.Available -> downloadAndInstallUpdate(scope, st.info)
            else -> checkForUpdate(scope)
        }
    }

    /** Play build: Play In-App Updates (immediate flow) instead of APK download. */
    private fun startPlayUpdate(scope: kotlinx.coroutines.CoroutineScope) {
        PlayUpdateBridge.checkAndStartUpdate(
            activity = this@MainActivity,
            onNoUpdate = { showToast(scope, "نسخه‌ی جدیدی موجود نیست") },
            onFailed = { msg -> showToast(scope, "بررسی به‌روزرسانی در گوگل‌پلی ناموفق بود: $msg") }
        )
    }

    private fun checkForUpdate(scope: kotlinx.coroutines.CoroutineScope) {
        if (PlayUpdateBridge.isPlay()) {
            startPlayUpdate(scope)
            return
        }
        if (updateState is UpdateUiState.Checking || updateState is UpdateUiState.Downloading) return
        scope.launch {
            updateState = UpdateUiState.Checking
            val info = UpdateManager.checkForUpdate(this@MainActivity)
            updateState = if (info == null) UpdateUiState.Idle else UpdateUiState.Available(info)
            if (info == null) showToast(scope, "نسخه‌ی جدیدی موجود نیست")
        }
    }

    /** دکمه‌ی «دانلود به‌روزرسانی» در اعلان: بررسی و سپس دانلود/نصب یک‌مرحله‌ای. */
    private fun updateNow(scope: kotlinx.coroutines.CoroutineScope) {
        if (PlayUpdateBridge.isPlay()) {
            startPlayUpdate(scope)
            return
        }
        scope.launch {
            if (updateState is UpdateUiState.Checking || updateState is UpdateUiState.Downloading) return@launch
            updateState = UpdateUiState.Checking
            val info = UpdateManager.checkForUpdate(this@MainActivity, allowSame = true)
            updateState = if (info == null) UpdateUiState.Idle else UpdateUiState.Available(info)
            if (info == null) {
                showToast(scope, "نسخه‌ی جدیدی موجود نیست")
                return@launch
            }
            downloadAndInstallUpdate(scope, info)
        }
    }

    private fun downloadAndInstallUpdate(
        scope: kotlinx.coroutines.CoroutineScope,
        info: UpdateInfo
    ) {
        scope.launch {
            if (!UpdateManager.canInstall(this@MainActivity)) {
                showToast(scope, "اجازه‌ی نصب اپ‌ها را بده و دوباره تلاش کن")
                runCatching { startActivity(UpdateManager.unknownSourcesIntent(this@MainActivity)) }
                return@launch
            }
            updateState = UpdateUiState.Downloading(0)
            val file = UpdateManager.downloadApk(this@MainActivity, info) { p ->
                updateState = UpdateUiState.Downloading(p)
            }
            if (file != null) {
                updateState = UpdateUiState.Idle
                UpdateManager.installApk(this@MainActivity, file)
            } else {
                updateState = UpdateUiState.Error("دانلود ناموفق بود — دوباره تلاش کن")
            }
        }
    }

    /** اجرای فرمان‌های Worker ادمین؛ نتیجه برای هر فرمان به سرور گزارش می‌شود. */
    private fun handleRemoteCommand(scope: kotlinx.coroutines.CoroutineScope, command: RemoteCommand) {
        val status = when (command.kind) {
            "disconnect" -> {
                stopVpn()
                "done"
            }
            "setting" -> applyRemoteSetting(command.payload)
            "force_update" -> {
                val minVersion = command.payload.optString("min_version").trim()
                if (minVersion.isNotEmpty() &&
                    UpdateManager.isNewer(minVersion, UpdateManager.currentVersion(this))
                ) {
                    pendingNotices = pendingNotices + commandNotice(command, minVersion)
                    "done"
                } else {
                    "ignored"
                }
            }
            "notice" -> {
                pendingNotices = pendingNotices + commandNotice(command, "")
                "done"
            }
            else -> "unsupported"
        }
        scope.launch { AdminClient.ack(this@MainActivity, command.id, status) }
    }

    private fun commandNotice(command: RemoteCommand, minVersion: String): AppNotice {
        val force = command.kind == "force_update"
        val payload = command.payload
        val lang = language.code
        val fallbackTitle = if (force) "به‌روزرسانی لازم است" else "اعلان"
        val fallbackMessage = if (force) {
            "نسخهٔ شما قدیمی است. برای ادامه، به نسخهٔ $minVersion به‌روزرسانی کن."
        } else {
            fallbackTitle
        }
        val level = payload.optString("level", "info").lowercase()
        return AppNotice(
            id = "cmd-${command.id}",
            level = when {
                force -> "critical"
                level in setOf("info", "warning", "critical") -> level
                else -> "info"
            },
            title = NoticeFetcher.localized(payload.opt("title"), lang) ?: fallbackTitle,
            message = NoticeFetcher.localized(payload.opt("message"), lang) ?: fallbackMessage,
            update = force || payload.optBoolean("update", false)
        )
    }

    private fun applyRemoteSetting(payload: JSONObject): String {
        val value = payload.opt("value")
        return when (payload.optString("key").trim()) {
            "language" -> {
                val code = value as? String ?: return "ignored"
                val lang = AppLanguage.entries.firstOrNull { it.code.equals(code, ignoreCase = true) }
                    ?: return "ignored"
                language = lang
                ProfileManager.saveLanguage(this, lang.code)
                "done"
            }
            "smart_connect", "mr_network" -> {
                // «اتصال هوشمند» تکی حذف و به آقای شبکه ادغام شد؛ فرمان قدیمی هم همین را می‌زند.
                if (value !is Boolean) return "ignored"
                mrNetwork = value
                ProfileManager.saveMrNetwork(this, value)
                if (!value && nationalMode) {
                    nationalMode = false
                    ProfileManager.saveNationalNetwork(this, false)
                }
                if (value && clearInternet) {
                    clearInternet = false
                    ProfileManager.saveClearInternet(this, false)
                }
                "done"
            }
            "clear_internet" -> {
                if (value !is Boolean) return "ignored"
                clearInternet = value
                ProfileManager.saveClearInternet(this, value)
                if (value) {
                    if (mrNetwork) {
                        mrNetwork = false
                        ProfileManager.saveMrNetwork(this, false)
                    }
                    if (nationalMode) {
                        nationalMode = false
                        ProfileManager.saveNationalNetwork(this, false)
                    }
                }
                "done"
            }
            "national_network" -> {
                if (value !is Boolean) return "ignored"
                nationalMode = value
                ProfileManager.saveNationalNetwork(this, value)
                if (value) {
                    if (!mrNetwork) {
                        mrNetwork = true
                        ProfileManager.saveMrNetwork(this, true)
                    }
                    if (clearInternet) {
                        clearInternet = false
                        ProfileManager.saveClearInternet(this, false)
                    }
                }
                "done"
            }
            "smart_protocol" -> {
                if (value !is Boolean) return "ignored"
                smartProtocol = value
                ProfileManager.saveSmartProtocol(this, value)
                "done"
            }
            "disconnect_on_lock" -> {
                if (value !is Boolean) return "ignored"
                disconnectOnLock = value
                ProfileManager.saveDisconnectOnLock(this, value)
                "done"
            }
            "hotspot_share" -> {
                if (value !is Boolean) return "ignored"
                hotspotShare = value
                ProfileManager.saveHotspotShare(this, value)
                "done"
            }
            else -> "unsupported"
        }
    }

    private fun showToast(scope: kotlinx.coroutines.CoroutineScope, msg: String) {
        scope.launch {
            toastText = msg
            delay(2200)
            if (toastText == msg) toastText = null
        }
    }

    /** ذخیره‌ی تغییرات سرور از دیالوگ ویرایش (نام/لینک). */
    private fun saveEditedServer(scope: kotlinx.coroutines.CoroutineScope) {
        val idx = servers.indexOfFirst { it.id == editingServerId }
        if (idx < 0) {
            editingServerId = -1
            return
        }
        val link = editServerLink.trim()
        if (link.isEmpty() || XrayConfigBuilder.endpointOf(link) == null) {
            showToast(scope, "لینک کانفیگ معتبر نیست")
            return
        }
        val name = editServerName.trim().ifEmpty { servers[idx].name }
        servers[idx] = servers[idx].copy(name = name, link = link, pingMs = null)
        syncActiveProfile()
        editingServerId = -1
        showToast(scope, "سرور ویرایش شد")
    }

    // ==================== پروفایل‌ها ====================
    private fun activeProfile(): ServerProfile? = profiles.find { it.id == activeProfileId }

    /** متن قابل اشتراک‌گذاری یک پروفایل: لینک اشتراک، یا لینک سرور انتخاب‌شده. */
    private fun shareTextFor(profile: ServerProfile): String {
        if (profile.subscriptionUrls.isNotEmpty()) return profile.subscriptionUrls.joinToString("\n")
        val s = profile.servers.find {
            it.id == profile.selectedServerId && !ServerListOps.isInfoLink(it.link)
        } ?: profile.servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }
        return s?.link ?: ""
    }

    private fun replaceProfile(updated: ServerProfile) {
        val i = profiles.indexOfFirst { it.id == updated.id }
        if (i >= 0) profiles[i] = updated
    }

    private fun persistProfiles() {
        ProfileStore.save(this, profiles.toList())
        ProfileStore.saveActiveId(this, activeProfileId)
    }

    /** اگر هیچ پروفایلی نیست، یک پروفایل خالی می‌سازد. */
    private fun ensureProfile() {
        if (profiles.isEmpty()) {
            profiles.add(ServerProfile(1, "پروفایل 1", emptyList(), -1, emptyList()))
            activeProfileId = 1
            persistProfiles()
        } else if (activeProfile() == null) {
            activeProfileId = profiles.first().id
        }
    }

    /** لیست فعلی سرورها/سرور انتخابی را در پروفایل فعال ذخیره می‌کند. */
    private fun syncActiveProfile() {
        val p = activeProfile()
        if (p != null) {
            replaceProfile(p.copy(servers = servers.toList(), selectedServerId = selectedServerId))
        } else if (servers.isNotEmpty()) {
            profiles.add(ServerProfile(1, "پروفایل 1", servers.toList(), selectedServerId, emptyList()))
            activeProfileId = 1
        }
        persistProfiles()
    }

    private fun switchProfile(id: Int) {
        if (id == activeProfileId) return
        requireTraderRelease("تغییر پروفایل در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟") {
            if (connected || connecting) stopVpn()
            doSwitchProfile(id)
        }
    }

    private fun doSwitchProfile(id: Int) {
        syncActiveProfile()
        val p = profiles.find { it.id == id } ?: return
        activeProfileId = id
        servers.clear(); servers.addAll(p.servers)
        selectedServerId = p.selectedServerId
            .takeIf { sid -> p.servers.any { it.id == sid && !ServerListOps.isInfoLink(it.link) } }
            ?: p.servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.id ?: -1
        persistProfiles()
    }

    private fun deleteProfile(id: Int) {
        requireTraderRelease("حذف پروفایل در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟") {
            if (connected || connecting) stopVpn()
            doDeleteProfile(id)
        }
    }

    private fun doDeleteProfile(id: Int) {
        val before = profiles.size
        profiles.removeAll { it.id == id }
        if (profiles.size == before) return
        if (activeProfileId == id) {
            activeProfileId = profiles.firstOrNull()?.id ?: -1
            val p = activeProfile()
            servers.clear()
            if (p != null) servers.addAll(p.servers)
            selectedServerId = p?.selectedServerId ?: -1
        }
        persistProfiles()
        if (profiles.isEmpty()) loggedIn = false
    }

    private fun deleteServer(profileId: Int, serverId: Int) {
        val p = profiles.find { it.id == profileId } ?: return
        val remaining = p.servers.filterNot { it.id == serverId }
        if (remaining.size == p.servers.size) return
        val newSelected =
            if (p.selectedServerId == serverId) {
                remaining.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.id ?: -1
            } else p.selectedServerId
        replaceProfile(p.copy(servers = remaining, selectedServerId = newSelected))
        if (activeProfileId == profileId) {
            servers.clear(); servers.addAll(remaining)
            selectedServerId = newSelected
        }
        persistProfiles()
    }

    /**
     * افزودن یک لینک:
     * - لینک مستقیم کانفیگ (vless/vmess/trojan/ss) → به پروفایل فعلی اضافه می‌شود (بدون اینترنت).
     * - لینک اشتراک (http/https) → یک پروفایل جدید می‌سازد (پروفایل ۱، ۲، ۳ …).
     */
    private fun importSubscription(scope: kotlinx.coroutines.CoroutineScope, link: String, isInitialLogin: Boolean) {
        val trimmed = link.trim()
        if (trimmed.isEmpty()) {
            showToast(scope, "لطفاً یک لینک معتبر وارد کن")
            return
        }
        scope.launch {
            if (isInitialLogin) loginLoading = true else addLinkLoading = true
            try {
                val isHttp = trimmed.startsWith("http://", ignoreCase = true) ||
                    trimmed.startsWith("https://", ignoreCase = true)

                if (!isHttp) {
                    // کانفیگ مستقیم — بدون نیاز به اینترنت
                    val parsed = withContext(Dispatchers.IO) { SubscriptionFetcher.parseContent(trimmed) }
                    if (parsed.isEmpty()) {
                        val unsupported = SubscriptionFetcher.unsupportedInText(trimmed)
                        showToast(
                            scope,
                            if (unsupported.isNotEmpty())
                                "${unsupported.joinToString("، ")} پشتیبانی نمی‌شود (هسته‌ی Xray)"
                            else "این لینک کانفیگ معتبر نیست"
                        )
                        return@launch
                    }
                    ensureProfile()
                    val before = servers.size
                    val merged = ServerListOps.addUnique(servers.toList(), parsed, ServerListOps.MANUAL)
                    val added = merged.size - before
                    servers.clear(); servers.addAll(merged)
                    if (servers.none { it.id == selectedServerId } && servers.isNotEmpty()) {
                        selectedServerId = servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.id ?: -1
                    }
                    syncActiveProfile()
                    loggedIn = true
                    showAddLinkDialog = false
                    showToast(scope, if (added == 0) "این کانفیگ قبلاً اضافه شده بود" else "$added کانفیگ به پروفایل فعلی اضافه شد")
                } else {
                    // اشتراک
                    val result = withContext(Dispatchers.IO) { SubscriptionFetcher.fetchAndParse(this@MainActivity, trimmed) }
                    if (result.isEmpty()) {
                        val unsupported = SubscriptionFetcher.unsupportedInText(trimmed)
                        showToast(
                            scope,
                            if (unsupported.isNotEmpty())
                                "این اشتراک فقط ${unsupported.joinToString("، ")} دارد — هسته‌ی Xray پشتیبانی نمی‌کند"
                            else "هیچ سرور معتبری توی این لینک پیدا نشد"
                        )
                        return@launch
                    }
                    val (numbered, firstSelected) = ServerListOps.renumber(result.map { it.copy(source = trimmed) }, null)
                    if (isInitialLogin && profiles.isEmpty()) {
                        profiles.add(ServerProfile(1, "پروفایل 1", numbered, firstSelected, listOf(trimmed)))
                        activeProfileId = 1
                        servers.clear(); servers.addAll(numbered)
                        selectedServerId = firstSelected
                        loggedIn = true
                        persistProfiles()
                        showToast(scope, "${result.size} سرور با موفقیت اضافه شد")
                    } else {
                        // هر اشتراک جدید = یک پروفایل جدید
                        requireTraderRelease("افزودن پروفایل جدید در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟") {
                            if (connected || connecting) stopVpn()
                            addImportedProfile(trimmed, numbered, firstSelected)
                            showAddLinkDialog = false
                            showToast(scope, "پروفایل جدید با ${numbered.size} سرور ساخته شد")
                        }
                        return@launch
                    }
                }
            } catch (e: Exception) {
                showToast(scope, "خطا در دریافت لینک: ${e.message ?: "اتصال برقرار نشد"}")
            } finally {
                if (isInitialLogin) loginLoading = false else addLinkLoading = false
            }
        }
    }

    private fun addImportedProfile(trimmed: String, numbered: List<VpnServer>, firstSelected: Int) {
        val newId = (profiles.maxOfOrNull { it.id } ?: 0) + 1
        profiles.add(
            ServerProfile(
                id = newId,
                name = "پروفایل $newId",
                servers = numbered,
                selectedServerId = firstSelected,
                subscriptionUrls = listOf(trimmed)
            )
        )
        activeProfileId = newId
        servers.clear(); servers.addAll(numbered)
        selectedServerId = firstSelected
        persistProfiles()
    }

    // ==================== بروزرسانی اشتراک + پینگ + مرتب‌سازی ====================
    /** هر پروفایل مستقل بروز می‌شود؛ دانلود یک پروفایل هرگز سرورهای پروفایل دیگر را دست نمی‌زند. */
    private fun refreshSubscriptions(
        scope: kotlinx.coroutines.CoroutineScope,
        profileId: Int = activeProfileId
    ) {
        if (refreshing) return
        val target = profiles.find { it.id == profileId } ?: return
        val urls = target.subscriptionUrls
        if (urls.isEmpty()) {
            showToast(scope, "${target.name}: لینک اشتراکی ذخیره نشده — اول یک لینک اضافه کن")
            return
        }
        scope.launch {
            refreshing = true
            refreshingProfileId = profileId
            try {
                // ۱) دانلود همه‌ی اشتراک‌ها؛ اشتراکی که دانلودش خراب بشه سرورهای قبلی‌ش رو نگه می‌داره
                val fetched = LinkedHashMap<String, List<VpnServer>?>()
                var failures = 0
                for (url in urls) {
                    val list = try {
                        withContext(Dispatchers.IO) { SubscriptionFetcher.fetchAndParse(this@MainActivity, url) }
                    } catch (e: Exception) {
                        null
                    }
                    if (list.isNullOrEmpty()) {
                        failures++
                        fetched[url] = null
                    } else {
                        fetched[url] = list.map { it.copy(source = url) }
                    }
                }
                if (failures == urls.size) {
                    showToast(scope, "${target.name}: بروزرسانی ناموفق بود — اینترنت یا لینک اشتراک رو چک کن")
                    return@launch
                }

                // ۲) ادغام فقط در همین پروفایل، پینگ واقعی، مرتب‌سازی از کمترین پینگ
                val selectedLink = target.servers.find { it.id == target.selectedServerId }?.link
                val merged = ServerListOps.mergeRefresh(target.servers, fetched)
                val (numbered, _) = ServerListOps.renumber(merged, selectedLink)
                val pings = measurePings(numbered)
                if (pings == null) {
                    showToast(scope, "${target.name}: تست تأخیر واقعی انجام نشد — دوباره تلاش کن")
                    return@launch
                }
                val (sorted, newSelected) = ServerListOps.applyPings(numbered, pings, selectedLink)

                val updated = target.copy(servers = sorted, selectedServerId = newSelected)
                replaceProfile(updated)
                if (profileId == activeProfileId) {
                    servers.clear()
                    servers.addAll(sorted)
                    selectedServerId = newSelected
                }
                persistProfiles()

                val alive = sorted.count { it.pingMs != null }
                val note = if (failures > 0) " ($failures لینک دانلود نشد)" else ""
                showToast(scope, "${updated.name}: ${sorted.size} سرور بروزرسانی شد؛ $alive تا پاسخ دادن$note")
            } catch (e: Exception) {
                showToast(scope, "خطا در بروزرسانی: ${e.message ?: "نامشخص"}")
            } finally {
                refreshing = false
                refreshingProfileId = -1
            }
        }
    }

    private fun toggleProfileCollapsed(id: Int) {
        if (id in collapsedProfiles) collapsedProfiles.remove(id) else collapsedProfiles.add(id)
    }

    // ==================== اسکن QR ====================
    private fun startQrScan() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            cameraPermissionLauncher.launch(Manifest.permission.CAMERA)
            return
        }
        launchScanner()
    }

    private fun launchScanner() {
        val options = ScanOptions().apply {
            setDesiredBarcodeFormats(ScanOptions.QR_CODE)
            setPrompt("QR کانفیگ یا لینک اشتراک رو داخل کادر بگیر")
            setBeepEnabled(false)
            setOrientationLocked(false)
        }
        scanLauncher.launch(options)
    }

    /** QR می‌تونه لینک اشتراک (https://…) یا یک/چند کانفیگ (vless:// vmess:// trojan:// ss://) باشه. */
    private fun onQrScanned(raw: String) {
        val scope = lifecycleScope
        val text = raw.trim()
        if (text.isEmpty()) return

        if (text.startsWith("http://", ignoreCase = true) || text.startsWith("https://", ignoreCase = true)) {
            importSubscription(scope, text, isInitialLogin = !loggedIn)
            return
        }

        val parsed = SubscriptionFetcher.parseContent(text)
        if (parsed.isEmpty()) {
            showToast(scope, "این QR یک کانفیگ یا لینک اشتراک معتبر نیست")
            return
        }

        val before = servers.size
        val merged = ServerListOps.addUnique(servers.toList(), parsed, ServerListOps.MANUAL)
        val added = merged.size - before
        if (added == 0) {
            showToast(scope, "این کانفیگ قبلاً اضافه شده بود")
            return
        }

        servers.clear()
        servers.addAll(merged)
        // اولین سرور جدید (غیر از ورودی اطلاعاتی) را انتخاب کن تا بشه فوراً وصل شد
        selectedServerId = (merged.drop(before).firstOrNull { !ServerListOps.isInfoLink(it.link) }
            ?: merged.firstOrNull { !ServerListOps.isInfoLink(it.link) })?.id ?: -1
        loggedIn = true
        ensureProfile()
        syncActiveProfile()
        showToast(scope, if (added == 1) "کانفیگ اضافه و انتخاب شد" else "$added کانفیگ اضافه شد")
    }

    // ==================== اتصال / قطع VPN ====================

    /** تست ترکیب‌های پروتکل برای سرور انتخابی (هسته‌ی موقت) و ذخیره‌ی برنده. */
    private fun runProtocolTune(scope: kotlinx.coroutines.CoroutineScope) {
        if (tuningProtocol) return
        val link = servers.find { it.id == selectedServerId }?.link
            ?: activeProfile()?.selectedServer?.link
            ?: servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.link
        if (link == null) {
            showToast(scope, "اول یک سرور انتخاب کن")
            return
        }
        if (ServerListOps.isInfoLink(link)) {
            showToast(scope, "این مورد اطلاعات حساب است و برای اتصال استفاده نمی‌شود")
            return
        }
        tuningProtocol = true
        scope.launch {
            val msg = try {
                val result = ProtocolTuner.tune(this@MainActivity, link)
                when {
                    result == null -> "تست پروتکل انجام نشد (هسته‌ی موقت بالا نیامد)"
                    !result.bestOk -> {
                        ProtocolStore.clearFor(this@MainActivity, link)
                        "هیچ ترکیبی روی این سرور جواب نداد — کانفیگ اصلی حفظ شد"
                    }
                    result.bestIsBase -> {
                        ProtocolStore.clearFor(this@MainActivity, link)
                        "کانفیگ اصلی بهترین بود (${result.bestMs} ms)"
                    }
                    else -> {
                        val override = ProtocolTuner.applyVariant(link, result.bestVariant)
                        ProtocolStore.saveBest(
                            this@MainActivity, link, result.bestVariant, override, result.bestMs ?: 0
                        )
                        "ترکیب «${result.bestVariant.name}» برنده شد (${result.bestMs} ms)"
                    }
                }
            } catch (e: Exception) {
                "خطا در تست پروتکل: ${e.message}"
            }
            tuningProtocol = false
            showToast(scope, msg)
        }
    }

    /** تست تشخیصی UDP/QUIC روی تونلِ فعال (مسیر ترافیک یوتیوب/اینستاگرام). */
    private fun probeUdpTunnel(scope: kotlinx.coroutines.CoroutineScope) {
        if (!VpnStatus.isConnected.value) {
            showToast(scope, "اول وصل شو — تست روی تونلِ فعال انجام می‌شود")
            return
        }
        scope.launch {
            val ms = withContext(Dispatchers.IO) {
                TunnelProbe.probeUdp(SchnellVpnService.SOCKS_PORT, 4000)
            }
            showToast(
                scope,
                if (ms != null) "UDP/QUIC در تونل رد می‌شود (${ms} ms)"
                else "UDP در تونل جواب نداد — یوتیوب/اینستاگرام ممکن است باز نشود"
            )
        }
    }

    private fun toggleConnect(scope: kotlinx.coroutines.CoroutineScope) {
        if (connected || connecting) {
            if (clearInternet) {
                requestTraderDisconnect()
            } else {
                stopVpn()
                showToast(scope, "اتصال قطع شد")
            }
        } else {
            val selectedLink = servers.find { it.id == selectedServerId }?.link
                ?.takeUnless { ServerListOps.isInfoLink(it) }
            val profileLink = activeProfile()?.selectedServer?.link
                ?.takeUnless { ServerListOps.isInfoLink(it) }
            val link = selectedLink
                ?: profileLink
                ?: servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.link
            if (link == null) {
                showToast(scope, "سرور قابل اتصالی موجود نیست")
            } else if (!NetworkUtils.hasInternet(this)) {
                // اگر اینترنت گوشی خاموش باشد، هرگز نباید «وصل» شود
                showToast(scope, "اینترنت گوشی وصل نیست — اول وای‌فای یا دیتا را روشن کن")
            } else {
                connecting = true
                VpnStatus.setConnecting(true)
                connectVpn(link)
                armConnectTimeout(scope)
            }
        }
    }

    private fun armConnectTimeout(scope: kotlinx.coroutines.CoroutineScope) {
        scope.launch {
            delay(60_000)
            if (!VpnStatus.isConnected.value && VpnStatus.isConnecting.value) {
                VpnStatus.setConnecting(false)
                toastText = "اتصال برقرار نشد — دوباره تلاش کن"
                delay(2500)
                if (toastText == "اتصال برقرار نشد — دوباره تلاش کن") toastText = null
            }
        }
    }

    /** اگر اتصالی در جریان است، اول کامل قطع می‌کند و بعد به سرور جدید وصل می‌شود. */
    private fun connectAfterDisconnect(scope: kotlinx.coroutines.CoroutineScope, link: String) {
        val active = VpnStatus.isConnected.value || VpnStatus.isConnecting.value || connected || connecting
        if (active && clearInternet) {
            // «تریدر»: سوئیچ دستی سرور بدون بستن TUN؛ در فاصله‌ی تعویض هسته، ترافیک در سیاه‌چاله می‌افتد.
            val i = Intent(this, SchnellVpnService::class.java).apply {
                action = SchnellVpnService.ACTION_SWITCH
                putExtra(SchnellVpnService.EXTRA_LINK, link)
            }
            runCatching { startService(i) }
            connecting = true
            VpnStatus.setConnecting(true)
            armConnectTimeout(scope)
            return
        }
        if (active) stopVpn()
        scope.launch {
            var waited = 0
            while (waited < 4_000 &&
                (VpnStatus.isConnected.value || VpnStatus.isConnecting.value)
            ) {
                delay(150)
                waited += 150
            }
            if (active) delay(300)
            connecting = true
            VpnStatus.setConnecting(true)
            connectVpn(link)
            armConnectTimeout(scope)
        }
    }

    /**
     * تأخیر واقعی کانفیگ‌ها (Real Delay).
     *
     * هیچ‌وقت به TCP ping ساده برنمی‌گردد: پورت خیلی از سرورها از ایران در چند
     * میلی‌ثانیه SYN-ACK می‌گیرد (مثلاً ۴ms) در حالی که عبور واقعی ترافیک از
     * تونل چند صد میلی‌ثانیه است. ملاک انتخاب و نمایش، فقط Real Delay است.
     * اگر هسته‌ی موقت بالا نیامد یک‌بار دیگر تلاش می‌شود و در صورت شکست
     * `null` برمی‌گردد تا فراخوان خطا نشان دهد و از پینگ‌های قبلی استفاده نکند.
     */
    private suspend fun measurePings(
        list: List<VpnServer>,
        heavy: Boolean = false
    ): Map<Int, Int?>? {
        repeat(2) { attempt ->
            val real = RealDelayTester.measure(this, list, heavy = heavy)
            if (real != null) return real
            if (attempt == 0) delay(350)
        }
        return null
    }

    /** پینگ مجدد سرور انتخاب‌شده از دکمه‌ی نوار پایین. */
    private fun pingSelected(scope: kotlinx.coroutines.CoroutineScope) {
        val server = servers.find { it.id == selectedServerId }
        if (server == null) {
            showToast(scope, "اول یک سرور انتخاب کن")
            return
        }
        if (ServerListOps.isInfoLink(server.link)) {
            showToast(scope, "این مورد اطلاعات حساب است و پینگ نمی‌شود")
            return
        }
        scope.launch {
            showToast(scope, "در حال پینگ…")
            val connectedNow = VpnStatus.isConnected.value
            val isCurrent = connectedNow && VpnStatus.currentServerLink.value == server.link
            var ping: Int? = null
            if (isCurrent) {
                // همان عددی که در صفحه‌ی خانه دیده می‌شود، از داخل تونل واقعی
                ping = try {
                    // کاوش شبکه‌ای مسدودکننده است؛ روی رشته‌ی اصلی اندروید
                    // NetworkOnMainThreadException می‌دهد و بی‌صدا به fallback می‌افتاد.
                    withContext(Dispatchers.IO) {
                        TunnelProbe.probeWithLatency(
                            SchnellVpnService.SOCKS_PORT,
                            timeoutMs = TunnelProbe.DEFAULT_PROBE_TIMEOUT_MS
                        )
                    }?.toInt()?.takeIf { it in 1..TunnelProbe.DEFAULT_PROBE_TIMEOUT_MS }
                } catch (e: Exception) {
                    null
                }
                // پینگ مجدد باید همان لحظه عدد زنده‌ی خانه/لیست را هم درست کند.
                if (ping != null) VpnStatus.setTunnelLatency(ping)
            }
            if (ping == null) {
                val measured = measurePings(listOf(server))
                if (measured == null) {
                    showToast(scope, "تست تأخیر واقعی انجام نشد — دوباره تلاش کن")
                    return@launch
                }
                ping = measured[server.id]
            }

            val idx = servers.indexOfFirst { it.id == server.id }
            if (idx >= 0) {
                servers[idx] = servers[idx].copy(pingMs = ping)
                syncActiveProfile()
            }
            when {
                ping == 0 -> showToast(scope, "Local — بالاست")
                ping == null -> showToast(scope, "سرور پاسخ نداد")
                else -> showToast(scope, "پینگ: $ping ms")
            }
        }
    }

    /**
     * تست سرعت ساده: پینگ واقعی همه‌ی سرورها، انتخاب بهترین سرور و سنجش سرعت
     * دانلود تقریبی از همان سرور. نتیجه در بخش «بهینه‌سازی سرعت» نمایش داده می‌شود.
     */
    private fun runSpeedTest(scope: kotlinx.coroutines.CoroutineScope) {
        if (speedTesting) return
        if (servers.isEmpty()) {
            showToast(scope, "سروری موجود نیست")
            return
        }
        if (!NetworkUtils.hasInternet(this)) {
            showToast(scope, "اینترنت گوشی وصل نیست — اول وای‌فای یا دیتا را روشن کن")
            return
        }
        scope.launch {
            speedTesting = true
            speedResult = "در حال تست پینگ و سرعت…"
            try {
                val results = measurePings(servers.toList())
                if (results == null) {
                    speedResult = null
                    showToast(scope, "تست تأخیر واقعی انجام نشد — دوباره تلاش کن")
                    return@launch
                }
                val selectedLink = servers.find { it.id == selectedServerId }?.link
                val (sorted, newSelected) = ServerListOps.applyPings(
                    servers.toList(), results, selectedLink
                )
                servers.clear(); servers.addAll(sorted)
                selectedServerId = newSelected
                syncActiveProfile()
                val best = sorted
                    .filter {
                        val p = it.pingMs
                        p != null && p > 0 && !PingTester.isLocalLink(it.link) && !ServerListOps.isInfoLink(it.link)
                    }
                    .minByOrNull { it.pingMs ?: Int.MAX_VALUE }
                if (best == null) {
                    speedResult = null
                    showToast(scope, "هیچ سرور سالمی پاسخ نداد")
                    return@launch
                }
                selectedServerId = best.id
                syncActiveProfile()
                val connectedNow = VpnStatus.isConnected.value
                val sameAsCurrent = connectedNow && VpnStatus.currentServerLink.value == best.link
                val mbps = withContext(Dispatchers.IO) {
                    try {
                        if (sameAsCurrent) SpeedTester.downloadViaSocks(SchnellVpnService.SOCKS_PORT)
                        else SpeedTester.downloadWithTempCore(this@MainActivity, best.link)
                    } catch (e: Exception) {
                        null
                    }
                }
                val ping = best.pingMs
                speedResult = buildString {
                    append("پینگ: ").append(ping?.let { "$it ms" } ?: "—")
                    append(" · سرعت دانلود: ")
                    append(if (mbps != null) "%.1f Mbps".format(mbps) else "نامشخص")
                    append("\nبهترین سرور: ").append(best.name)
                }
                showToast(scope, "بهترین سرور انتخاب شد: ${best.name}")
            } catch (e: Exception) {
                speedResult = null
                showToast(scope, "تست سرعت انجام نشد — دوباره تلاش کن")
            } finally {
                speedTesting = false
            }
        }
    }

    /** «آقای شبکه»: تست همه‌ی سرورها، انتخاب بهترین و اتصال. اگر سرور جواب نداد، خودش سوئیچ می‌کند. */
    private fun mrNetworkConnect(scope: kotlinx.coroutines.CoroutineScope) {
        if (servers.isEmpty()) {
            showToast(scope, "سروری موجود نیست")
            return
        }
        if (!NetworkUtils.hasInternet(this)) {
            showToast(scope, "اینترنت گوشی وصل نیست — اول وای‌فای یا دیتا را روشن کن")
            return
        }
        if (clearInternet) {
            // «تریدر»: هرگز سرور را عوض نکن؛ فقط همان سرور انتخابی.
            val selectedLink = servers.find { it.id == selectedServerId }?.link
                ?.takeUnless { ServerListOps.isInfoLink(it) }
                ?: activeProfile()?.selectedServer?.link?.takeUnless { ServerListOps.isInfoLink(it) }
                ?: servers.firstOrNull { !ServerListOps.isInfoLink(it.link) }?.link
            if (selectedLink == null) {
                showToast(scope, "سرور قابل اتصالی موجود نیست")
                return
            }
            if (VpnStatus.isConnected.value && VpnStatus.currentServerLink.value == selectedLink) {
                showToast(scope, "تریدر: همین سرور متصل است")
                return
            }
            showToast(scope, "تریدر: اتصال فقط به سرور انتخابی")
            connectAfterDisconnect(scope, selectedLink)
            return
        }
        scope.launch {
            val wasConnected = connected || VpnStatus.isConnected.value
            if (!wasConnected) {
                connecting = true
                VpnStatus.setConnecting(true)
            }
            // Filtering can start or stop between app launches: re-check the
            // uplink right before choosing, so on a filtered (national) network
            // the compatible exits are tested/preferred first.
            val detectedMode = withContext(Dispatchers.IO) {
                runCatching { NetworkUtils.probeNetworkMode() }.getOrDefault(NetworkUtils.lastMode)
            }
            val filteredNow = detectedMode == "national" || nationalMode
            nationalNetwork = filteredNow
            showToast(scope, if (filteredNow) "فیلترینگ شناسایی شد — در حال یافتن مسیر سالم…" else "در حال تست سرورها…")
            val results = measurePings(servers.toList(), heavy = filteredNow)
            if (results == null) {
                if (!wasConnected) {
                    connecting = false
                    VpnStatus.setConnecting(false)
                }
                showToast(scope, "تست تأخیر واقعی انجام نشد — دوباره تلاش کن")
                return@launch
            }
            val selectedLink = servers.find { it.id == selectedServerId }?.link
            val (sorted, newSelected) = ServerListOps.applyPings(
                servers.toList(), results, selectedLink
            )
            servers.clear(); servers.addAll(sorted)
            selectedServerId = newSelected
            syncActiveProfile()
            val alive = sorted.filter {
                it.pingMs != null && !PingTester.isLocalLink(it.link) && !ServerListOps.isInfoLink(it.link)
            }
            // On the national network Mr. Network prefers a compatible exit
            // (XHTTP/CDN/relay) whenever at least one of them answered. Only
            // configs whose real data-flow test passed are eligible as "alive".
            val compatibleAlive = if (filteredNow) {
                alive.filter { ServerListOps.isNationalCompatible(it.link) }
            } else emptyList()
            val best = (compatibleAlive.ifEmpty { alive }).minByOrNull { it.pingMs ?: Int.MAX_VALUE }
            if (best == null) {
                if (!wasConnected) {
                    connecting = false
                    VpnStatus.setConnecting(false)
                }
                showToast(
                    scope,
                    if (filteredNow) "هیچ مسیر سالمی پیدا نشد — بعداً دوباره تلاش کن"
                    else "هیچ سروری پاسخ نداد"
                )
            } else {
                selectedServerId = best.id
                syncActiveProfile()
                showToast(scope, "بهترین سرور: ${best.name}")
                connectAfterDisconnect(scope, best.link)
            }
        }
    }

    private fun connectVpn(link: String) {
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        val prepare = VpnService.prepare(this)
        if (prepare != null) {
            // کاربر قبلاً مجوز نداده → دیالوگ سیستم باز می‌شه
            pendingLink = link
            vpnPermissionLauncher.launch(prepare)
        } else {
            startVpnService(link)
        }
    }

    private fun startVpnService(link: String) {
        val i = Intent(this, SchnellVpnService::class.java).apply {
            action = SchnellVpnService.ACTION_CONNECT
            putExtra(SchnellVpnService.EXTRA_LINK, link)
        }
        ContextCompat.startForegroundService(this, i)
        // نکته: connected اینجا true نمی‌شه — LaunchedEffect sync از VpnStatus.isConnected می‌خونه
    }

    private fun stopVpn() {
        val i = Intent(this, SchnellVpnService::class.java).apply {
            action = SchnellVpnService.ACTION_DISCONNECT
        }
        startService(i)
        connecting = false
        VpnStatus.setConnecting(false)
        // connected رو دستی false نمی‌کنیم — sync loop از VpnStatus می‌خونه
    }
}

// ==================== Login ====================
@Composable
fun LoginScreen(
    colors: AppColors,
    subLink: String,
    loading: Boolean,
    glass: Boolean,
    isDark: Boolean,
    onSubLinkChange: (String) -> Unit,
    onImport: () -> Unit,
    onScanQr: () -> Unit,
    onBuy: () -> Unit
) {
    val context = LocalContext.current
    val playBuild = PlayUpdateBridge.isPlay()
    val appear = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        appear.animateTo(1f, animationSpec = tween(650, easing = FastOutSlowInEasing))
    }
    val p = appear.value
    val pulseValue = 1f

    GlassBackground(isDark = isDark, enabled = glass) {
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 22.dp, vertical = 28.dp)
            .graphicsLayer {
                alpha = p
                translationY = (1f - p) * 50f
            },
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        // لوگوی واقعی اپ (به‌جای مربع خالی) با ضربان ملایم
        Box(
            Modifier
                .size(112.dp)
                .graphicsLayer { scaleX = pulseValue; scaleY = pulseValue }
                .panel(colors, glass, isDark, RoundedCornerShape(30.dp), solid = colors.surface)
                .padding(14.dp),
            contentAlignment = Alignment.Center
        ) {
            Image(
                painter = painterResource(R.mipmap.ic_launcher),
                contentDescription = "SchnellVPN",
                modifier = Modifier.fillMaxSize().clip(RoundedCornerShape(22.dp))
            )
        }

        Spacer(Modifier.height(18.dp))
        Text("SchnellVPN", color = colors.text, fontSize = 30.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(6.dp))
        Text("سرعت را حس کن، امن بمان.", color = colors.textDim, fontSize = 13.5.sp, textAlign = TextAlign.Center)
        Spacer(Modifier.height(26.dp))

        // کارت شیشه‌ای ورود
        Column(
            Modifier
                .fillMaxWidth()
                .panel(colors, glass, isDark, RoundedCornerShape(24.dp), solid = colors.surface)
                .padding(16.dp)
        ) {
            Text("شروع", color = colors.text, fontSize = 16.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(10.dp))
            BasicField(colors, subLink, onSubLinkChange, "لینک اشتراک یا لینک کانفیگ را وارد کن")
            Spacer(Modifier.height(8.dp))
            Text(
                "هم Subscription و هم لینک مستقیم (vless / vmess / trojan / ss) پشتیبانی می‌شود.",
                color = colors.textDim, fontSize = 10.5.sp
            )
            Spacer(Modifier.height(12.dp))
            PrimaryButton(colors, if (loading) "در حال دریافت سرورها…" else "وارد کردن لینک", onClick = { if (!loading) onImport() })
            Spacer(Modifier.height(12.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f).height(1.dp).background(colors.border))
                Text("  یا  ", color = colors.textDim, fontSize = 10.5.sp)
                Box(Modifier.weight(1f).height(1.dp).background(colors.border))
            }
            Spacer(Modifier.height(12.dp))
            GhostButton(colors, "اسکن QR Code", onClick = onScanQr)
            // Store builds hide in-app purchase entry points: selling digital
            // subscriptions through an external checkout is against store policy.
            if (!playBuild) {
                Spacer(Modifier.height(12.dp))
                PrimaryButton(colors, "💳 خرید اشتراک", onClick = onBuy)
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.Center
                ) {
                    Text("مشکل در پرداخت؟ ", color = colors.textDim, fontSize = 11.sp)
                    Text(
                        "🤖 پشتیبانی تلگرام",
                        color = colors.accent,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.clickable {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(BOT_URL)))
                        }
                    )
                }
            }
        }

        Spacer(Modifier.height(18.dp))
        Row {
            Text("کانفیگ نداری؟ ", color = colors.textDim, fontSize = 12.5.sp)
            Text(
                "از ادمین کانال دریافت کن",
                color = colors.accent,
                fontSize = 12.5.sp,
                fontWeight = FontWeight.Bold,
                modifier = Modifier.clickable {
                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(CHANNEL_URL))
                    context.startActivity(intent)
                }
            )
        }
        Spacer(Modifier.height(6.dp))
        Row {
            Text("یا مستقیم به ", color = colors.textDim, fontSize = 12.5.sp)
            Text(
                "@SchnellVPN_Support_bot",
                color = colors.accent,
                fontSize = 12.5.sp,
                fontWeight = FontWeight.Bold,
                modifier = Modifier.clickable {
                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(BOT_URL))
                    context.startActivity(intent)
                }
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "نسخه ${UpdateManager.currentVersion(context)}",
            color = colors.textDim, fontSize = 10.sp
        )
    }
    }
}

// ==================== Home ====================
@Composable
fun HomeScreen(
    colors: AppColors,
    servers: List<VpnServer>,
    selectedId: Int,
    connected: Boolean,
    connecting: Boolean,
    durationSec: Int,
    dataMB: Float,
    glass: Boolean,
    isDark: Boolean,
    mrNetwork: Boolean,
    clearInternet: Boolean = false,
    nationalNetwork: Boolean = false,
    profiles: List<ServerProfile>,
    activeProfileId: Int,
    onSwitchProfile: (Int) -> Unit,
    onToggleConnect: () -> Unit,
    onOpenServers: () -> Unit,
    onOpenSettings: () -> Unit,
    onAddLink: () -> Unit = onOpenServers,
    onMrNetwork: () -> Unit
) {
    val ctx = LocalContext.current
    val playBuild = PlayUpdateBridge.isPlay()
    val activeProfile = profiles.find { it.id == activeProfileId }
    val server = servers.find { it.id == selectedId }
    val dataFlowing = VpnStatus.dataFlowing.value
    val tunnelLatency = VpnStatus.tunnelLatencyMs.value
    val ping = if (connected && tunnelLatency > 0) tunnelLatency else (server?.pingMs ?: 0)

    GlassBackground(isDark = isDark, enabled = glass) {
        Column(Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 10.dp)) {
            // Minimal top bar like Happ: gear on the leading side, "+" on the trailing side.
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                    IconAction(colors, Icons.Filled.Settings, "تنظیمات", tint = colors.text) { onOpenSettings() }
                }
                Text("SchnellVPN", color = colors.text, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
                    // نماد «آقای شبکه» — دستیار هوشمند: بهترین سرور + سوئیچ خودکار
                    Box(
                        Modifier
                            .size(38.dp)
                            .clip(CircleShape)
                            .background(if (mrNetwork) colors.accent.copy(alpha = 0.12f) else Color.Transparent)
                            .clickable(onClick = onMrNetwork),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("🧑‍💻", fontSize = 17.sp)
                    }
                    if (!playBuild) {
                        IconAction(colors, Icons.Filled.CreditCard, "خرید اشتراک", tint = colors.textDim) {
                            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(CHECKOUT_URL)))
                        }
                    }
                    IconAction(colors, Icons.Filled.Add, "افزودن اشتراک یا لینک", tint = colors.text) { onAddLink() }
                }
            }

            if (profiles.size > 1) {
                Spacer(Modifier.height(4.dp))
                ProfileChips(colors, profiles, activeProfileId, onSwitchProfile)
            }

            // Hero: large centered circular power control.
            Column(
                Modifier.fillMaxWidth().weight(0.9f),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.Center
            ) {
                ConnectGauge(
                    colors = colors,
                    connected = connected,
                    connecting = connecting,
                    pingMs = ping,
                    dataFlowing = dataFlowing,
                    glass = glass,
                    isDark = isDark,
                    onClick = onToggleConnect
                )
                Spacer(Modifier.height(8.dp))
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.Center) {
                    Box(
                        Modifier.size(7.dp).clip(CircleShape).background(
                            when {
                                connecting -> colors.accent
                                connected -> colors.success
                                else -> colors.accent.copy(alpha = 0.7f)
                            }
                        )
                    )
                    Spacer(Modifier.width(6.dp))
                    val killSwitchOn = VpnStatus.killSwitchActive.value
                    Text(
                        when {
                            connecting && killSwitchOn -> "تریدر: اتصال مجدد… (اینترنت مسدود است)"
                            connecting -> "در حال اتصال…"
                            connected -> "متصل" + (server?.name?.let { " به $it" } ?: "")
                            killSwitchOn -> "تریدر: اینترنت موقتاً مسدود است"
                            else -> "آماده"
                        },
                        color = if (killSwitchOn && !connected) colors.danger else colors.textDim,
                        fontSize = 12.sp
                    )
                }
                if (clearInternet) {
                    Spacer(Modifier.height(4.dp))
                    Text(
                        if (VpnStatus.killSwitchActive.value && !connected)
                            "🛡 تریدر — محافظت فعال (بدون نشت IP)"
                        else "تریدر",
                        color = colors.accent, fontSize = 10.5.sp, fontWeight = FontWeight.Bold
                    )
                }
                if (nationalNetwork && mrNetwork) {
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "🌐 شبکهٔ ملی — آقای شبکه کانفیگ‌های سازگار (XHTTP/CDN/رله) را ترجیح می‌دهد",
                        color = colors.textDim, fontSize = 10.sp, textAlign = TextAlign.Center
                    )
                }
            }

            // Bottom rounded sheet: subscription header, usage stats and server rows.
            Column(
                Modifier
                    .fillMaxWidth()
                    .weight(1.15f)
                    .panel(colors, glass, isDark, RoundedCornerShape(28.dp), solid = colors.surface)
                    .padding(horizontal = 16.dp, vertical = 14.dp)
            ) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            activeProfile?.name ?: "اشتراک من",
                            color = colors.text, fontSize = 16.sp, fontWeight = FontWeight.Bold,
                            maxLines = 1, overflow = TextOverflow.Ellipsis
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            "${servers.size} سرور · ${if (connected) "متصل" else "آماده"}",
                            color = colors.textDim, fontSize = 11.sp
                        )
                    }
                    IconAction(colors, Icons.Filled.Refresh, "مدیریت سرورها", tint = colors.textDim) { onOpenServers() }
                    if (!playBuild) {
                        Box(
                            Modifier
                                .clip(RoundedCornerShape(12.dp))
                                .background(colors.accent.copy(alpha = 0.18f))
                                .border(1.dp, colors.accent.copy(alpha = 0.5f), RoundedCornerShape(12.dp))
                                .clickable { ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(CHECKOUT_URL))) }
                                .padding(horizontal = 10.dp, vertical = 6.dp)
                        ) {
                            Text("خرید", color = colors.text, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                        }
                    }
                }

                Spacer(Modifier.height(10.dp))
                Box(Modifier.fillMaxWidth().height(1.dp).background(colors.border.copy(alpha = 0.6f)))
                Spacer(Modifier.height(10.dp))

                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("مدت اتصال", color = colors.textDim, fontSize = 10.5.sp)
                        Spacer(Modifier.height(2.dp))
                        Text(fmtTime(durationSec), color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                    }
                    Column(Modifier.weight(1f)) {
                        Text("حجم مصرفی", color = colors.textDim, fontSize = 10.5.sp)
                        Spacer(Modifier.height(2.dp))
                        val usageText = when {
                            dataMB <= 0f -> "0.0 MB"
                            dataMB < 1f -> formatBytes((dataMB * 1024f * 1024f).toLong().coerceAtLeast(1L))
                            else -> "${"%.1f".format(dataMB)} MB"
                        }
                        Text(usageText, color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
                    }
                    Column(horizontalAlignment = Alignment.End) {
                        Text("تأخیر", color = colors.textDim, fontSize = 10.5.sp)
                        Spacer(Modifier.height(2.dp))
                        Text(
                            when {
                                connecting -> "…"
                                ping > 0 -> "$ping ms"
                                else -> "—"
                            },
                            color = when {
                                ping in 1..249 -> colors.success
                                ping >= 250 -> colors.danger
                                else -> colors.textDim
                            },
                            fontSize = 15.sp, fontWeight = FontWeight.Bold
                        )
                    }
                }

                Spacer(Modifier.height(10.dp))
                Box(Modifier.fillMaxWidth().height(1.dp).background(colors.border.copy(alpha = 0.6f)))
                Spacer(Modifier.height(6.dp))

                if (servers.isEmpty()) {
                    Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                        Text(
                            "هنوز سروری نداری — با دکمه‌ی + یک اشتراک یا لینک اضافه کن.",
                            color = colors.textDim, fontSize = 12.sp, textAlign = TextAlign.Center
                        )
                    }
                } else {
                    LazyColumn(Modifier.fillMaxWidth().weight(1f)) {
                        items(servers, key = { it.id }) { item ->
                            HomeServerRow(
                                colors = colors,
                                server = item,
                                selected = item.id == selectedId,
                                liveLatencyMs = if (connected && item.id == selectedId) tunnelLatency else 0,
                                onClick = onOpenServers
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun HomeServerRow(
    colors: AppColors,
    server: VpnServer,
    selected: Boolean,
    liveLatencyMs: Int,
    onClick: () -> Unit
) {
    val rawPing = if (liveLatencyMs > 0) liveLatencyMs else server.pingMs
    val ping = if (rawPing != null && rawPing > 4000) null else rawPing
    val pingColor = when {
        ping == null -> colors.textDim
        ping < 250 -> colors.success
        else -> colors.danger
    }
    val tint = protocolColor(server.protocolLabel, colors)
    Row(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 2.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) colors.accent.copy(alpha = 0.16f) else Color.Transparent)
            .clickable { onClick() }
            .padding(horizontal = 6.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            Modifier.size(38.dp).clip(RoundedCornerShape(12.dp)).background(tint.copy(alpha = 0.24f)),
            contentAlignment = Alignment.Center
        ) {
            val flag = server.flag
            if (flag.isNotBlank()) {
                Text(flag, fontSize = 18.sp)
            } else {
                Text(
                    protocolShort(server.protocolLabel), color = colors.text,
                    fontSize = 8.5.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center
                )
            }
        }
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(
                server.name, color = colors.text, fontSize = 13.5.sp, fontWeight = FontWeight.Bold,
                maxLines = 1, overflow = TextOverflow.Ellipsis
            )
            Spacer(Modifier.height(2.dp))
            Text(
                server.protocolLabel, color = colors.textDim, fontSize = 10.5.sp,
                maxLines = 1, overflow = TextOverflow.Ellipsis
            )
        }
        Text(
            when {
                ServerListOps.isInfoLink(server.link) -> "اطلاعات"
                liveLatencyMs > 0 -> "$liveLatencyMs ms"
                ping == null -> "—"
                else -> "$ping ms"
            },
            color = pingColor, fontSize = 11.sp, fontWeight = FontWeight.Bold
        )
        Spacer(Modifier.width(4.dp))
        Icon(Icons.Filled.KeyboardArrowRight, contentDescription = null, tint = colors.textDim, modifier = Modifier.size(20.dp))
    }
}

@Composable
fun StatBox(
    colors: AppColors,
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    glass: Boolean = false,
    isDark: Boolean = true
) {
    Column(
        modifier
            .panel(colors, glass, isDark, RoundedCornerShape(16.dp))
            .padding(13.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(label, color = colors.textDim, fontSize = 11.sp)
        Spacer(Modifier.height(5.dp))
        Text(value, color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
    }
}

fun fmtTime(sec: Int): String {
    val h = sec / 3600; val m = (sec % 3600) / 60; val s = sec % 60
    return "%02d:%02d:%02d".format(h, m, s)
}

// ---- دکمه‌ی دایره‌ای بزرگ اتصال به سبک Happ ----
@Composable
fun ConnectGauge(
    colors: AppColors,
    connected: Boolean,
    connecting: Boolean,
    pingMs: Int,
    dataFlowing: Boolean,
    glass: Boolean,
    isDark: Boolean,
    onClick: () -> Unit
) {
    // Anیمیشن‌های لحظه‌ای: چرخش قوس فقط هنگام اتصال و نبض کوتاه فقط هنگام قطع؛
    // در حالت بیکار هیچ ترنزیشن و بازنگاری دائمی نداریم (~0% CPU).
    val spin = remember { Animatable(0f) }
    val pulse = remember { Animatable(0.85f) }
    val spinAngle by spin.asState()
    val pulseValue by pulse.asState()

    // لحظه‌ی اتصال: قوس ۳۶۰ درجه به‌صورت پیوسته می‌چرخد (فقط وقتی connecting=true فعال است).
    LaunchedEffect(connecting) {
        if (connecting) {
            spin.animateTo(
                targetValue = 360f,
                animationSpec = infiniteRepeatable(
                    animation = tween(1100, 0, LinearEasing),
                    repeatMode = RepeatMode.Restart
                )
            )
        } else {
            spin.snapTo(0f)
        }
    }

    // لحظه‌ی قطع: یک نبض کوتاه «ریلکس» می‌کند و سپس کاملاً بیکار می‌شود.
    // فقط وقتی واقعاً از حالت متصل به گسسته تغییر کنیم اجرا می‌شود (نه هنگام بار اولیه).
    val wasConnected = remember { mutableStateOf(connected) }
    LaunchedEffect(connected) {
        if (!connected && wasConnected.value) {
            pulse.animateTo(0.4f, tween(220, easing = FastOutSlowInEasing))
            delay(120)
            pulse.animateTo(0.85f, tween(380, easing = FastOutSlowInEasing))
        }
        wasConnected.value = connected
    }

    val ringStart = when {
        connected -> Color(0xFF4ADE9F)
        connecting -> Color(0xFFFCD34D)
        else -> Color(0xFF807EFF)
    }
    val ringEnd = when {
        connected -> Color(0xFF22B8A6)
        connecting -> Color(0xFFD98A0B)
        else -> Color(0xFF4F4FD8)
    }
    val discTop = when {
        connected -> Color(0xFF1D4A46)
        connecting -> Color(0xFF473617)
        else -> Color(0xFF34347E)
    }
    val discBottom = when {
        connected -> Color(0xFF182C52)
        connecting -> Color(0xFF2A2350)
        else -> Color(0xFF22225A)
    }
    val glow = if (connected) colors.success else if (connecting) Color(0xFFFCD34D) else colors.accent

    Box(
        Modifier.size(190.dp).clip(CircleShape).clickable(onClick = onClick),
        contentAlignment = Alignment.Center
    ) {
        Canvas(Modifier.fillMaxSize()) {
            val center = Offset(size.width / 2f, size.height / 2f)
            val minSide = size.minDimension
            val outer = minSide * 0.485f
            // Soft halo around the ring.
            drawCircle(
                brush = Brush.radialGradient(
                    colors = listOf(
                        glow.copy(alpha = 0.30f * pulseValue),
                        glow.copy(alpha = 0.10f),
                        Color.Transparent
                    ),
                    center = center,
                    radius = minSide * 0.52f
                ),
                radius = minSide * 0.52f,
                center = center
            )
            // Thin decorative outer ring.
            drawCircle(
                color = Color.White.copy(alpha = if (isDark) 0.14f else 0.65f),
                radius = outer,
                center = center,
                style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1.2.dp.toPx())
            )
            // Animated sweep arc while connecting.
            if (connecting) {
                rotate(degrees = spinAngle, pivot = center) {
                    drawArc(
                        color = ringStart,
                        startAngle = 0f,
                        sweepAngle = 70f,
                        useCenter = false,
                        topLeft = Offset(center.x - outer, center.y - outer),
                        size = androidx.compose.ui.geometry.Size(outer * 2f, outer * 2f),
                        style = androidx.compose.ui.graphics.drawscope.Stroke(
                            width = 2.5.dp.toPx(), cap = StrokeCap.Round
                        )
                    )
                }
            }
            // Thick gradient ring.
            val ringRadius = minSide * 0.405f
            drawCircle(
                brush = Brush.linearGradient(
                    colors = listOf(ringStart, ringEnd),
                    start = Offset(center.x - ringRadius, center.y - ringRadius),
                    end = Offset(center.x + ringRadius, center.y + ringRadius)
                ),
                radius = ringRadius,
                center = center,
                style = androidx.compose.ui.graphics.drawscope.Stroke(width = minSide * 0.09f)
            )
            // Inner disc.
            val discRadius = minSide * 0.315f
            drawCircle(
                brush = Brush.verticalGradient(
                    colors = listOf(discTop, discBottom),
                    startY = center.y - discRadius,
                    endY = center.y + discRadius
                ),
                radius = discRadius,
                center = center
            )
            // Power glyph: open arc + vertical stroke.
            val glyph = Color(0xFFEDEDFF)
            val rArc = minSide * 0.155f
            drawArc(
                color = glyph,
                startAngle = 120f,
                sweepAngle = 300f,
                useCenter = false,
                topLeft = Offset(center.x - rArc, center.y - rArc + minSide * 0.015f),
                size = androidx.compose.ui.geometry.Size(rArc * 2f, rArc * 2f),
                style = androidx.compose.ui.graphics.drawscope.Stroke(
                    width = minSide * 0.042f, cap = StrokeCap.Round
                )
            )
            drawLine(
                color = glyph,
                start = Offset(center.x, center.y - minSide * 0.185f),
                end = Offset(center.x, center.y - minSide * 0.015f),
                strokeWidth = minSide * 0.042f,
                cap = StrokeCap.Round
            )
        }
    }
}

// ==================== Servers ====================
@Composable
fun ServersScreen(
    colors: AppColors,
    glass: Boolean,
    isDark: Boolean,
    profiles: List<ServerProfile>,
    activeProfileId: Int,
    selectedId: Int,
    refreshing: Boolean,
    refreshingProfileId: Int,
    mrNetwork: Boolean,
    collapsedProfileIds: List<Int>,
    onToggleProfile: (Int) -> Unit,
    onSwitchProfile: (Int) -> Unit,
    onShareProfile: (Int) -> Unit,
    onShareServer: (VpnServer) -> Unit,
    onDeleteServer: (Int, Int) -> Unit,
    onRefresh: () -> Unit,
    onRefreshProfile: (Int) -> Unit,
    onSelect: (Int, Int) -> Unit,
    onTestPings: () -> Unit,
    onMrNetwork: () -> Unit,
    onEditServer: (VpnServer) -> Unit,
    onImport: () -> Unit,
    onScanQr: () -> Unit
) {
    val total = profiles.sumOf { it.servers.size }
    val liveConnected = VpnStatus.isConnected.value
    val liveLatency = VpnStatus.tunnelLatencyMs.value

    GlassBackground(isDark = isDark, enabled = glass) {
        Column(Modifier.fillMaxSize().padding(horizontal = 18.dp, vertical = 10.dp)) {
            // Minimal top bar like the Happ main screen.
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                    // نماد «آقای شبکه» — همان رفتار قدیمی «اتصال هوشمند» (بهترین سرور + سوئیچ خودکار)
                    Box(
                        Modifier
                            .size(38.dp)
                            .clip(CircleShape)
                            .background(if (mrNetwork) colors.accent.copy(alpha = 0.12f) else Color.Transparent)
                            .clickable(onClick = { onMrNetwork() }),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("🧑‍💻", fontSize = 17.sp)
                    }
                }
                Text("سرورها", color = colors.text, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Row(Modifier.weight(1f), horizontalArrangement = Arrangement.End, verticalAlignment = Alignment.CenterVertically) {
                    IconAction(colors, Icons.Filled.QrCodeScanner, "اسکن QR") { onScanQr() }
                    IconAction(colors, Icons.Filled.Add, "افزودن کانفیگ", tint = colors.text) { onImport() }
                    IconAction(
                        colors,
                        Icons.Filled.Refresh,
                        "بروزرسانی اشتراک",
                        tint = if (refreshing) colors.accent else colors.textDim
                    ) { if (!refreshing) onRefresh() }
                }
            }
            Spacer(Modifier.height(2.dp))
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    if (profiles.size > 1) "$total کانفیگ در ${profiles.size} پروفایل" else "$total کانفیگ",
                    color = colors.textDim, fontSize = 11.5.sp
                )
                Spacer(Modifier.weight(1f))
                Text(
                    if (refreshing) "در حال بروزرسانی…" else "تست پینگ همه",
                    color = colors.accent, fontSize = 11.5.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.clickable { if (!refreshing) onTestPings() }
                )
            }
            Spacer(Modifier.height(8.dp))

            Column(
                Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .panel(colors, glass, isDark, RoundedCornerShape(26.dp), solid = colors.surface)
                    .padding(horizontal = 12.dp, vertical = 10.dp)
            ) {
                LazyColumn(Modifier.fillMaxWidth().weight(1f)) {
                    profiles.forEach { profile ->
                        val collapsed = profile.id in collapsedProfileIds
                        item(key = "profile-${profile.id}") {
                            ProfileGroupHeader(
                                colors = colors,
                                glass = glass,
                                isDark = isDark,
                                profile = profile,
                                active = profile.id == activeProfileId,
                                expanded = !collapsed,
                                refreshing = refreshing && refreshingProfileId == profile.id,
                                refreshBusy = refreshing,
                                onToggle = { onToggleProfile(profile.id) },
                                onSwitch = { onSwitchProfile(profile.id) },
                                onRefresh = { onRefreshProfile(profile.id) },
                                onShare = { onShareProfile(profile.id) }
                            )
                        }
                        if (!collapsed) {
                            items(profile.servers, key = { "${profile.id}-${it.id}" }) { server ->
                                ServerCard(
                                    colors = colors,
                                    glass = glass,
                                    isDark = isDark,
                                    server = server,
                                    selected = profile.id == activeProfileId && server.id == selectedId,
                                    liveLatencyMs = if (liveConnected && profile.id == activeProfileId && server.id == selectedId) liveLatency else 0,
                                    onClick = { onSelect(profile.id, server.id) },
                                    onShare = { onShareServer(server) },
                                    onEdit = { onEditServer(server) },
                                    onDelete = { onDeleteServer(profile.id, server.id) }
                                )
                            }
                        }
                        item(key = "gap-${profile.id}") { Spacer(Modifier.height(4.dp)) }
                    }
                }
            }
        }
    }
}

@Composable
fun IconAction(
    colors: AppColors,
    icon: ImageVector,
    contentDescription: String,
    tint: Color = colors.textDim,
    onClick: () -> Unit
) {
    Box(
        Modifier.size(38.dp).clip(CircleShape).clickable(onClick = onClick),
        contentAlignment = Alignment.Center
    ) {
        Icon(icon, contentDescription = contentDescription, tint = tint, modifier = Modifier.size(22.dp))
    }
}

@Composable
fun ProfileGroupHeader(
    colors: AppColors,
    glass: Boolean,
    isDark: Boolean,
    profile: ServerProfile,
    active: Boolean,
    expanded: Boolean,
    refreshing: Boolean,
    refreshBusy: Boolean,
    onToggle: () -> Unit,
    onSwitch: () -> Unit,
    onRefresh: () -> Unit,
    onShare: () -> Unit
) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(top = 4.dp, bottom = 2.dp)
            .clip(RoundedCornerShape(14.dp))
            .clickable { onSwitch() }
            .padding(horizontal = 8.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Icon(
            if (expanded) Icons.Filled.KeyboardArrowDown else Icons.Filled.KeyboardArrowRight,
            contentDescription = if (expanded) "بستن سرورهای این پروفایل" else "باز کردن سرورهای این پروفایل",
            tint = if (active) colors.accent else colors.textDim,
            modifier = Modifier.size(20.dp).clickable { onToggle() }
        )
        Spacer(Modifier.width(4.dp))
        Column(Modifier.weight(1f)) {
            Text(
                profile.name + (if (active) "  ✓" else ""),
                color = if (active) colors.accent else colors.text,
                fontSize = 12.sp, fontWeight = FontWeight.Bold,
                maxLines = 1, overflow = TextOverflow.Ellipsis
            )
            Text("${profile.servers.size} سرور", color = colors.textDim, fontSize = 10.sp)
        }
        IconAction(
            colors,
            Icons.Filled.Refresh,
            "بروزرسانی این پروفایل",
            tint = if (refreshing) colors.accent else colors.textDim
        ) { if (!refreshBusy) onRefresh() }
        IconAction(colors, Icons.Filled.Share, "اشتراک‌گذاری پروفایل", tint = colors.textDim) { onShare() }
    }
}

@Composable
fun ServerCard(
    colors: AppColors,
    glass: Boolean,
    isDark: Boolean,
    server: VpnServer,
    selected: Boolean,
    liveLatencyMs: Int = 0,
    onClick: () -> Unit,
    onShare: () -> Unit,
    onEdit: () -> Unit,
    onDelete: () -> Unit
) {
    val live = liveLatencyMs > 0
    val rawPing = if (live) liveLatencyMs else server.pingMs
    val host = hostOf(server)
    val isLocal = !live && (host == "127.0.0.1" || host.equals("localhost", true) || host == "::1")
    val ping = if (rawPing != null && rawPing > 4000) null else rawPing
    val pingColor = when {
        isLocal -> colors.accent
        ping == null -> colors.textDim
        ping < 250 -> colors.success
        else -> colors.danger
    }
    val tint = protocolColor(server.protocolLabel, colors)

    Column(
        Modifier
            .fillMaxWidth()
            .padding(vertical = 1.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) colors.accent.copy(alpha = 0.16f) else Color.Transparent)
            .clickable { onClick() }
            .padding(horizontal = 6.dp, vertical = 8.dp)
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier.size(38.dp).clip(RoundedCornerShape(12.dp)).background(tint.copy(alpha = 0.24f)),
                contentAlignment = Alignment.Center
            ) {
                val flag = server.flag
                if (flag.isNotBlank()) {
                    Text(flag, fontSize = 18.sp)
                } else {
                    Text(
                        protocolShort(server.protocolLabel), color = colors.text,
                        fontSize = 8.5.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.Center
                    )
                }
            }
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    server.name, color = colors.text, fontSize = 13.5.sp, fontWeight = FontWeight.Bold,
                    maxLines = 1, overflow = TextOverflow.Ellipsis
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    "${protocolShort(server.protocolLabel)} · $host",
                    color = colors.textDim, fontSize = 10.5.sp,
                    maxLines = 1, overflow = TextOverflow.Ellipsis
                )
            }
            Text(
                when {
                    ServerListOps.isInfoLink(server.link) -> "اطلاعات"
                    live -> "$liveLatencyMs ms"
                    isLocal -> "Local"
                    ping == null -> "—"
                    else -> "$ping ms"
                },
                color = pingColor, fontSize = 11.sp, fontWeight = FontWeight.Bold
            )
            Spacer(Modifier.width(2.dp))
            Icon(
                Icons.Filled.KeyboardArrowRight, contentDescription = null,
                tint = colors.textDim, modifier = Modifier.size(20.dp)
            )
        }
        if (selected) {
            Spacer(Modifier.height(2.dp))
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconAction(colors, Icons.Filled.Share, "اشتراک‌گذاری", tint = colors.textDim) { onShare() }
                IconAction(colors, Icons.Filled.Edit, "ویرایش سرور", tint = colors.textDim) { onEdit() }
                IconAction(colors, Icons.Filled.Delete, "حذف", tint = colors.danger) { onDelete() }
            }
        }
    }
}

fun protocolColor(label: String, colors: AppColors): Color = when {
    label.contains("Hysteria", true) -> Color(0xFFFF9F43)
    label.contains("XHTTP", true) || label.contains("CDN", true) -> Color(0xFF22D3EE)
    label.contains("Reality", true) -> colors.success
    label.startsWith("VLESS", true) -> colors.accent
    label.startsWith("VMess", true) -> Color(0xFF4F8EF7)
    label.startsWith("Trojan", true) -> colors.danger
    label.startsWith("Shadowsocks", true) || label.startsWith("SS", true) -> Color(0xFF8B7CF6)
    else -> colors.textDim
}

fun protocolShort(label: String): String = when {
    label.contains("Hysteria", true) -> "HY2"
    label.contains("XHTTP", true) || label.contains("CDN", true) -> "XHTTP"
    label.contains("Reality", true) -> "REALITY"
    label.startsWith("VLESS", true) -> "VLESS"
    label.startsWith("VMess", true) -> "VMESS"
    label.startsWith("Trojan", true) -> "TROJAN"
    label.startsWith("Shadowsocks", true) || label.startsWith("SS", true) -> "SS"
    else -> label.take(7).uppercase()
}

fun hostOf(server: VpnServer): String {
    val host = XrayConfigBuilder.endpointOf(server.link)?.first
    return if (host.isNullOrBlank()) server.name else host
}

@Composable
fun ConnectBar(
    colors: AppColors,
    glass: Boolean,
    isDark: Boolean,
    serverName: String?,
    connected: Boolean,
    connecting: Boolean,
    onPing: () -> Unit,
    onToggle: () -> Unit
) {
    Row(
        Modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp)
            .panel(colors, glass, isDark, RoundedCornerShape(22.dp), solid = colors.surface)
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            Modifier.size(8.dp).clip(CircleShape).background(
                when {
                    connecting -> colors.accent
                    connected -> colors.success
                    else -> colors.textDim.copy(alpha = 0.6f)
                }
            )
        )
        Spacer(Modifier.width(10.dp))
        Column(Modifier.weight(1f)) {
            Text(
                when {
                    connecting -> "در حال اتصال…"
                    connected -> "متصل"
                    else -> "وصل نیست"
                },
                color = when {
                    connecting -> colors.accent
                    connected -> colors.success
                    else -> colors.textDim
                },
                fontSize = 12.sp, fontWeight = FontWeight.Bold
            )
            Spacer(Modifier.height(1.dp))
            Text(
                serverName ?: "سروری انتخاب نشده",
                color = colors.text, fontSize = 11.sp,
                maxLines = 1, overflow = TextOverflow.Ellipsis
            )
        }
        IconAction(colors, Icons.Filled.Refresh, "پینگ مجدد", tint = colors.textDim) { onPing() }
        Spacer(Modifier.width(4.dp))
        Box(
            Modifier
                .clip(RoundedCornerShape(16.dp))
                .background(if (connected || connecting) colors.danger else colors.accent)
                .clickable { onToggle() }
                .padding(horizontal = 22.dp, vertical = 10.dp)
        ) {
            Text(
                if (connected || connecting) "قطع" else "اتصال",
                color = Color.White,
                fontSize = 13.sp, fontWeight = FontWeight.Bold
            )
        }
    }
}

// ==================== Settings ====================
@Composable
private fun SettingsSectionLabel(colors: AppColors, text: String) {
    Text(
        text,
        color = colors.textDim,
        fontSize = 11.sp,
        fontWeight = FontWeight.Bold,
        modifier = Modifier.padding(start = 6.dp, top = 16.dp, bottom = 6.dp)
    )
}

@Composable
private fun SettingsGroup(colors: AppColors, content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(colors.surface)
            .border(1.dp, colors.border.copy(alpha = 0.7f), RoundedCornerShape(20.dp)),
        content = content
    )
}

@Composable
private fun SettingsDivider(colors: AppColors) {
    Box(
        Modifier
            .fillMaxWidth()
            .padding(start = 14.dp, end = 14.dp)
            .height(1.dp)
            .background(colors.border.copy(alpha = 0.45f))
    )
}

@Composable
fun SettingsScreen(
    colors: AppColors,
    isDark: Boolean,
    onToggleDark: () -> Unit,
    glass: Boolean,
    onToggleGlass: () -> Unit,
    autoConnect: Boolean,
    onToggleAutoConnect: () -> Unit,
    smartProtocol: Boolean,
    onToggleSmartProtocol: () -> Unit,
    speedOptimize: Boolean,
    onToggleSpeedOptimize: () -> Unit,
    speedTesting: Boolean,
    speedResult: String?,
    onSpeedTest: () -> Unit,
    mrNetwork: Boolean,
    onToggleMrNetwork: () -> Unit,
    clearInternet: Boolean,
    onToggleClearInternet: () -> Unit,
    tuningProtocol: Boolean,
    onRunProtocolTune: () -> Unit,
    onProbeUdpTunnel: () -> Unit,
    disconnectOnLock: Boolean,
    onToggleDisconnectOnLock: () -> Unit,
    hotspotShare: Boolean,
    onToggleHotspotShare: () -> Unit,
    onShowHotspotInfo: () -> Unit,
    onShareProfile: (Int) -> Unit,
    updateState: UpdateUiState,
    onUpdateClick: () -> Unit,
    language: AppLanguage,
    onLanguageChange: (AppLanguage) -> Unit,
    profiles: List<ServerProfile>,
    activeProfileId: Int,
    onSwitchProfile: (Int) -> Unit,
    onDeleteProfile: (Int) -> Unit,
    onLogout: () -> Unit,
    nationalMode: Boolean = false,
    onToggleNationalMode: () -> Unit = {},
    nationalNetwork: Boolean = false,
    onOpenDebug: () -> Unit
) {
    val context = LocalContext.current
    var showLanguageDialog by remember { mutableStateOf(false) }
    GlassBackground(isDark = isDark, enabled = glass) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 10.dp)) {
            // Minimal top bar like Happ settings.
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text("تنظیمات", color = colors.text, fontSize = 17.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.weight(1f))
                Text(
                    "v${UpdateManager.currentVersion(context)}",
                    color = colors.textDim, fontSize = 11.sp,
                    modifier = Modifier
                        .border(1.dp, colors.border, RoundedCornerShape(8.dp))
                        .padding(horizontal = 7.dp, vertical = 2.dp)
                )
            }

            SettingsSectionLabel(colors, "عمومی")
            SettingsGroup(colors) {
                SettingRow(colors, "حالت تاریک", "رابط کاربری با نور کم", isDark, onToggleDark)
                SettingsDivider(colors)
                SettingRow(colors, "تم شیشه‌ای", "ظاهر شیشه‌ای در همه‌ی صفحه‌ها", glass, onToggleGlass)
                SettingsDivider(colors)
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable { showLanguageDialog = true }
                        .padding(horizontal = 14.dp, vertical = 13.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Column(Modifier.weight(1f)) {
                        Text("زبان / Language", color = colors.text, fontSize = 13.5.sp)
                        Spacer(Modifier.height(2.dp))
                        Text("App language", color = colors.textDim, fontSize = 11.sp)
                    }
                    Text(language.nativeName, color = colors.accent, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                }
            }
            if (showLanguageDialog) {
                LanguageDialog(
                    colors = colors,
                    current = language,
                    onSelect = onLanguageChange,
                    onDismiss = { showLanguageDialog = false }
                )
            }

            SettingsSectionLabel(colors, "اتصال")
            SettingsGroup(colors) {
                SettingRow(colors, "اتصال خودکار در بوت", "بعد از روشن شدن گوشی خودکار وصل شود", autoConnect, onToggleAutoConnect)
                SettingsDivider(colors)
                SettingRow(
                    colors,
                    "آقای شبکه (دستیار هوشمند اتوماتیک)",
                    "بهترین سرور را انتخاب و وصل می‌کند؛ در صورت قطعی خودکار سرور جایگزین می‌شود و با اعلان خبرت می‌کند",
                    mrNetwork,
                    onToggleMrNetwork
                )
                SettingsDivider(colors)
                SettingRow(
                    colors,
                    "تریدر",
                    "فقط به سرور انتخابی وصل می‌شود؛ اگر اتصال قطع شود اینترنت کل دستگاه را تا اتصال سالم مسدود نگه می‌دارد تا IP واقعی لو نرود",
                    clearInternet,
                    onToggleClearInternet
                )
                SettingsDivider(colors)
                SettingRow(
                    colors,
                    "نت ملی (دور زدن فیلترینگ با آقای شبکه)",
                    "برای اینترنت ملی/فیلترشده: آقای شبکه مسیر سالم را با آزمایش واقعی ترافیک سنگین پیدا می‌کند و کانفیگ‌های سازگار (XHTTP/CDN/رله) را در اولویت قرار می‌دهد",
                    nationalMode,
                    onToggleNationalMode
                )
                if (nationalNetwork || nationalMode) {
                    SettingsDivider(colors)
                    Column(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)) {
                        Text("🌐 شبکهٔ ملی شناسایی شد", color = colors.accent, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(2.dp))
                        Text(
                            "آقای شبکه اول یک مسیر سالم پیدا می‌کند و بعد کانفیگ را انتخاب می‌کند؛ کانفیگ‌های سازگار مثل XHTTP/CDN یا رله در اولویت‌اند و اتصال فقط با رسیدن واقعی به اینترنت آزاد تأیید می‌شود.",
                            color = colors.textDim, fontSize = 10.5.sp
                        )
                    }
                }
                SettingsDivider(colors)
                SettingRow(
                    colors,
                    "انتخاب هوشمند پروتکل",
                    "ترکیب‌های پروتکل (فانگرپرینت/Mux/Flow/TFO) تست و بهترین روی اتصال اعمال می‌شود؛ در صورت خطا به کانفیگ اصلی برمی‌گردد",
                    smartProtocol,
                    onToggleSmartProtocol
                )
                if (smartProtocol) {
                    SettingsDivider(colors)
                    Column(Modifier.fillMaxWidth().padding(14.dp)) {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            PrimaryButton(
                                colors,
                                if (tuningProtocol) "در حال تست…" else "تست مجدد پروتکل‌ها",
                                onClick = { if (!tuningProtocol) onRunProtocolTune() },
                                modifier = Modifier.weight(1f)
                            )
                            PrimaryButton(
                                colors,
                                "تشخیص UDP/QUIC",
                                onClick = { onProbeUdpTunnel() },
                                modifier = Modifier.weight(1f)
                            )
                        }
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "تست پروتکل برای سرور انتخابی ترکیب‌های امن را در هسته‌ی موقت امتحان می‌کند و برنده را ذخیره می‌کند؛ تشخیص UDP نشان می‌دهد ترافیک یوتیوب/اینستاگرام از تونلِ فعال رد می‌شود یا نه.",
                            color = colors.textDim, fontSize = 10.sp
                        )
                    }
                }
                SettingsDivider(colors)
                SettingRow(colors, "قطع اتصال هنگام قفل صفحه", "با خاموش شدن صفحه، VPN قطع شود", disconnectOnLock, onToggleDisconnectOnLock)
                SettingsDivider(colors)
                SettingRow(colors, "اشتراک VPN روی هات‌اسپات", "پروکسی محلی برای دستگاه‌های هات‌اسپات", hotspotShare, onToggleHotspotShare)
                if (hotspotShare) {
                    SettingsDivider(colors)
                    Text(
                        "دستگاه‌های متصل باید در تنظیمات وای‌فای، پروکسی «دستی» را روی IP هات‌اسپات این گوشی و پورت 10809 بگذارند.",
                        color = colors.textDim, fontSize = 10.5.sp,
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)
                    )
                }
                SettingsDivider(colors)
                Text(
                    "راهنمای کامل اتصال دستگاه‌ها",
                    color = colors.accent, fontSize = 11.5.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { onShowHotspotInfo() }
                        .padding(horizontal = 14.dp, vertical = 13.dp)
                )
            }

            SettingsSectionLabel(colors, "بهینه‌سازی سرعت")
            SettingsGroup(colors) {
                SettingRow(
                    colors,
                    "بهینه‌سازی سرعت",
                    "پیشنهادی: سایت‌های ایرانی مستقیم و بدون دور زدن VPN باز می‌شوند و سرعت بیشتر می‌شود",
                    speedOptimize,
                    onToggleSpeedOptimize
                )
                SettingsDivider(colors)
                Column(Modifier.fillMaxWidth().padding(14.dp)) {
                    PrimaryButton(
                        colors,
                        if (speedTesting) "در حال تست سرعت…" else "تست سرعت",
                        onClick = { if (!speedTesting) onSpeedTest() }
                    )
                    Spacer(Modifier.height(8.dp))
                    Text(
                        speedResult
                            ?: "پینگ سرورها، سرعت دانلود تقریبی و بهترین سرور پیشنهادی را اندازه می‌گیرد.",
                        color = colors.textDim, fontSize = 11.sp
                    )
                }
            }

            SettingsSectionLabel(colors, "به‌روزرسانی")
            SettingsGroup(colors) {
                Column(Modifier.fillMaxWidth().padding(14.dp)) {
                    Text("به‌روزرسانی برنامه", color = colors.text, fontSize = 13.5.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        if (PlayUpdateBridge.isPlay())
                            "نسخه فعلی: ${UpdateManager.currentVersion(context)} · به‌روزرسانی از طریق گوگل‌پلی"
                        else
                            "نسخه فعلی: ${UpdateManager.currentVersion(context)}",
                        color = colors.textDim, fontSize = 11.sp
                    )
                    Spacer(Modifier.height(10.dp))
                    val (label, enabled) = if (PlayUpdateBridge.isPlay()) {
                        "بررسی به‌روزرسانی در گوگل‌پلی" to true
                    } else when (val st = updateState) {
                        is UpdateUiState.Checking -> "در حال بررسی…" to false
                        is UpdateUiState.Available -> "دانلود و نصب ${st.info.version}" to true
                        is UpdateUiState.Downloading -> "در حال دانلود… ${st.percent}%" to false
                        is UpdateUiState.Error -> "تلاش دوباره" to true
                        else -> "بررسی به‌روزرسانی" to true
                    }
                    PrimaryButton(colors, label, onClick = { if (enabled) onUpdateClick() })
                    val err = updateState
                    if (err is UpdateUiState.Error && !PlayUpdateBridge.isPlay()) {
                        Spacer(Modifier.height(6.dp))
                        Text(err.message, color = colors.danger, fontSize = 10.5.sp)
                    }
                }
            }

            SettingsSectionLabel(colors, "پروفایل‌ها")
            SettingsGroup(colors) {
                if (profiles.isEmpty()) {
                    Text(
                        "هنوز پروفایلی نداری.",
                        color = colors.textDim, fontSize = 12.sp,
                        modifier = Modifier.padding(14.dp)
                    )
                } else {
                    profiles.forEachIndexed { index, p ->
                        if (index > 0) SettingsDivider(colors)
                        Row(
                            Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(Modifier.weight(1f).clickable { onSwitchProfile(p.id) }.padding(vertical = 4.dp)) {
                                Text(
                                    p.name + (if (p.id == activeProfileId) "  ✓" else ""),
                                    color = if (p.id == activeProfileId) colors.accent else colors.text,
                                    fontSize = 13.5.sp, fontWeight = FontWeight.Bold
                                )
                                Spacer(Modifier.height(2.dp))
                                Text("${p.servers.size} سرور", color = colors.textDim, fontSize = 11.sp)
                            }
                            IconAction(colors, Icons.Filled.Share, "اشتراک‌گذاری پروفایل", tint = colors.textDim) {
                                onShareProfile(p.id)
                            }
                            IconAction(colors, Icons.Filled.Delete, "حذف پروفایل", tint = colors.danger) {
                                onDeleteProfile(p.id)
                            }
                        }
                    }
                }
            }

            SettingsSectionLabel(colors, "درباره")
            SettingsGroup(colors) {
                AboutRow(colors, "نسخه برنامه", UpdateManager.currentVersion(context))
                SettingsDivider(colors)
                AboutRow(colors, "هسته اتصال", "Xray-core")
                SettingsDivider(colors)
                AboutRow(colors, "توسعه‌دهنده", "A-z-exe (Amirhosseinzarei)")
                SettingsDivider(colors)
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable {
                            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://t.me/SchnellVPN")))
                        }
                        .padding(horizontal = 14.dp, vertical = 13.dp),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text("ارتباط با پشتیبانی", color = colors.textDim, fontSize = 12.5.sp)
                    Text("t.me/SchnellVPN", color = colors.accent, fontSize = 12.5.sp)
                }
                SettingsDivider(colors)
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable { onOpenDebug() }
                        .padding(horizontal = 14.dp, vertical = 13.dp),
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    Text("🔧 Diagnostics", color = colors.textDim, fontSize = 12.5.sp)
                    Text("گزارش دیباگ", color = colors.accent, fontSize = 12.5.sp)
                }
            }

            Spacer(Modifier.height(20.dp))
            DangerButton(colors, "خروج از حساب", onClick = onLogout)
            Spacer(Modifier.height(10.dp))
        }
    }
}

@Composable
fun SettingRow(colors: AppColors, title: String, subtitle: String, value: Boolean, onToggle: () -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .clickable { onToggle() }
            .padding(horizontal = 14.dp, vertical = 13.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f).padding(end = 10.dp)) {
            Text(title, color = colors.text, fontSize = 13.5.sp)
            Spacer(Modifier.height(2.dp))
            Text(subtitle, color = colors.textDim, fontSize = 11.sp)
        }
        Box(
            Modifier
                .size(width = 44.dp, height = 26.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(if (value) colors.accent else colors.surface2)
                .border(1.dp, if (value) colors.accent else colors.border, RoundedCornerShape(14.dp))
                .padding(2.dp),
            contentAlignment = if (value) Alignment.CenterEnd else Alignment.CenterStart
        ) {
            Box(
                Modifier.size(20.dp).clip(CircleShape)
                    .background(if (value) Color.White else colors.textDim)
            )
        }
    }
}

@Composable
fun AboutRow(colors: AppColors, label: String, value: String) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 13.dp),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(label, color = colors.textDim, fontSize = 12.5.sp)
        Text(value, color = colors.text, fontSize = 12.5.sp)
    }
}

// ==================== shared bits ====================
@Composable
fun BasicField(colors: AppColors, value: String, onChange: (String) -> Unit, placeholder: String) {
    androidx.compose.foundation.text.BasicTextField(
        value = value,
        onValueChange = onChange,
        singleLine = true,
        textStyle = androidx.compose.ui.text.TextStyle(color = colors.text, fontSize = 13.sp),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
        modifier = Modifier
            .fillMaxWidth()
            .background(colors.surface2, RoundedCornerShape(14.dp))
            .border(1.dp, colors.border, RoundedCornerShape(14.dp))
            .padding(14.dp),
        decorationBox = { inner ->
            if (value.isEmpty()) Text(placeholder, color = colors.textDim, fontSize = 12.5.sp)
            inner()
        }
    )
}

@Composable
fun PrimaryButton(colors: AppColors, text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .fillMaxWidth()
            .background(colors.accent, RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 14.dp),
        contentAlignment = Alignment.Center
    ) { Text(text, color = Color.White, fontSize = 14.5.sp, fontWeight = FontWeight.Bold) }
}

@Composable
fun GhostButton(colors: AppColors, text: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Box(
        modifier
            .fillMaxWidth()
            .background(colors.surface2, RoundedCornerShape(14.dp))
            .border(1.dp, colors.border, RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 13.dp),
        contentAlignment = Alignment.Center
    ) { Text(text, color = colors.text, fontSize = 13.sp, fontWeight = FontWeight.Medium) }
}

@Composable
fun DangerButton(colors: AppColors, text: String, onClick: () -> Unit) {
    Box(
        Modifier
            .fillMaxWidth()
            .border(1.dp, colors.danger, RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 13.dp),
        contentAlignment = Alignment.Center
    ) { Text(text, color = colors.danger, fontSize = 13.5.sp, fontWeight = FontWeight.Medium) }
}

@Composable
fun BottomNav(colors: AppColors, current: Tab, onSelect: (Tab) -> Unit) {
    Row(
        Modifier
            .fillMaxWidth()
            .background(colors.surface)
            .border(1.dp, colors.border.copy(alpha = 0.7f))
            .padding(vertical = 10.dp),
        horizontalArrangement = Arrangement.SpaceEvenly
    ) {
        NavItem(colors, "خانه", current == Tab.HOME) { onSelect(Tab.HOME) }
        NavItem(colors, "سرورها", current == Tab.SERVERS) { onSelect(Tab.SERVERS) }
        NavItem(colors, "اپ‌ها", current == Tab.APPS) { onSelect(Tab.APPS) }
        NavItem(colors, "تنظیمات", current == Tab.SETTINGS) { onSelect(Tab.SETTINGS) }
    }
}

@Composable
fun NavItem(colors: AppColors, label: String, active: Boolean, onClick: () -> Unit) {
    Box(
        Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(if (active) colors.accent.copy(alpha = 0.18f) else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 5.dp)
    ) {
        Text(
            label,
            color = if (active) colors.accent else colors.textDim,
            fontSize = 12.sp,
            fontWeight = if (active) FontWeight.Bold else FontWeight.Normal
        )
    }
}

/** نوار انتخاب پروفایل (پروفایل ۱، ۲، ۳ …) */
@Composable
fun ProfileChips(
    colors: AppColors,
    profiles: List<ServerProfile>,
    activeId: Int,
    onSelect: (Int) -> Unit
) {
    Row(
        Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        profiles.forEach { p ->
            val active = p.id == activeId
            Box(
                Modifier
                    .background(if (active) colors.accent.copy(alpha = 0.20f) else colors.surface2, RoundedCornerShape(12.dp))
                    .border(1.dp, if (active) colors.accent else colors.border, RoundedCornerShape(12.dp))
                    .clickable { onSelect(p.id) }
                    .padding(horizontal = 12.dp, vertical = 8.dp)
            ) {
                Text(
                    "${p.name} (${p.servers.size})",
                    color = if (active) colors.accent else colors.text,
                    fontSize = 12.sp,
                    fontWeight = if (active) FontWeight.Bold else FontWeight.Normal
                )
            }
        }
    }
}

// ==================== Language Dialog ====================
@Composable
fun LanguageDialog(
    colors: AppColors,
    current: AppLanguage,
    onSelect: (AppLanguage) -> Unit,
    onDismiss: () -> Unit
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.6f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(24.dp)
                .background(colors.surface, RoundedCornerShape(20.dp))
                .border(1.dp, colors.border, RoundedCornerShape(20.dp))
                .clickable(onClick = {})
                .padding(18.dp)
        ) {
            Text("زبان / Language", color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(10.dp))
            listOf(AppLanguage.FA, AppLanguage.EN, AppLanguage.DE).forEach { lang ->
                Row(
                    Modifier
                        .fillMaxWidth()
                        .clickable { onSelect(lang); onDismiss() }
                        .padding(vertical = 10.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        lang.nativeName,
                        color = if (lang == current) colors.accent else colors.text,
                        fontSize = 14.sp,
                        fontWeight = if (lang == current) FontWeight.Bold else FontWeight.Normal
                    )
                    if (lang == current) {
                        Text("✓", color = colors.accent, fontSize = 14.sp)
                    }
                }
            }
        }
    }
}

// ==================== Add Link Dialog (Servers screen) ====================
@Composable
fun AddLinkDialog(
    colors: AppColors,
    value: String,
    loading: Boolean,
    onChange: (String) -> Unit,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.55f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(28.dp)
                .background(colors.surface, RoundedCornerShape(18.dp))
                .border(1.dp, colors.border, RoundedCornerShape(18.dp))
                .clickable(onClick = {}) // برای اینکه لمس داخل باکس، دیالوگ رو نبنده
                .padding(18.dp)
        ) {
            Text("افزودن اشتراک یا لینک سرور", color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Text(
                "لینک Subscription یک پروفایل جدید می‌سازد؛ لینک مستقیم vless/vmess/trojan/ss به پروفایل فعلی اضافه می‌شود.",
                color = colors.textDim, fontSize = 11.sp
            )
            Spacer(Modifier.height(12.dp))
            BasicField(colors, value, onChange, "لینک اشتراک یا vless/vmess/trojan/ss")
            Spacer(Modifier.height(14.dp))
            PrimaryButton(colors, if (loading) "در حال دریافت…" else "افزودن", onClick = { if (!loading) onConfirm() })
        }
    }
}

/** ویرایش نام و لینک یک سرور (مثل دکمه‌ی مداد v2rayNG/Hiddify). */
@Composable
fun EditServerDialog(
    colors: AppColors,
    name: String,
    link: String,
    onNameChange: (String) -> Unit,
    onLinkChange: (String) -> Unit,
    onSave: () -> Unit,
    onDismiss: () -> Unit
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.55f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(24.dp)
                .background(colors.surface, RoundedCornerShape(18.dp))
                .border(1.dp, colors.border, RoundedCornerShape(18.dp))
                .clickable(onClick = {})
                .padding(18.dp)
        ) {
            Text("ویرایش سرور", color = colors.text, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(12.dp))
            Text("نام سرور", color = colors.textDim, fontSize = 10.5.sp)
            Spacer(Modifier.height(5.dp))
            BasicField(colors, name, onNameChange, "نام سرور")
            Spacer(Modifier.height(12.dp))
            Text("لینک کانفیگ", color = colors.textDim, fontSize = 10.5.sp)
            Spacer(Modifier.height(5.dp))
            BasicField(colors, link, onLinkChange, "vless://… / vmess://… / trojan://… / ss://…")
            Spacer(Modifier.height(16.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                GhostButton(colors, "لغو", onClick = onDismiss, modifier = Modifier.weight(1f))
                PrimaryButton(colors, "ذخیره", onClick = onSave, modifier = Modifier.weight(1f))
            }
        }
    }
}

// ==================== Notice Dialog (اعلان استاتیک notices.json) ====================
@Composable
fun NoticeDialog(
    colors: AppColors,
    notice: AppNotice,
    onDismiss: () -> Unit,
    onUpdate: () -> Unit
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.6f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(24.dp)
                .background(colors.surface, RoundedCornerShape(18.dp))
                .border(1.dp, colors.border, RoundedCornerShape(18.dp))
                .clickable(onClick = {})
                .padding(18.dp)
        ) {
            val accent = if (notice.level == "critical") colors.danger else colors.accent
            Text(notice.title, color = accent, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(10.dp))
            Text(notice.message, color = colors.textDim, fontSize = 13.sp, lineHeight = 19.sp)
            Spacer(Modifier.height(16.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (notice.update) {
                    GhostButton(colors, "بعداً", onClick = onDismiss, modifier = Modifier.weight(1f))
                    PrimaryButton(colors, "دانلود به‌روزرسانی", onClick = onUpdate, modifier = Modifier.weight(1f))
                } else {
                    PrimaryButton(colors, "باشه", onClick = onDismiss, modifier = Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
fun TraderConfirmDialog(
    colors: AppColors,
    message: String,
    allowBlock: Boolean,
    onRelease: () -> Unit,
    onKeepBlocked: () -> Unit,
    onDismiss: () -> Unit
) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.6f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(24.dp)
                .background(colors.surface, RoundedCornerShape(18.dp))
                .border(1.dp, colors.border, RoundedCornerShape(18.dp))
                .clickable(onClick = {})
                .padding(18.dp)
        ) {
            Text("🛡 تریدر", color = colors.accent, fontSize = 15.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(10.dp))
            Text(message, color = colors.textDim, fontSize = 13.sp, lineHeight = 19.sp)
            Spacer(Modifier.height(6.dp))
            Text(
                "اگر اینترنت آزاد شود، IP واقعی دستگاه دیده می‌شود.",
                color = colors.danger, fontSize = 11.5.sp, lineHeight = 17.sp
            )
            Spacer(Modifier.height(16.dp))
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                PrimaryButton(
                    colors,
                    if (allowBlock) "فقط قطع کن؛ اینترنت مسدود بماند" else "آزاد کردن اینترنت و ادامه",
                    onClick = if (allowBlock) onKeepBlocked else onRelease,
                    modifier = Modifier.fillMaxWidth()
                )
                if (allowBlock) {
                    GhostButton(
                        colors,
                        "قطع کامل و آزاد کردن اینترنت",
                        onClick = onRelease,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
                GhostButton(
                    colors,
                    "انصراف",
                    onClick = onDismiss,
                    modifier = Modifier.fillMaxWidth()
                )
            }
        }
    }
}

// ==================== New Year (snowfall + greeting) ====================
private data class Snowflake(
    val x: Float,
    val startY: Float,
    val speed: Float,
    val sway: Float,
    val phase: Float,
    val radius: Float,
    val alpha: Float
)

/**
 * بارش برف سبک و تمام‌صفحه روی محتوای برنامه. تا وقتی تم سال نو فعال است
 * حتی در پس‌زمینه هم روشن می‌ماند و لمس/کلیک را نمی‌گیرد.
 */
@Composable
fun SnowOverlay(modifier: Modifier = Modifier) {
    val flakes = remember {
        val rnd = java.util.Random(2027L)
        List(40) {
            Snowflake(
                x = rnd.nextFloat(),
                startY = rnd.nextFloat(),
                speed = if (rnd.nextBoolean()) 1f else 2f,
                sway = 0.012f + rnd.nextFloat() * 0.032f,
                phase = rnd.nextFloat() * 2f * Math.PI.toFloat(),
                radius = 1.3f + rnd.nextFloat() * 2.4f,
                alpha = 0.30f + rnd.nextFloat() * 0.50f
            )
        }
    }
    val transition = rememberInfiniteTransition(label = "snow")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 14000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "snowFall"
    )
    Canvas(modifier) {
        val w = size.width
        val h = size.height
        if (w <= 0f || h <= 0f) return@Canvas
        val twoPi = 2f * Math.PI.toFloat()
        for (f in flakes) {
            val y = ((f.startY + progress * f.speed) % 1f) * h
            val rawX = f.x + sin(progress * twoPi + f.phase) * f.sway
            val x = (((rawX % 1f) + 1f) % 1f) * w
            drawCircle(
                color = Color.White.copy(alpha = f.alpha * 0.85f),
                radius = f.radius * density,
                center = Offset(x, y)
            )
        }
    }
}

@Composable
fun NewYearGreetingDialog(colors: AppColors, onDismiss: () -> Unit) {
    Box(
        Modifier
            .fillMaxSize()
            .background(Color.Black.copy(alpha = 0.6f))
            .clickable(onClick = onDismiss),
        contentAlignment = Alignment.Center
    ) {
        Column(
            Modifier
                .padding(24.dp)
                .background(colors.surface, RoundedCornerShape(22.dp))
                .border(1.dp, colors.accent.copy(alpha = 0.6f), RoundedCornerShape(22.dp))
                .clickable(onClick = {})
                .padding(22.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text("❄️  🎄  ❄️", fontSize = 26.sp, textAlign = TextAlign.Center)
            Spacer(Modifier.height(10.dp))
            Text(
                "سال نو مبارک! 🎉",
                color = colors.text,
                fontSize = 17.sp,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(10.dp))
            Text(
                "سال نو میلادی مبارک! سالی پر از سلامتی، آرامش و اتصال پایدار برایت آرزو می‌کنیم. ❄️",
                color = colors.textDim,
                fontSize = 13.sp,
                lineHeight = 20.sp,
                textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(18.dp))
            PrimaryButton(
                colors,
                "باشه، ممنون",
                onClick = onDismiss,
                modifier = Modifier.fillMaxWidth()
            )
        }
    }
}
