package com.schnellvpn.app

import androidx.compose.material3.LocalTextStyle
import androidx.compose.material3.Text as MaterialText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.TextUnit

enum class AppLanguage(val code: String, val nativeName: String) {
    FA("fa", "فارسی"),
    EN("en", "English"),
    DE("de", "Deutsch"),
    KO("ko", "한국어"),
    JA("ja", "日本語");

    companion object {
        fun fromCode(code: String?): AppLanguage =
            entries.firstOrNull { it.code.equals(code, ignoreCase = true) } ?: FA
    }
}

/** زبان جاری برنامه. تغییر آن همه‌ی Textها را دوباره ترجمه می‌کند. */
object Localization {
    val language = mutableStateOf(AppLanguage.FA)
}

/**
 * دیکشنری مرکزی: کلید = متن فارسی، مقدار = [English, Deutsch, 한국어, 日本語]
 */
private val TRANSLATIONS: Map<String, List<String>> = mapOf(
    // ناوبری
    "خانه" to listOf("Home", "Start", "홈", "ホーム"),
    "سرورها" to listOf("Servers", "Server", "서버", "サーバー"),
    "اپ‌ها" to listOf("Apps", "Apps", "앱", "アプリ"),
    "تنظیمات" to listOf("Settings", "Einstellungen", "설정", "設定"),
    "کانفیگ‌ها" to listOf("Configs", "Konfigurationen", "구성", "設定"),
    "مدیریت اپ‌ها" to listOf("App management", "App-Verwaltung", "앱 관리", "アプリ管理"),

    // وضعیت اتصال
    "وصل نیست" to listOf("Not connected", "Nicht verbunden", "연결 안 됨", "未接続"),
    "متصل" to listOf("Connected", "Verbunden", "연결됨", "接続済み"),
    "در حال اتصال…" to listOf("Connecting…", "Verbinden…", "연결 중…", "接続中…"),
    "قطع" to listOf("Disconnect", "Trennen", "연결 해제", "切断"),
    "اتصال" to listOf("Connect", "Verbinden", "연결", "接続"),
    "سروری انتخاب نشده" to listOf("No server selected", "Kein Server ausgewählt", "서버가 선택되지 않음", "サーバー未選択"),
    "بدون داده" to listOf("No data", "Keine Daten", "데이터 없음", "データなし"),
    "متصل — بدون داده" to listOf("Connected — no data", "Verbunden — keine Daten", "연결됨 — 데이터 없음", "接続済み — データなし"),
    "متصل شدید" to listOf("Connected", "Verbunden", "연결되었습니다", "接続しました"),
    "برای اتصال ضربه بزنید" to listOf("Tap to connect", "Zum Verbinden tippen", "탭하여 연결", "タップして接続"),
    "آماده" to listOf("Ready", "Bereit", "준비됨", "準備完了"),
    "آماده‌ی اتصال" to listOf("Ready to connect", "Bereit zum Verbinden", "연결 준비됨", "接続準備完了"),

    // خانه
    "مدت اتصال" to listOf("Duration", "Dauer", "연결 시간", "接続時間"),
    "حجم مصرفی" to listOf("Data used", "Datenverbrauch", "사용량", "使用量"),
    "پرمصرف‌ترین برنامه‌ها" to listOf("Top apps", "Top-Apps", "많이 사용한 앱", "使用量の多いアプリ"),
    "۲۴ ساعت گذشته" to listOf("Last 24 hours", "Letzte 24 Stunden", "지난 24시간", "過去24時間"),

    // کانفیگ‌ها
    "تست پینگ همه" to listOf("Ping all", "Alle anpingen", "모두 핑", "すべてPing"),
    "اشتراک‌گذاری" to listOf("Share", "Teilen", "공유", "共有"),
    "اشتراک‌گذاری پروفایل" to listOf("Share profile", "Profil teilen", "프로필 공유", "プロファイルを共有"),
    "اشتراک‌گذاری کانفیگ" to listOf("Share config", "Konfiguration teilen", "구성 공유", "設定を共有"),
    "حذف" to listOf("Delete", "Löschen", "삭제", "削除"),
    "حذف پروفایل" to listOf("Delete profile", "Profil löschen", "프로필 삭제", "プロファイル削除"),
    "افزودن کانفیگ" to listOf("Add config", "Konfiguration hinzufügen", "구성 추가", "設定を追加"),
    "افزودن" to listOf("Add", "Hinzufügen", "추가", "追加"),
    "بروزرسانی اشتراک" to listOf("Refresh subscription", "Abo aktualisieren", "구독 새로고침", "サブスクリプション更新"),
    "بروزرسانی ناموفق بود — اینترنت یا لینک اشتراک رو چک کن" to listOf(
        "Refresh failed — check internet or subscription link",
        "Aktualisierung fehlgeschlagen — Internet oder Abo-Link prüfen",
        "새로고침 실패 — 인터넷 또는 구독 링크 확인",
        "更新失敗 — インターネットまたはサブスクリンクを確認"
    ),
    "در حال بروزرسانی…" to listOf("Refreshing…", "Aktualisieren…", "새로고침 중…", "更新中…"),

    // لاگین
    "شروع" to listOf("Start", "Start", "시작", "開始"),
    "وارد کردن لینک" to listOf("Import link", "Link importieren", "링크 가져오기", "リンクをインポート"),
    "اسکن QR Code" to listOf("Scan QR Code", "QR-Code scannen", "QR 코드 스캔", "QRコードをスキャン"),
    "اسکن QR" to listOf("Scan QR", "QR scannen", "QR 스캔", "QRスキャン"),
    "لینک اشتراک یا لینک کانفیگ را وارد کن" to listOf(
        "Enter subscription or config link",
        "Abo- oder Konfigurationslink eingeben",
        "구독 또는 구성 링크 입력",
        "サブスクまたは設定リンクを入力"
    ),
    "سریع. امن. بدون پیچیدگی." to listOf("Fast. Secure. Simple.", "Schnell. Sicher. Einfach.", "빠르고 안전하고 간단합니다.", "高速・安全・シンプル。"),
    "سرعت را حس کن، امن بمان." to listOf("Feel the speed, stay secure.", "Spüre die Geschwindigkeit, bleib sicher.", "속도를 느끼고 안전하게.", "速さを実感し、安全に。"),
    "از ادمین کانال دریافت کن" to listOf("Get it from the channel admin", "Vom Kanal-Admin erhalten", "채널 관리자에게 받기", "チャンネル管理者から取得"),
    "کانفیگ نداری؟" to listOf("No config?", "Keine Konfiguration?", "구성이 없나요?", "設定がありませんか？"),

    // تنظیمات
    "حالت تاریک" to listOf("Dark mode", "Dunkelmodus", "다크 모드", "ダークモード"),
    "رابط کاربری با نور کم" to listOf("Low-light interface", "Benutzeroberfläche mit wenig Licht", "저조도 인터페이스", "低光量UI"),
    "تم شیشه‌ای" to listOf("Glass theme", "Glas-Design", "글래스 테마", "ガラステーマ"),
    "ظاهر شیشه‌ای در همه‌ی صفحه‌ها" to listOf("Glass look on all screens", "Glas-Optik auf allen Seiten", "모든 화면에 글래스 스타일", "全画面ガラス調"),
    "اتصال خودکار در بوت" to listOf("Auto-connect on boot", "Automatisch beim Start verbinden", "부팅 시 자동 연결", "起動時に自動接続"),
    "در حال تست سرورها…" to listOf("Testing servers…", "Server werden getestet…", "서버 테스트 중…", "サーバーをテスト中…"),

    // آقای شبکه (دستیار هوشمند اتوماتیک)
    "آقای شبکه" to listOf("Mr. Network", "Herr Netzwerk", "Mr. 네트워크", "Mr. ネットワーク"),
    "آقای شبکه (دستیار هوشمند اتوماتیک)" to listOf(
        "Mr. Network (auto assistant)",
        "Herr Netzwerk (Auto-Assistent)",
        "Mr. 네트워크 (자동 도우미)",
        "Mr. ネットワーク（自動アシスタント）"
    ),
    "بهترین سرور را انتخاب و وصل می‌کند؛ در صورت قطعی خودکار سرور جایگزین می‌شود و با اعلان خبرت می‌کند" to listOf(
        "Picks and connects the best server; auto-switches to a backup and notifies you on a drop",
        "Wählt den besten Server und verbindet; bei Ausfall automatisch auf Ersatzserver umgeschaltet und du wirst benachrichtigt",
        "최고의 서버를 선택해 연결하고, 끊김 시 자동 대체 서버로 전환하며 알림을 보냅니다",
        "最速サーバーを選択して接続；切断時は自動的に代替サーバーへ切り替え、通知でお知らせ"
    ),
    "فعال — بهترین سرور را برایت انتخاب می‌کند" to listOf(
        "On — picks the best server for you",
        "Aktiv — wählt den besten Server für dich",
        "켜짐 — 최고의 서버를 선택합니다",
        "有効 — 最適サーバーを選択します"
    ),
    // تریدر (قفل روی سرور انتخابی + کیل‌سوئیچ)
    "تریدر" to listOf("Trader", "Trader", "트레이더", "トレーダー"),
    "فقط به سرور انتخابی وصل می‌شود؛ اگر اتصال قطع شود اینترنت کل دستگاه را تا اتصال سالم مسدود نگه می‌دارد تا IP واقعی لو نرود" to listOf(
        "Connects only to the selected server; if the tunnel drops, blocks internet on the whole device until the same server is healthy again so the real IP never leaks",
        "Verbindet nur mit dem ausgewählten Server; bei Verbindungsabbruch wird das Internet des gesamten Geräts blockiert, bis derselbe Server wieder stabil ist, damit die echte IP nicht verraten wird",
        "선택한 서버에만 연결하고, 연결이 끊기면 같은 서버가 다시 정상화될 때까지 기기의 전체 인터넷을 차단하여 실제 IP가 노출되지 않게 합니다",
        "選択したサーバーにのみ接続し、接続が切れた場合は同じサーバーが再び安定するまで端末全体のインターネットを遮断して実際のIPが漏れないようにします"
    ),
    "تریدر روشن شد — فقط به سرور انتخابی وصل می‌شود و در قطعی، اینترنت مسدود می‌ماند" to listOf(
        "Trader is on — connects only to the selected server and keeps internet blocked on drops",
        "Trader ist an — verbindet nur mit dem ausgewählten Server und blockiert bei Ausfällen das Internet",
        "트레이더 켜짐 — 선택한 서버에만 연결하고 끊기면 인터넷을 차단합니다",
        "トレーダー有効 — 選択したサーバーにのみ接続し、切断時はインターネットを遮断します"
    ),
    "تریدر خاموش شد" to listOf(
        "Trader is off",
        "Trader ist aus",
        "트레이더 꺼짐",
        "トレーダー無効"
    ),
    "آقای شبکه فعال شد — تریدر خاموش شد" to listOf(
        "Mr. Network is on — Trader is off",
        "Herr Netzwerk ist an — Trader ist aus",
        "Mr. 네트워크 켜짐 — 트레이더 꺼짐",
        "Mr. ネットワーク有効 — トレーダー無効"
    ),
    "تریدر: همین سرور متصل است" to listOf(
        "Trader: this server is already connected",
        "Trader: Dieser Server ist bereits verbunden",
        "트레이더: 이미 이 서버에 연결됨",
        "トレーダー: このサーバーに接続済みです"
    ),
    "تریدر: اتصال فقط به سرور انتخابی" to listOf(
        "Trader: connecting only to the selected server",
        "Trader: Verbindung nur zum ausgewählten Server",
        "트레이더: 선택한 서버에만 연결",
        "トレーダー: 選択したサーバーにのみ接続"
    ),
    "🔁 تریدر: تلاش مجدد برای همان سرور…" to listOf(
        "🔁 Trader: retrying the same server…",
        "🔁 Trader: Derselbe Server wird erneut versucht…",
        "🔁 트레이더: 같은 서버 재시도 중…",
        "🔁 トレーダー: 同じサーバーに再試行中…"
    ),
    "🔁 تریدر: اتصال مجدد به همان سرور…" to listOf(
        "🔁 Trader: reconnecting to the same server…",
        "🔁 Trader: Verbindung zum selben Server wird wiederhergestellt…",
        "🔁 트레이더: 같은 서버로 재연결 중…",
        "🔁 トレーダー: 同じサーバーに再接続中…"
    ),
    "🔒 تریدر: با خاموش شدن صفحه اینترنت موقتاً مسدود شد" to listOf(
        "🔒 Trader: screen off — internet temporarily blocked",
        "🔒 Trader: Bildschirm aus — Internet vorübergehend blockiert",
        "🔒 트레이더: 화면 꺼짐 — 인터넷 일시 차단됨",
        "🔒 トレーダー: 画面オフ — インターネットを一時的に遮断しました"
    ),
    "🛡 تریدر: اینترنت موقتاً مسدود است — برای اتصال دوباره، «اتصال» را بزن" to listOf(
        "🛡 Trader: internet is temporarily blocked — tap Connect to reconnect",
        "🛡 Trader: Internet ist vorübergehend blockiert — zum Wiederverbinden auf Verbinden tippen",
        "🛡 트레이더: 인터넷이 일시적으로 차단되었습니다 — 다시 연결하려면 연결을 누르세요",
        "🛡 トレーダー: インターネットを一時的に遮断中 — 再接続するには接続をタップしてください"
    ),
    "⏳ سوئیچ به سرور جدید…" to listOf(
        "⏳ Switching to the new server…",
        "⏳ Wechsle zum neuen Server…",
        "⏳ 새 서버로 전환 중…",
        "⏳ 新しいサーバーに切り替え中…"
    ),
    "🛡 تریدر" to listOf("🛡 Trader", "🛡 Trader", "🛡 트레이더", "🛡 トレーダー"),
    "🛡 تریدر — محافظت فعال (بدون نشت IP)" to listOf(
        "🛡 Trader — protection active (no IP leak)",
        "🛡 Trader — Schutz aktiv (kein IP-Leck)",
        "🛡 트레이더 — 보호 활성 (IP 유출 없음)",
        "🛡 トレーダー — 保護有効（IP漏れなし）"
    ),
    "تریدر: اتصال مجدد… (اینترنت مسدود است)" to listOf(
        "Trader: reconnecting… (internet blocked)",
        "Trader: Verbinde erneut… (Internet blockiert)",
        "트레이더: 재연결 중… (인터넷 차단됨)",
        "トレーダー: 再接続中…（インターネット遮断中）"
    ),
    "تریدر: اینترنت موقتاً مسدود است" to listOf(
        "Trader: internet is temporarily blocked",
        "Trader: Internet ist vorübergehend blockiert",
        "트레이더: 인터넷이 일시적으로 차단되었습니다",
        "トレーダー: インターネットは一時的に遮断されています"
    ),
    "تریدر: اینترنت تا اتصال دوباره مسدود می‌ماند" to listOf(
        "Trader: internet stays blocked until reconnected",
        "Trader: Internet bleibt bis zur Wiederverbindung blockiert",
        "트레이더: 다시 연결될 때까지 인터넷이 차단됩니다",
        "トレーダー: 再接続するまでインターネットは遮断されたままです"
    ),
    "قطع اتصال در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟" to listOf(
        "Disconnecting in Trader mode releases the internet. Are you sure?",
        "Trennen im Trader-Modus gibt das Internet frei. Bist du sicher?",
        "트레이더 모드에서 연결을 끊으면 인터넷이 해제됩니다. 계속할까요?",
        "トレーダーモードで切断するとインターネットが解放されます。よろしいですか？"
    ),
    "اینترنت موقتاً مسدود بماند یا آزاد شود؟" to listOf(
        "Should internet stay blocked for now or be released?",
        "Soll das Internet vorerst blockiert bleiben oder freigegeben werden?",
        "인터넷을 당분간 차단된 상태로 둘까요, 아니면 해제할까요?",
        "インターネットをしばらく遮断したままにしますか、それとも解放しますか？"
    ),
    "خروج از حساب در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟" to listOf(
        "Logging out in Trader mode releases the internet. Are you sure?",
        "Abmelden im Trader-Modus gibt das Internet frei. Bist du sicher?",
        "트레이더 모드에서 로그아웃하면 인터넷이 해제됩니다. 계속할까요?",
        "トレーダーモードでログアウトするとインターネットが解放されます。よろしいですか？"
    ),
    "تغییر پروفایل در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟" to listOf(
        "Switching profiles in Trader mode releases the internet. Are you sure?",
        "Profilwechsel im Trader-Modus gibt das Internet frei. Bist du sicher?",
        "트레이더 모드에서 프로필을 바꾸면 인터넷이 해제됩니다. 계속할까요?",
        "トレーダーモードでプロファイルを切り替えるとインターネットが解放されます。よろしいですか？"
    ),
    "حذف پروفایل در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟" to listOf(
        "Deleting a profile in Trader mode releases the internet. Are you sure?",
        "Profil löschen im Trader-Modus gibt das Internet frei. Bist du sicher?",
        "트레이더 모드에서 프로필을 삭제하면 인터넷이 해제됩니다. 계속할까요?",
        "トレーダーモードでプロファイルを削除するとインターネットが解放されます。よろしいですか？"
    ),
    "افزودن پروفایل جدید در حالت تریدر، اینترنت را آزاد می‌کند. مطمئنی؟" to listOf(
        "Adding a new profile in Trader mode releases the internet. Are you sure?",
        "Neues Profil im Trader-Modus gibt das Internet frei. Bist du sicher?",
        "트레이더 모드에서 새 프로필을 추가하면 인터넷이 해제됩니다. 계속할까요?",
        "トレーダーモードで新しいプロファイルを追加するとインターネットが解放されます。よろしいですか？"
    ),
    "اتصال قطع شد — اینترنت آزاد شد" to listOf(
        "Disconnected — internet released",
        "Getrennt — Internet freigegeben",
        "연결 해제됨 — 인터넷 해제됨",
        "切断しました — インターネットを解放しました"
    ),
    "اگر اینترنت آزاد شود، IP واقعی دستگاه دیده می‌شود." to listOf(
        "If the internet is released, your real IP becomes visible.",
        "Wenn das Internet freigegeben wird, ist deine echte IP sichtbar.",
        "인터넷을 해제하면 실제 IP가 노출됩니다.",
        "インターネットを解放すると、実際のIPが表示されます。"
    ),
    "فقط قطع کن؛ اینترنت مسدود بماند" to listOf(
        "Just disconnect; keep internet blocked",
        "Nur trennen; Internet blockiert lassen",
        "연결만 끊고 인터넷 차단 유지",
        "切断のみ行い、インターネットは遮断したままにする"
    ),
    "آزاد کردن اینترنت و ادامه" to listOf(
        "Release internet and continue",
        "Internet freigeben und fortfahren",
        "인터넷 해제 후 계속",
        "インターネットを解放して続行"
    ),
    "قطع کامل و آزاد کردن اینترنت" to listOf(
        "Fully disconnect and release internet",
        "Vollständig trennen und Internet freigeben",
        "완전히 연결 해제하고 인터넷 해제",
        "完全に切断してインターネットを解放"
    ),
    "انصراف" to listOf("Cancel", "Abbrechen", "취소", "キャンセル"),
    "📴 اینترنت قطع شد — منتظر بازگشت اینترنت…" to listOf(
        "📴 Internet lost — waiting for it to return…",
        "📴 Internet getrennt — warte auf Rückkehr…",
        "📴 인터넷 끊김 — 복구 대기 중…",
        "📴 インターネット切断 — 復帰を待機中…"
    ),
    "اتصال افتاد؛ دوباره به همان سرور وصل می‌شوم" to listOf(
        "Connection dropped; reconnecting to the same server",
        "Verbindung verloren; verbinde erneut mit demselben Server",
        "연결이 끊겼습니다; 같은 서버로 다시 연결합니다",
        "接続が切れました。同じサーバーに再接続します"
    ),
    "سرور قبلی جواب نداد؛ سرور جایگزین" to listOf(
        "Previous server did not respond; backup server",
        "Vorheriger Server antwortete nicht; Ersatzserver",
        "이전 서버가 응답하지 않음; 대체 서버",
        "前のサーバーが応答しません; 代替サーバー"
    ),
    "همه سرورها در دسترس نبودند؛ اتصال را دستی برقرار کن" to listOf(
        "No server was reachable; please connect manually",
        "Kein Server war erreichbar; bitte manuell verbinden",
        "도달 가능한 서버가 없습니다; 수동으로 연결하세요",
        "到達可能なサーバーがありません。手動で接続してください"
    ),
    "در حال پینگ…" to listOf("Pinging…", "Ping läuft…", "핑 중…", "Ping 中…"),
    "ویرایش سرور" to listOf("Edit server", "Server bearbeiten", "서버 편집", "サーバーを編集"),
    "نام سرور" to listOf("Server name", "Servername", "서버 이름", "サーバー名"),
    "لینک کانفیگ" to listOf("Config link", "Konfig-Link", "구성 링크", "構成リンク"),
    "ذخیره" to listOf("Save", "Speichern", "저장", "保存"),
    "لغو" to listOf("Cancel", "Abbrechen", "취소", "キャンセル"),
    "سرور ویرایش شد" to listOf("Server updated", "Server aktualisiert", "서버가 수정되었습니다", "サーバーを更新しました"),
    "لینک کانفیگ معتبر نیست" to listOf("Invalid config link", "Ungültiger Konfig-Link", "유효하지 않은 구성 링크", "無効な構成リンク"),
    "در حال تست تأخیر واقعی کانفیگ‌ها…" to listOf("Measuring real config delay…", "Echte Konfig-Verzögerung wird gemessen…", "실제 구성 지연 측정 중…", "実際の構成遅延を測定中…"),
    "سرور پاسخ نداد" to listOf("Server did not respond", "Server hat nicht geantwortet", "서버가 응답하지 않음", "サーバーが応答しません"),
    "Local — بالاست" to listOf("Local — up", "Lokal — erreichbar", "로컬 — 정상", "ローカル — 稼働中"),
    "هیچ سروری پاسخ نداد" to listOf("No server responded", "Kein Server hat geantwortet", "응답한 서버가 없습니다", "応答したサーバーがありません"),
    "هیچ سرور دیگری جواب نداد — اتصال قطع شد" to listOf("No other server responded — disconnected", "Kein anderer Server antwortete — getrennt", "다른 서버가 응답하지 않아 연결 해제됨", "他のサーバーが応答せず切断しました"),
    "سروری موجود نیست" to listOf("No servers available", "Keine Server verfügbar", "사용 가능한 서버가 없습니다", "利用可能なサーバーがありません"),
    "بعد از روشن شدن گوشی خودکار وصل شود" to listOf(
        "Connect automatically after boot",
        "Nach dem Start automatisch verbinden",
        "부팅 후 자동 연결",
        "起動後に自動接続"
    ),
    "قطع اتصال هنگام قفل صفحه" to listOf("Disconnect on screen lock", "Bei Bildschirmsperre trennen", "화면 잠금 시 연결 해제", "画面ロック時に切断"),
    "با خاموش شدن صفحه، VPN قطع شود" to listOf(
        "Disconnect VPN when screen turns off",
        "VPN bei Bildschirmaus trennen",
        "화면이 꺼지면 VPN 연결 해제",
        "画面オフ時にVPNを切断"
    ),
    "اشتراک VPN روی هات‌اسپات" to listOf("Share VPN over hotspot", "VPN über Hotspot teilen", "핫스팟으로 VPN 공유", "ホットスポットでVPN共有"),
    "پروکسی محلی برای دستگاه‌های هات‌اسپات" to listOf(
        "Local proxy for hotspot devices",
        "Lokaler Proxy für Hotspot-Geräte",
        "핫스팟 기기용 로컬 프록시",
        "ホットスポット端末用ローカルプロキシ"
    ),
    "راهنمای کامل اتصال دستگاه‌ها" to listOf(
        "Full device setup guide",
        "Vollständige Geräteanleitung",
        "기기 연결 전체 안내",
        "端末接続の完全ガイド"
    ),
    "پروفایل‌ها" to listOf("Profiles", "Profile", "프로필", "プロファイル"),
    "درباره" to listOf("About", "Über", "정보", "情報"),
    "نسخه برنامه" to listOf("App version", "App-Version", "앱 버전", "アプリバージョン"),
    "هسته اتصال" to listOf("Core", "Kern", "코어", "コア"),
    "توسعه‌دهنده" to listOf("Developer", "Entwickler", "개발자", "開発者"),
    "ارتباط با پشتیبانی" to listOf("Support", "Support", "지원", "サポート"),
    "خروج از حساب" to listOf("Log out", "Abmelden", "로그아웃", "ログアウト"),

    // به‌روزرسانی
    "به‌روزرسانی برنامه" to listOf("App update", "App-Update", "앱 업데이트", "アプリ更新"),
    "بررسی به‌روزرسانی" to listOf("Check for updates", "Nach Updates suchen", "업데이트 확인", "アップデートを確認"),
    "در حال بررسی…" to listOf("Checking…", "Prüfen…", "확인 중…", "確認中…"),
    "تلاش دوباره" to listOf("Retry", "Erneut versuchen", "다시 시도", "再試行"),
    "نسخه‌ی جدیدی موجود نیست" to listOf("You're up to date", "Keine neue Version", "최신 버전입니다", "最新版です"),
    "در حال دانلود…" to listOf("Downloading…", "Wird heruntergeladen…", "다운로드 중…", "ダウンロード中…"),

    // اپ‌ها
    "خارج از VPN" to listOf("Bypass VPN", "VPN umgehen", "VPN 우회", "VPN除外"),
    "باز شدن اپ → روشن شدن VPN" to listOf(
        "App open → connect VPN",
        "App öffnen → VPN verbinden",
        "앱 열기 → VPN 연결",
        "アプリ起動 → VPN接続"
    ),
    "در حال خواندن لیست اپ‌ها…" to listOf("Loading app list…", "App-Liste wird geladen…", "앱 목록 불러오는 중…", "アプリ一覧を読み込み中…"),
    "سرویس دسترسی فعال است ✓" to listOf(
        "Accessibility service is on ✓",
        "Bedienungshilfe aktiv ✓",
        "접근성 서비스 활성화됨 ✓",
        "アクセシビリティ有効 ✓"
    ),
    "برای این قابلیت، «سرویس دسترسی» باید فعال شود." to listOf(
        "Accessibility service must be enabled for this feature.",
        "Für diese Funktion muss die Bedienungshilfe aktiviert sein.",
        "이 기능을 사용하려면 접근성 서비스를 활성화해야 합니다.",
        "この機能にはアクセシビリティサービスが必要です。"
    ),
    "باز کردن تنظیمات دسترسی" to listOf(
        "Open accessibility settings",
        "Bedienungshilfen öffnen",
        "접근성 설정 열기",
        "アクセシビリティ設定を開く"
    ),
    "بررسی مجدد" to listOf("Re-check", "Erneut prüfen", "다시 확인", "再確認"),
    "VPN با پروفایل و سرور فعالِ فعلی روشن می‌شود." to listOf(
        "VPN connects with the current active profile and server.",
        "VPN verbindet mit dem aktuell aktiven Profil und Server.",
        "현재 활성 프로필과 서버로 VPN이 연결됩니다.",
        "現在のアクティブなプロファイルとサーバーでVPNに接続します。"
    ),

    // عمومی
    "کپی" to listOf("Copy", "Kopieren", "복사", "コピー"),
    "فهمیدم" to listOf("Got it", "Verstanden", "확인", "了解"),
    "راهنمای اشتراک VPN روی هات‌اسپات" to listOf(
        "Hotspot VPN guide",
        "Hotspot-VPN-Anleitung",
        "핫스팟 VPN 안내",
        "ホットスポットVPNガイド"
    ),
    "در حال دریافت سرورها…" to listOf("Fetching servers…", "Server werden geladen…", "서버 불러오는 중…", "サーバー取得中…"),
    "در حال دریافت…" to listOf("Fetching…", "Laden…", "가져오는 중…", "取得中…"),
    "در حال تست پینگ…" to listOf("Testing ping…", "Ping wird getestet…", "핑 테스트 중…", "Pingテスト中…"),
    "در حال خواندن آمار…" to listOf("Reading stats…", "Statistiken werden gelesen…", "통계 읽는 중…", "統計を読み込み中…"),
    "هنوز مصرفی ثبت نشده" to listOf("No usage recorded yet", "Noch keine Nutzung", "아직 사용 기록 없음", "使用記録なし"),
    "اعطای دسترسی" to listOf("Grant access", "Zugriff gewähren", "권한 부여", "アクセスを許可"),

    // پیام‌ها
    "اول یک سرور انتخاب کن" to listOf("Select a server first", "Wähle zuerst einen Server", "먼저 서버를 선택하세요", "先にサーバーを選択"),
    "اینترنت گوشی وصل نیست — اول وای‌فای یا دیتا را روشن کن" to listOf(
        "No internet — turn on Wi-Fi or mobile data",
        "Kein Internet — WLAN oder mobile Daten einschalten",
        "인터넷 없음 — Wi-Fi 또는 데이터를 켜세요",
        "インターネットなし — Wi-Fiまたはデータをオン"
    ),
    "اینترنت گوشی وصل نیست — پینگ امکان‌پذیر نیست" to listOf(
        "No internet — ping unavailable",
        "Kein Internet — Ping nicht möglich",
        "인터넷 없음 — 핑 불가",
        "インターネットなし — Ping不可"
    ),
    "این لینک کانفیگ معتبر نیست" to listOf("Invalid config link", "Ungültiger Konfigurationslink", "잘못된 구성 링크", "無効な設定リンク"),
    "هیچ سرور معتبری توی این لینک پیدا نشد" to listOf(
        "No valid servers found in this link",
        "Keine gültigen Server gefunden",
        "유효한 서버를 찾을 수 없음",
        "有効なサーバーが見つかりません"
    ),
    "این کانفیگ قبلاً اضافه شده بود" to listOf(
        "This config was already added",
        "Diese Konfiguration existiert bereits",
        "이미 추가된 구성입니다",
        "この設定は既に追加されています"
    ),
    "کانفیگ اضافه و انتخاب شد" to listOf(
        "Config added and selected",
        "Konfiguration hinzugefügt und ausgewählt",
        "구성이 추가되고 선택됨",
        "設定を追加して選択しました"
    ),
    "اتصال برقرار شد ولی دیتا رد نمی‌شود — سرور یا کانفیگ را چک کن" to listOf(
        "Connected but no data — check server/config",
        "Verbunden, aber keine Daten — Server/Konfiguration prüfen",
        "연결됨, 데이터 없음 — 서버/구성 확인",
        "接続済みだがデータなし — サーバー/設定を確認"
    ),
    "اتصال برقرار نشد — دوباره تلاش کن" to listOf(
        "Connection failed — try again",
        "Verbindung fehlgeschlagen — erneut versuchen",
        "연결 실패 — 다시 시도",
        "接続失敗 — 再試行"
    ),
    "اتصال قطع شد" to listOf("Disconnected", "Getrennt", "연결 해제됨", "切断しました"),
    "اجازه‌ی نصب اپ‌ها را بده و دوباره تلاش کن" to listOf(
        "Allow app installs and try again",
        "App-Installation erlauben und erneut versuchen",
        "앱 설치를 허용하고 다시 시도",
        "アプリのインストールを許可して再試行"
    ),
    "دانلود ناموفق بود — دوباره تلاش کن" to listOf(
        "Download failed — try again",
        "Download fehlgeschlagen — erneut versuchen",
        "다운로드 실패 — 다시 시도",
        "ダウンロード失敗 — 再試行"
    ),
    "لطفاً یک لینک معتبر وارد کن" to listOf(
        "Please enter a valid link",
        "Bitte einen gültigen Link eingeben",
        "유효한 링크를 입력하세요",
        "有効なリンクを入力してください"
    ),
    "بروزرسانی این پروفایل" to listOf(
        "Refresh this profile",
        "Dieses Profil aktualisieren",
        "이 프로필 새로고침",
        "このプロファイルを更新"
    ),
    "بستن سرورهای این پروفایل" to listOf(
        "Close servers of this profile",
        "Server dieses Profils schließen",
        "이 프로필의 서버 닫기",
        "このプロファイルのサーバーを閉じる"
    ),
    "باز کردن سرورهای این پروفایل" to listOf(
        "Open servers of this profile",
        "Server dieses Profils öffnen",
        "이 프로필의 서버 열기",
        "このプロファイルのサーバーを開く"
    ),
    "سال نو مبارک! 🎉" to listOf(
        "Happy New Year! 🎉",
        "Frohes neues Jahr! 🎉",
        "새해 복 많이 받으세요! 🎉",
        "あけましておめでとうございます！🎉"
    ),
    "سال نو میلادی مبارک! سالی پر از سلامتی، آرامش و اتصال پایدار برایت آرزو می‌کنیم. ❄️" to listOf(
        "Happy Gregorian New Year! Wishing you a year full of health, peace and a stable connection. ❄️",
        "Frohes neues Jahr! Wir wünschen dir ein Jahr voller Gesundheit, Ruhe und einer stabilen Verbindung. ❄️",
        "새해 복 많이 받으세요! 건강과 평안, 안정적인 연결이 가득한 한 해가 되길 바랍니다. ❄️",
        "あけましておめでとうございます！健康と安心、安定した接続に満ちた一年になりますように。❄️"
    ),
    "باشه، ممنون" to listOf(
        "Okay, thanks",
        "Okay, danke",
        "알겠어요, 감사합니다",
        "わかりました、ありがとう"
    )
)

fun translateText(text: String, lang: AppLanguage): String {
    if (lang == AppLanguage.FA) return text
    val idx = when (lang) {
        AppLanguage.EN -> 0
        AppLanguage.DE -> 1
        AppLanguage.KO -> 2
        AppLanguage.JA -> 3
        AppLanguage.FA -> return text
    }
    TRANSLATIONS[text]?.let { return it.getOrElse(idx) { text } }

    // الگوهای پویا
    Regex("^(\\d+) سرور$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "$n servers"
            AppLanguage.DE -> "$n Server"
            AppLanguage.KO -> "${n}개 서버"
            AppLanguage.JA -> "${n}サーバー"
            else -> text
        }
    }
    Regex("^(\\d+) کانفیگ$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "$n configs"
            AppLanguage.DE -> "$n Konfigurationen"
            AppLanguage.KO -> "${n}개 구성"
            AppLanguage.JA -> "${n}設定"
            else -> text
        }
    }
    Regex("^پروفایل (\\d+)$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Profile $n"
            AppLanguage.DE -> "Profil $n"
            AppLanguage.KO -> "프로필 $n"
            AppLanguage.JA -> "プロファイル $n"
            else -> text
        }
    }
    Regex("^نسخه ([\\d.]+)$").find(text)?.let { m ->
        val v = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Version $v"
            AppLanguage.DE -> "Version $v"
            AppLanguage.KO -> "버전 $v"
            AppLanguage.JA -> "バージョン $v"
            else -> text
        }
    }
    Regex("^اشتراک‌گذاری (.+)$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Share $n"
            AppLanguage.DE -> "$n teilen"
            AppLanguage.KO -> "$n 공유"
            AppLanguage.JA -> "$n を共有"
            else -> text
        }
    }
    Regex("^نسخه فعلی: (.+)$").find(text)?.let { m ->
        val v = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Current version: $v"
            AppLanguage.DE -> "Aktuelle Version: $v"
            AppLanguage.KO -> "현재 버전: $v"
            AppLanguage.JA -> "現在のバージョン: $v"
            else -> text
        }
    }
    Regex("^دانلود و نصب (.+)$").find(text)?.let { m ->
        val v = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Download & install $v"
            AppLanguage.DE -> "$v herunterladen & installieren"
            AppLanguage.KO -> "$v 다운로드 및 설치"
            AppLanguage.JA -> "$v をダウンロードしてインストール"
            else -> text
        }
    }
    Regex("^در حال دانلود… (\\d+)%$").find(text)?.let { m ->
        val p = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Downloading… $p%"
            AppLanguage.DE -> "Wird heruntergeladen… $p%"
            AppLanguage.KO -> "다운로드 중… $p%"
            AppLanguage.JA -> "ダウンロード中… $p%"
            else -> text
        }
    }
    Regex("^بهترین سرور: (.+)$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Best server: $n"
            AppLanguage.DE -> "Bester Server: $n"
            AppLanguage.KO -> "최고 서버: $n"
            AppLanguage.JA -> "最適サーバー: $n"
            else -> text
        }
    }
    Regex("^اتصال افتاد؛ سرور جایگزین \\((.+)\\) را برایت انتخاب کردم$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Connection dropped; I picked a replacement server ($n) for you"
            AppLanguage.DE -> "Verbindung unterbrochen; ich habe einen Ersatzserver ($n) für dich ausgewählt"
            AppLanguage.KO -> "연결이 끊어졌습니다; 대체 서버($n)를 선택했습니다"
            AppLanguage.JA -> "接続が途切れました。代替サーバー（$n）を選択しました"
            else -> text
        }
    }
    Regex("^اتصال برقرار شد؛ سرور (.+)$").find(text)?.let { m ->
        val n = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Reconnected on server $n"
            AppLanguage.DE -> "Verbindung über Server $n wiederhergestellt"
            AppLanguage.KO -> "서버 ${n}으로 재연결되었습니다"
            AppLanguage.JA -> "サーバー $n で接続を復旧しました"
            else -> text
        }
    }
    Regex("^پینگ: (\\d+) ms$").find(text)?.let { m ->
        val v = m.groupValues[1]
        return when (lang) {
            AppLanguage.EN -> "Ping: $v ms"
            AppLanguage.DE -> "Ping: $v ms"
            AppLanguage.KO -> "핑: $v ms"
            AppLanguage.JA -> "Ping: $v ms"
            else -> text
        }
    }
    return text
}

/**
 * جایگزین Text متریال: متن فارسی را قبل از نمایش به زبان جاری ترجمه می‌کند.
 * بقیه‌ی فایل‌ها import متریال Text را حذف کرده‌اند تا این تابع استفاده شود.
 */
@Composable
fun Text(
    text: String,
    modifier: Modifier = Modifier,
    color: Color = Color.Unspecified,
    fontSize: TextUnit = TextUnit.Unspecified,
    fontStyle: FontStyle? = null,
    fontWeight: FontWeight? = null,
    fontFamily: FontFamily? = null,
    letterSpacing: TextUnit = TextUnit.Unspecified,
    textDecoration: TextDecoration? = null,
    textAlign: TextAlign? = null,
    lineHeight: TextUnit = TextUnit.Unspecified,
    overflow: TextOverflow = TextOverflow.Clip,
    softWrap: Boolean = true,
    maxLines: Int = Int.MAX_VALUE,
    minLines: Int = 1,
    onTextLayout: ((TextLayoutResult) -> Unit)? = null,
    style: TextStyle = LocalTextStyle.current
) {
    val lang = Localization.language.value
    MaterialText(
        text = translateText(text, lang),
        modifier = modifier,
        color = color,
        fontSize = fontSize,
        fontStyle = fontStyle,
        fontWeight = fontWeight,
        fontFamily = fontFamily,
        letterSpacing = letterSpacing,
        textDecoration = textDecoration,
        textAlign = textAlign,
        lineHeight = lineHeight,
        overflow = overflow,
        softWrap = softWrap,
        maxLines = maxLines,
        minLines = minLines,
        onTextLayout = onTextLayout,
        style = style
    )
}
