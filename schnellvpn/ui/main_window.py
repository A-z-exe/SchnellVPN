"""Main window for the Windows client."""

from __future__ import annotations

import html
import sys
import threading
import time
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QObject, QEvent, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSystemTrayIcon,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core import admin, newyear, notices, speedstats, subscription, updater
from ..core.client import TunnelClient
from ..core.delay import measure_delays
from ..core.links import endpoint_of
from ..core.models import VpnServer
from ..core.links import national_compatible
from ..core.netprobe import (
    HEAVY_TIMEOUT_MS,
    network_mode,
    ping_all,
    probe_heavy,
    probe_https_proxy,
    probe_with_latency,
)
from ..core.runner import XrayProcess, find_binary, is_admin
from ..core.selection import rank_servers
from ..core.store import Store
from .dialogs import (
    AboutDialog,
    BuyDialog,
    EditProfileDialog,
    EditServerDialog,
    ImportDialog,
    LogsDialog,
    SettingsDialog,
    ShareDialog,
)
from .happ_widgets import Backdrop, PowerButton, ServerItemDelegate
from .i18n import LANGS, RTL_LANGS, t
from .speedchart import SpeedChart
from .theme import (
    ACCENT,
    ACCENT_DARK,
    ACCENT_SOFT,
    DANGER,
    SUCCESS,
    WARN,
    app_icon,
    connected_icon,
    gauge_icon,
    gear_icon,
    more_icon,
    plus_icon,
    refresh_icon,
    stylesheet,
    sun_icon,
    moon_icon,
)

STATE_IDLE = "idle"
STATE_CONNECTING = "connecting"
STATE_CONNECTED = "connected"
STATE_DISCONNECTING = "disconnecting"
STATE_RECONNECTING = "reconnecting"

LANG_NAMES = {"fa": "فارسی", "en": "English", "de": "Deutsch"}
CHANNEL_URL = "https://t.me/SchnellVPN"
CHECKOUT_URL = "https://a-z-exe.github.io/SchnellVPN/checkout.html"

# A single failed probe is usually a blip, and mobile/VPN links often stall a
# single request. Tolerate several missed cycles before restarting the tunnel:
# the monitor runs every 20s by default, so 4 misses is ~80s of trouble.
# Always-on mode keeps retrying with a capped backoff; the bounded mode gives
# up after the first three steps.
MAX_MONITOR_FAILURES = 4
RECONNECT_DELAYS = (2, 5, 10, 20, 30)


class Task(QObject):
    """Runs a callable in a daemon thread and delivers the result to the UI."""

    ok = Signal(object)
    err = Signal(object)

    def __init__(self, fn: Callable[[], object], parent: Optional[QObject] = None):
        super().__init__(parent)
        self._fn = fn

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            result = self._fn()
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            try:
                self.err.emit(exc)
            except RuntimeError:
                # The window went away while this ran; the result is dropped.
                return
            return
        try:
            self.ok.emit(result)
        except RuntimeError:
            pass  # UI destroyed mid-task; nothing left to deliver to


class _UpdateProgressDialog(QDialog):
    """Modal progress window over the main app during an update download."""

    cancelled = Signal()

    def __init__(self, parent, version: str):
        super().__init__(parent)
        self._lang = parent.lang
        self.setWindowTitle(t(self._lang, "downloading_update", version=version))
        self.setModal(True)
        self.setFixedSize(400, 150)
        layout = QVBoxLayout(self)
        self._label = QLabel(
            t(self._lang, "downloading_update_progress", version=version, percent=0),
            self,
        )
        layout.addWidget(self._label)
        self._bar = QProgressBar(self)
        self._bar.setRange(0, 100)
        layout.addWidget(self._bar)
        self._cancel = QPushButton(t(self._lang, "cancel"), self)
        self._cancel.clicked.connect(self._on_cancel)
        layout.addWidget(self._cancel)

    def set_progress(self, percent: int, done: int, total: int) -> None:
        self._bar.setValue(max(0, min(100, int(percent))))
        self._label.setText(
            t(self._lang, "downloading_update_progress", version="", percent=percent)
        )

    def _on_cancel(self) -> None:
        self._cancel.setEnabled(False)
        self.cancelled.emit()


class MainWindow(QMainWindow):
    # Download progress arrives from a worker thread; a queued signal keeps the
    # label update on the UI thread.
    update_progress = Signal(object)

    def __init__(self, store: Store, data_dir: Path):
        super().__init__()
        self.store = store
        self.data_dir = Path(data_dir)
        self.lang = self.store.get_setting("language", "fa")
        self.client = TunnelClient(self.data_dir)
        self.state = STATE_IDLE
        self.current_server: Optional[VpnServer] = None
        self.pings: dict[int, Optional[int]] = {}
        self.delays: dict[int, Optional[int]] = {}
        self.connected_at: Optional[float] = None
        self._busy = False
        self._monitoring = False
        self._monitor_failures = 0
        self._flow_warning = False
        self._tun_fallback = False
        self._stats_warned = False
        self._recovering = False
        self._trader_blocked = False
        self._reconnect_attempt = 0
        self._failed_servers: set[int] = set()
        self._conn_seq = 0
        self._quitting = False
        self._tray_hint_shown = False
        self._tasks: list[Task] = []
        self._events: deque[str] = deque(maxlen=400)
        self._speed_prev: Optional[tuple[int, int]] = None
        self._speed_prev_at: Optional[float] = None
        self._speed_pending = False
        self._last_rates: Optional[tuple[float, float]] = None
        self._pending_update: Optional[updater.UpdateInfo] = None
        self._installing = False
        self._download_percent = -1
        self._update_dialog = None
        self._cancel_update = False
        self._address_cache: dict[str, str] = {}
        self._sort_column = -1
        self._sort_desc = False
        self._notices_checked = False
        self._pending_notices: list[notices.Notice] = []
        self._notice_box: Optional[QMessageBox] = None

        self.setWindowTitle("SchnellVPN")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(720, 520)
        self.resize(840, 680)

        self._build_ui()
        self._build_tray()
        self._timers = {
            "uptime": QTimer(self),
            "monitor": QTimer(self),
            "speed": QTimer(self),
        }
        self._timers["uptime"].timeout.connect(self._update_uptime)
        self._timers["monitor"].timeout.connect(self._monitor_tick)
        self._timers["speed"].timeout.connect(self._speed_tick)
        self._timers["uptime"].start(1000)
        self.update_progress.connect(self._update_progress_changed, Qt.QueuedConnection)

        self._populate_profiles()
        self.refresh_table()
        self._sort_servers()
        self.apply_language(self.lang, persist=False)
        self._log(f"data dir: {self.data_dir}")
        self._update_engine_chip()
        self._network_mode = "open"
        self._national_notified = False
        QTimer.singleShot(0, self._detect_network_mode)
        QTimer.singleShot(600, self._maybe_show_new_year_greeting)

    # ------------------------------------------------------------------ layout

    def _build_ui(self) -> None:
        root = Backdrop()
        self._backdrop = root
        self._backdrop.set_new_year(newyear.is_new_year_season())
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 14, 22, 12)
        outer.setSpacing(6)

        outer.addLayout(self._build_header())
        outer.addLayout(self._build_hero())
        outer.addWidget(self._build_sheet(), 1)
        outer.addLayout(self._build_footer())

    def _build_header(self) -> QHBoxLayout:
        """Minimal Happ-style top bar: gear/theme on the leading side, '+' on the trailing side."""
        row = QHBoxLayout()
        row.setSpacing(4)

        left = QHBoxLayout()
        left.setSpacing(2)
        self.settings_button = QToolButton()
        self.settings_button.setObjectName("ghost")
        self.settings_button.setIconSize(QSize(22, 22))
        self.settings_button.clicked.connect(self._open_settings)
        left.addWidget(self.settings_button)

        self.theme_button = QToolButton()
        self.theme_button.setObjectName("ghost")
        self.theme_button.clicked.connect(self._toggle_theme)
        left.addWidget(self.theme_button)
        left.addStretch(1)

        self.title_label = QLabel("SchnellVPN", self)
        self.title_label.setObjectName("title")
        self.title_label.setAlignment(Qt.AlignCenter)
        center = QHBoxLayout()
        center.addStretch(1)
        center.addWidget(self.title_label)
        center.addStretch(1)

        right = QHBoxLayout()
        right.setSpacing(2)
        right.addStretch(1)

        self.add_sub_button = QToolButton()
        self.add_sub_button.setObjectName("ghost")
        self.add_sub_button.setIconSize(QSize(24, 24))
        self.add_sub_button.setPopupMode(QToolButton.InstantPopup)
        sub_menu = QMenu(self.add_sub_button)
        self.add_clipboard_action = sub_menu.addAction(t(self.lang, "add_from_clipboard"))
        self.add_clipboard_action.triggered.connect(self._add_from_clipboard)
        self.add_manual_action = sub_menu.addAction(t(self.lang, "add_manual"))
        self.add_manual_action.triggered.connect(self._import_servers)
        self.add_sub_button.setMenu(sub_menu)
        right.addWidget(self.add_sub_button)

        self.lang_button = QToolButton()
        self.lang_button.setText(LANG_NAMES.get(self.lang, "FA").upper())
        self.lang_button.setPopupMode(QToolButton.InstantPopup)
        lang_menu = QMenu(self.lang_button)
        for code, name in LANG_NAMES.items():
            action = lang_menu.addAction(name)
            action.triggered.connect(lambda _checked=False, c=code: self.apply_language(c))
        self.lang_button.setMenu(lang_menu)
        self.lang_button.setVisible(False)
        right.addWidget(self.lang_button)

        row.addLayout(left, 1)
        row.addLayout(center, 0)
        row.addLayout(right, 1)

        # Kept as attributes because apply_language() updates them; the Happ
        # layout keeps the header minimal so they are not shown.
        self.subtitle_label = QLabel(self)
        self.subtitle_label.setObjectName("subtitle")
        self.subtitle_label.setVisible(False)
        self.section_label = QLabel(self)
        self.section_label.setObjectName("section")
        self.section_label.setVisible(False)
        self._refresh_header_icons()
        return row

    def _build_hero(self) -> QVBoxLayout:
        """Centered circular power hero with a compact status line underneath."""
        hero = QVBoxLayout()
        hero.setContentsMargins(0, 8, 0, 4)
        hero.setSpacing(2)

        self.connect_button = PowerButton()
        self.connect_button.clicked.connect(self._connect_clicked)
        self.power_button = self.connect_button
        hero.addWidget(self.connect_button, 0, Qt.AlignHCenter)

        status_row = QHBoxLayout()
        status_row.setSpacing(6)
        status_row.addStretch(1)
        self.status_dot = QLabel("\u25cf")
        self.status_dot.setStyleSheet(f"color: {ACCENT}; font-size: 11px;")
        status_row.addWidget(self.status_dot)
        self.status_label = QLabel()
        self.status_label.setObjectName("status")
        self.status_label.setAlignment(Qt.AlignCenter)
        status_row.addWidget(self.status_label)
        status_row.addStretch(1)
        hero.addLayout(status_row)
        return hero

    def _build_sheet(self) -> QFrame:
        """Rounded bottom sheet: profile header, metrics row, server list, hint."""
        sheet = QFrame()
        sheet.setObjectName("sheet")
        layout = QVBoxLayout(sheet)
        layout.setContentsMargins(18, 12, 18, 10)
        layout.setSpacing(6)

        # --- Profile header: combo | refresh | ping | kebab ---
        header_row = QHBoxLayout()
        header_row.setSpacing(4)

        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("profileCombo")
        self.profile_combo.setMinimumWidth(160)
        self.profile_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        header_row.addWidget(self.profile_combo, 1)

        self.refresh_button = QToolButton()
        self.refresh_button.setObjectName("sheetAction")
        self.refresh_button.setIconSize(QSize(20, 20))
        self.refresh_button.clicked.connect(self._refresh_subscriptions)
        header_row.addWidget(self.refresh_button)

        self.ping_button = QToolButton()
        self.ping_button.setObjectName("sheetAction")
        self.ping_button.setIconSize(QSize(20, 20))
        self.ping_button.clicked.connect(self._ping_all)
        header_row.addWidget(self.ping_button)

        self.more_button = QToolButton()
        self.more_button.setObjectName("sheetAction")
        self.more_button.setIconSize(QSize(20, 20))
        self.more_button.setPopupMode(QToolButton.InstantPopup)
        more_menu = QMenu(self.more_button)

        self.ping_action = more_menu.addAction(t(self.lang, "test_ping"))
        self.ping_action.triggered.connect(self._ping_all)

        self.delay_action = more_menu.addAction(t(self.lang, "test_delay"))
        self.delay_action.triggered.connect(self._test_delays)

        more_menu.addSeparator()

        self.sort_ping_action = more_menu.addAction(t(self.lang, "sort_ping"))
        self.sort_ping_action.triggered.connect(lambda: self._on_header_clicked(3))
        self.sort_delay_action = more_menu.addAction(t(self.lang, "sort_delay"))
        self.sort_delay_action.triggered.connect(lambda: self._on_header_clicked(4))

        more_menu.addSeparator()

        self.logs_action = more_menu.addAction(t(self.lang, "logs"))
        self.logs_action.triggered.connect(self._open_logs)

        self.share_action = more_menu.addAction(t(self.lang, "share"))
        self.share_action.triggered.connect(self._share_profile)

        more_menu.addSeparator()

        # Update check now lives in the kebab menu as a QAction; the enabled
        # state is driven from the update flow (see _check_update et al.).
        self.update_action = more_menu.addAction(t(self.lang, "check_update"))
        self.update_action.triggered.connect(self._check_update)

        self.more_button.setMenu(more_menu)
        header_row.addWidget(self.more_button)
        layout.addLayout(header_row)

        # --- Metrics row: latency/uptime chips + speed readout + sparkline ---
        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self.delay_chip = QLabel()
        self.delay_chip.setObjectName("chip")
        self.delay_chip.setVisible(False)
        self.uptime_chip = QLabel()
        self.uptime_chip.setObjectName("chip")
        self.uptime_chip.setVisible(False)
        meta_row.addWidget(self.delay_chip)
        meta_row.addWidget(self.uptime_chip)
        meta_row.addStretch(1)

        self.speed_down_label = QLabel("\u2014")
        self.speed_down_label.setObjectName("meta")
        self.speed_up_label = QLabel("\u2014")
        self.speed_up_label.setObjectName("meta")
        meta_row.addWidget(self.speed_down_label)
        meta_row.addWidget(self.speed_up_label)

        self.speed_chart = SpeedChart()
        self.speed_chart.set_theme(self.store.get_setting("theme", "dark"))
        self.speed_chart.setVisible(False)
        self.speed_chart.setFixedSize(128, 46)
        meta_row.addWidget(self.speed_chart)
        layout.addLayout(meta_row)

        # --- Server list (Happ-style rows painted by the delegate) ---
        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setAlternatingRowColors(False)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setFocusPolicy(Qt.StrongFocus)
        self.tree.setMouseTracking(True)
        self.tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        # Fullscreen: the styled scrollbar can vanish from the layout, making
        # the server list impossible to scroll. Keep it always visible.
        self.tree.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2, 3, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
            self.tree.setColumnHidden(column, True)
        header.setHighlightSections(False)
        header.setSectionsClickable(True)
        header.sectionClicked.connect(self._on_header_clicked)
        header.setVisible(False)
        self._delegate = ServerItemDelegate(self.tree)
        self._delegate.set_theme(self.store.get_setting("theme", "dark"))
        self.tree.setItemDelegateForColumn(0, self._delegate)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._table_menu)
        self.tree.itemDoubleClicked.connect(self._row_activated)
        self.tree.installEventFilter(self)
        self.tree.itemExpanded.connect(self._on_profile_expanded)
        self.tree.itemCollapsed.connect(self._on_profile_collapsed)
        self._collapsed_profiles: set[int] = set()
        layout.addWidget(self.tree, 1)

        self.empty_label = QLabel()
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.setObjectName("hint")
        self.empty_label.setTextFormat(Qt.RichText)
        self.empty_label.setOpenExternalLinks(True)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label, 1)

        self.hint_label = QLabel()
        self.hint_label.setObjectName("hint")
        self.hint_label.setWordWrap(True)
        layout.addWidget(self.hint_label)

        return sheet

    def _share_profile(self) -> None:
        profile = self.store.profile
        if profile.subscription_urls:
            text = "\n".join(profile.subscription_urls)
        else:
            server = next(
                (
                    s
                    for s in profile.servers
                    if s.id == profile.selected_server_id and not s.is_info
                ),
                next((s for s in profile.servers if not s.is_info), None),
            )
            text = server.link if server else ""
        if not text:
            self._set_hint(t(self.lang, "share_empty"))
            return
        ShareDialog(self.lang, text, copied_key="share_copied", parent=self).exec()

    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        self.network_chip = QLabel()
        self.network_chip.setObjectName("chip")
        row.addWidget(self.network_chip)
        self.proxy_chip = QLabel()
        self.proxy_chip.setObjectName("chip")
        row.addWidget(self.proxy_chip)
        self.engine_chip = QLabel()
        self.engine_chip.setObjectName("chip")
        row.addWidget(self.engine_chip)
        row.addStretch(1)

        self.buy_button = QPushButton()
        self.buy_button.setObjectName("buy")
        self.buy_button.clicked.connect(self._buy_subscription)
        row.addWidget(self.buy_button)
        # Store builds must not sell subscriptions through the external
        # checkout (store payments policy); the GitHub exe keeps the button.
        if updater.is_store_packaged():
            self.buy_button.hide()

        self.footer_version = QLabel(f"v{__version__}")
        self.footer_version.setObjectName("version")
        row.addWidget(self.footer_version)
        return row

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        menu = QMenu()
        self.tray_show_action = menu.addAction("")
        self.tray_show_action.triggered.connect(self._show_window)
        self.tray_connect_action = menu.addAction("")
        self.tray_connect_action.triggered.connect(self._connect_clicked)
        menu.addSeparator()
        self.tray_about_action = menu.addAction("")
        self.tray_about_action.triggered.connect(self._open_about)
        self.tray_quit_action = menu.addAction("")
        self.tray_quit_action.triggered.connect(self._quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        # Headless/offscreen sessions have no tray host; registering one there
        # only leaves a StatusNotifier connection that crashes Qt at shutdown.
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    # ------------------------------------------------------------------ i18n

    def apply_language(self, lang: str, persist: bool = True) -> None:
        self.lang = lang if lang in RTL_LANGS or lang in ("en", "de") else "en"
        app = QApplication.instance()
        if app:
            app.setLayoutDirection(
                Qt.RightToLeft
                if self.lang in RTL_LANGS
                else Qt.LeftToRight
            )
            rtl = self.lang in RTL_LANGS
            if sys.platform == "win32":
                families = ["Tahoma"] if rtl else ["Segoe UI"]
            else:
                families = (
                    ["Vazirmatn", "Noto Sans Arabic", "Noto Sans", "DejaVu Sans"]
                    if rtl
                    else ["Noto Sans", "DejaVu Sans", "Liberation Sans"]
                )
            font = QFont(families[0])
            if hasattr(font, "setFamilies"):
                font.setFamilies(families)
            font.setPointSizeF(9.5)
            app.setFont(font)
        if persist:
            self.store.set_setting("language", self.lang)
        self.lang_button.setText(self.lang.upper())

        self.subtitle_label.setText(t(self.lang, "tagline"))
        self.title_label.setToolTip(t(self.lang, "tagline"))
        self.section_label.setText(t(self.lang, "servers").upper())
        self.add_sub_button.setToolTip(t(self.lang, "add_subscription"))
        self.add_sub_button.setAccessibleName(t(self.lang, "add_subscription"))
        self.add_clipboard_action.setText(t(self.lang, "add_from_clipboard"))
        self.add_manual_action.setText(t(self.lang, "add_manual"))
        self.refresh_button.setToolTip(t(self.lang, "refresh_subscription_hint"))
        self.refresh_button.setAccessibleName(t(self.lang, "refresh_subscription"))
        self.ping_button.setToolTip(t(self.lang, "test_ping"))
        self.ping_button.setAccessibleName(t(self.lang, "test_ping"))
        self.more_button.setToolTip(t(self.lang, "more_actions"))
        self.more_button.setAccessibleName(t(self.lang, "more_actions"))

        # Kebab menu actions
        self.ping_action.setText(t(self.lang, "test_ping"))
        self.delay_action.setText(t(self.lang, "test_delay"))
        self.sort_ping_action.setText(t(self.lang, "sort_ping"))
        self.sort_delay_action.setText(t(self.lang, "sort_delay"))
        self.logs_action.setText(t(self.lang, "logs"))
        self.share_action.setText(t(self.lang, "share"))
        self.update_action.setText(t(self.lang, "check_update"))
        self.update_action.setToolTip(f"{t(self.lang, 'check_update')} \u00b7 v{__version__}")

        self.buy_button.setText(t(self.lang, "buy"))
        self.settings_button.setToolTip(t(self.lang, "settings"))
        self.theme_button.setToolTip(t(self.lang, "theme"))
        self.speed_down_label.setToolTip(t(self.lang, "download"))
        self.speed_up_label.setToolTip(t(self.lang, "upload"))
        if self._last_rates:
            self.speed_down_label.setText(
                f"{t(self.lang, 'download')}: {speedstats.format_rate(self._last_rates[0])}"
            )
            self.speed_up_label.setText(
                f"{t(self.lang, 'upload')}: {speedstats.format_rate(self._last_rates[1])}"
            )
        else:
            self.speed_down_label.setText(f"{t(self.lang, 'download')}: \u2014")
            self.speed_up_label.setText(f"{t(self.lang, 'upload')}: \u2014")
        self.tree.setHeaderLabels(
            [
                t(self.lang, "name"),
                t(self.lang, "address"),
                t(self.lang, "type"),
                t(self.lang, "ping"),
                t(self.lang, "delay"),
            ]
        )
        self._align_headers()
        self._update_empty_label()
        self.tray_show_action.setText(t(self.lang, "show"))
        self.tray_about_action.setText(t(self.lang, "about"))
        self.tray_quit_action.setText(t(self.lang, "quit"))
        self._update_theme_button()
        self._render_state()
        self._update_network_chip()
        self._update_proxy_chip()
        if hasattr(self, "engine_chip"):
            self._update_engine_chip()
        self.refresh_table()

    def _align_headers(self) -> None:
        # AlignLeft is leading; Qt mirrors it automatically in RTL layouts.
        for column in range(5):
            item = self.tree.headerItem()
            if item is None:
                continue
            alignment = (
                Qt.AlignCenter
                if column in (2, 3, 4)
                else Qt.AlignLeft | Qt.AlignVCenter
            )
            item.setTextAlignment(column, alignment)

    def _update_theme_button(self) -> None:
        theme = self.store.get_setting("theme", "dark")
        self.theme_button.setIcon(
            QIcon(
                (sun_icon if theme == "dark" else moon_icon)(
                    20, QColor("#EDEDFF") if theme == "dark" else QColor("#2E2E6A")
                )
            )
        )
        self._refresh_header_icons()

    def _refresh_header_icons(self) -> None:
        dark = self.store.get_setting("theme", "dark") == "dark"
        color = QColor("#EDEDFF") if dark else QColor("#2E2E6A")
        if hasattr(self, "settings_button"):
            self.settings_button.setIcon(QIcon(gear_icon(22, color)))
        if hasattr(self, "add_sub_button"):
            self.add_sub_button.setIcon(QIcon(plus_icon(24, color)))
        if hasattr(self, "refresh_button"):
            self.refresh_button.setIcon(QIcon(refresh_icon(20, color)))
        if hasattr(self, "ping_button"):
            self.ping_button.setIcon(QIcon(gauge_icon(20, color)))
        if hasattr(self, "more_button"):
            self.more_button.setIcon(QIcon(more_icon(20, color)))

    def _update_empty_label(self) -> None:
        if not hasattr(self, "empty_label"):
            return
        dark = self.store.get_setting("theme", "dark") == "dark"
        link_color = ACCENT_SOFT if dark else ACCENT_DARK
        self.empty_label.setText(
            f"{html.escape(t(self.lang, 'servers_empty'))}<br>"
            f"{html.escape(t(self.lang, 'servers_empty_hint'))}<br><br>"
            f'<a href="{CHANNEL_URL}" style="color: {link_color};">'
            f"{html.escape(t(self.lang, 'channel_hint'))}</a>"
        )

    def _toggle_theme(self) -> None:
        theme = "light" if self.store.get_setting("theme", "dark") == "dark" else "dark"
        self.store.set_setting("theme", theme)
        self._apply_stylesheet()
        self._update_theme_button()

    def _apply_stylesheet(self) -> None:
        theme = self.store.get_setting("theme", "dark")
        app = QApplication.instance()
        if app:
            app.setStyleSheet(stylesheet(theme))
        if hasattr(self, "speed_chart"):
            self.speed_chart.set_theme(theme)
        if hasattr(self, "_backdrop"):
            self._backdrop.set_theme(theme)
        if hasattr(self, "_delegate"):
            self._delegate.set_theme(theme)
        if hasattr(self, "tree"):
            self.tree.viewport().update()
        self._refresh_header_icons()
        self._update_empty_label()

    # ------------------------------------------------------------------ profiles

    def _populate_profiles(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for profile in self.store.profiles:
            self.profile_combo.addItem(profile.name, profile.id)
        # The profile actions live inside the profile selector itself.
        self.profile_combo.insertSeparator(self.profile_combo.count())
        for key in ("add_from_clipboard", "add_manual", "edit_profile", "delete_profile"):
            self.profile_combo.addItem(f"   {t(self.lang, key)}", key)
        index = self.profile_combo.findData(self.store.current_profile_id)
        self.profile_combo.setCurrentIndex(max(0, index))
        self.profile_combo.blockSignals(False)

    def _sync_profile_combo(self) -> None:
        index = self.profile_combo.findData(self.store.current_profile_id)
        if index >= 0:
            self.profile_combo.blockSignals(True)
            self.profile_combo.setCurrentIndex(index)
            self.profile_combo.blockSignals(False)

    def _on_profile_changed(self, _index: int) -> None:
        data = self.profile_combo.currentData()
        if data is None:
            return
        if isinstance(data, str):
            # Restore the visible selection, then run the chosen action.
            QTimer.singleShot(0, self._sync_profile_combo)
            if data == "add_from_clipboard":
                self._add_from_clipboard()
            elif data == "add_manual":
                self._add_profile()
            elif data == "edit_profile":
                self._edit_current_profile()
            elif data == "delete_profile":
                self._delete_profile(self.store.current_profile_id)
            return
        profile_id = int(data)
        if self._trader_protected() and profile_id != self.store.current_profile_id:
            if not self._confirm_trader_release("trader_switch_confirm"):
                QTimer.singleShot(0, self._sync_profile_combo)
                return
        if self.state in (STATE_CONNECTED, STATE_RECONNECTING) or self._trader_blocked:
            self._trader_blocked = False
            self._disconnect_async(quiet=True)
        self.store.current_profile_id = profile_id
        self.store.save()
        self.current_server = None
        self.refresh_table()

    def _add_profile(self) -> None:
        """Manually add a profile (name + subscription URL)."""
        dialog = EditProfileDialog(self.lang, parent=self)
        if dialog.exec() != QDialog.Accepted:
            return
        name, url = dialog.values()
        profile = self.store.add_profile(name)
        if url:
            self.store.update_profile(profile.id, name, [url])
            self._fill_profile_from_url(profile.id, url)
        self._populate_profiles()
        self.refresh_table()

    def _buy_subscription(self) -> None:
        """In-app purchase: pick a plan, pay with crypto, auto-import the sub link."""
        if updater.is_store_packaged():
            self._set_hint(t(self.lang, "buy_store_unavailable"))
            return
        dialog = BuyDialog(
            self.lang,
            default_email=self.store.get_setting("buy_email", ""),
            resume_order_id=self.store.get_setting("buy_order", ""),
            parent=self,
        )
        code = dialog.exec()
        email = dialog.email_edit.text().strip()
        if email:
            self.store.set_setting("buy_email", email)
        if code == QDialog.Accepted and dialog.result_sub_link:
            self.store.set_setting("buy_order", "")
            title = dialog.result_plan_title or "SchnellVPN"
            profile = self.store.add_profile(title)
            self.store.update_profile(profile.id, title, [dialog.result_sub_link])
            self.store.current_profile_id = profile.id
            self.store.save()
            self._populate_profiles()
            self._sync_profile_combo()
            self._fill_profile_from_url(profile.id, dialog.result_sub_link)
            self._set_hint(t(self.lang, "buy_paid"))
        else:
            self.store.set_setting("buy_order", dialog.pending_order_id)

    def _add_from_clipboard(self) -> None:
        """Import whatever subscription/config links are on the clipboard."""
        text = QGuiApplication.clipboard().text().strip()
        if not text:
            self._set_hint(t(self.lang, "clipboard_empty"))
            return
        self._start_task(
            lambda: self._parse_import(text),
            self._import_done,
            lambda exc: self._set_hint(f"{t(self.lang, 'import_fail')}: {exc}"),
        )

    def _fill_profile_from_url(self, profile_id: int, url: str) -> None:
        def work() -> list[VpnServer]:
            return subscription.fetch(url)

        def done(servers: list[VpnServer]) -> None:
            if not servers:
                self._set_hint(t(self.lang, "refresh_failed"))
                return
            profile = next((p for p in self.store.profiles if p.id == profile_id), None)
            if profile is None:
                return
            ordered = sorted(servers, key=lambda s: (not s.pinned, s.name.lower()))
            for index, server in enumerate(ordered, 1):
                server.id = index
                server.source = url
            profile.servers = ordered
            first_real = next((s for s in ordered if not s.is_info), None)
            profile.selected_server_id = first_real.id if first_real else 0
            self.store.save()
            self._populate_profiles()
            self.current_server = profile.selected_server
            self.refresh_table()
            self._test_delays()

        self._start_task(
            work,
            done,
            lambda exc: self._set_hint(f"{t(self.lang, 'refresh_failed')}: {exc}"),
        )

    def _edit_current_profile(self) -> None:
        self._edit_profile(self.store.profile)

    def _edit_profile(self, profile) -> None:
        url = profile.subscription_urls[0] if profile.subscription_urls else ""
        dialog = EditProfileDialog(
            self.lang, profile.name, url, editing=True, parent=self
        )
        if dialog.exec() != QDialog.Accepted:
            return
        name, new_url = dialog.values()
        self.store.update_profile(profile.id, name, [new_url] if new_url else [])
        self._populate_profiles()
        self.refresh_table()

    def _delete_profile(self, profile_id: int) -> None:
        answer = QMessageBox.question(
            self,
            t(self.lang, "delete_profile"),
            t(self.lang, "delete_profile_confirm"),
        )
        if answer != QMessageBox.Yes:
            return
        if self._trader_protected() and not self._confirm_trader_release("trader_switch_confirm"):
            return
        if self.state in (STATE_CONNECTED, STATE_RECONNECTING) or self._trader_blocked:
            self._trader_blocked = False
            self._disconnect_async(quiet=True)
        self.store.delete_profile(profile_id)
        self._populate_profiles()
        self.current_server = None
        self.refresh_table()

    # ------------------------------------------------------------------ server tree

    def _server_item(self, profile_id: int, server: VpnServer) -> QTreeWidgetItem:
        item = QTreeWidgetItem()
        item.setText(0, f"{server.icon}  {server.name}")
        item.setData(0, Qt.UserRole, (profile_id, server.id))
        item.setData(0, Qt.UserRole + 1, "server")
        # Extra fields read by the Happ-style row delegate.
        item.setData(0, Qt.UserRole + 2, server.name)
        item.setData(0, Qt.UserRole + 3, server.icon)
        address = self._address_of(server.link)
        item.setText(1, address)
        item.setToolTip(0, f"{server.name}\n{address}\n{server.label}")
        item.setForeground(1, QColor("#7C8CA2"))
        item.setText(2, server.label)
        item.setForeground(2, QColor("#8496AC"))
        ping = self.pings.get(server.id)
        delay = self.delays.get(server.id)
        for column, value in ((3, ping), (4, delay)):
            item.setText(column, self._fmt_ms(value))
            item.setTextAlignment(column, Qt.AlignCenter)
            item.setForeground(column, self._ms_color(value))
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        return item

    def refresh_table(self) -> None:
        """Rebuild the grouped, collapsible list of every profile and its servers."""
        active = self.store.profile
        self.tree.blockSignals(True)
        self.tree.clear()
        total = 0
        for profile in self.store.profiles:
            total += len(profile.servers)
            group = QTreeWidgetItem(self.tree)
            is_active = profile.id == active.id
            mark = "  \u2713" if is_active else ""
            group.setText(0, f"{profile.name}{mark}  ({len(profile.servers)})")
            group.setData(0, Qt.UserRole, profile.id)
            group.setData(0, Qt.UserRole + 1, "profile")
            group.setData(0, Qt.UserRole + 2, is_active)
            group.setData(
                0,
                Qt.UserRole + 4,
                f"{t(self.lang, 'servers')}  \u00b7  {len(profile.servers)}"
                if is_active
                else f"{profile.name}  \u00b7  {len(profile.servers)}",
            )
            group.setForeground(0, QColor(ACCENT if is_active else "#93A6BF"))
            group.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            for server in profile.servers:
                group.addChild(self._server_item(profile.id, server))
            group.setExpanded(profile.id not in self._collapsed_profiles)
        self.tree.blockSignals(False)

        self.current_server = active.selected_server
        if self.current_server is not None:
            for index in range(self.tree.topLevelItemCount()):
                group = self.tree.topLevelItem(index)
                if group.data(0, Qt.UserRole) != active.id:
                    continue
                for child in range(group.childCount()):
                    server_item = group.child(child)
                    data = server_item.data(0, Qt.UserRole)
                    if data and data[1] == self.current_server.id:
                        self.tree.setCurrentItem(server_item)
                        break
                break

        self.empty_label.setVisible(total == 0)
        self.tree.setVisible(total > 0)
        self._render_state()

    def _on_profile_expanded(self, item: QTreeWidgetItem) -> None:
        if item.data(0, Qt.UserRole + 1) == "profile":
            self._collapsed_profiles.discard(int(item.data(0, Qt.UserRole)))

    def _on_profile_collapsed(self, item: QTreeWidgetItem) -> None:
        if item.data(0, Qt.UserRole + 1) == "profile":
            self._collapsed_profiles.add(int(item.data(0, Qt.UserRole)))

    def _find_server(self, profile_id: int, server_id: int) -> Optional[VpnServer]:
        profile = next((p for p in self.store.profiles if p.id == profile_id), None)
        if profile is None:
            return None
        return next((s for s in profile.servers if s.id == server_id), None)

    def _sort_servers(self) -> None:
        profile = self.store.profile
        if len(profile.servers) < 2:
            return

        def rank(server: VpnServer):
            value = self.delays.get(server.id)
            if value is None:
                value = self.pings.get(server.id)
            # `info.` servers stay pinned at the top regardless of latency.
            return (
                not server.pinned,
                value is None,
                value if value is not None else 0,
                server.name.lower(),
            )

        ordered = sorted(profile.servers, key=rank)
        # The automatic order below is by real delay when available, else by ping.
        column = 4 if any(self.delays.get(s.id) is not None for s in profile.servers) else 3
        self._show_sort_indicator(column, descending=False)
        if [server.id for server in ordered] == [server.id for server in profile.servers]:
            return
        profile.servers = ordered
        self.store.save()
        self.refresh_table()
        # After reordering, the previously-selected server may have shifted
        # position in the list but its ID stays valid; keep selection intact.
        if self.current_server is None:
            for srv in profile.servers:
                if srv.id == profile.selected_server_id and not srv.is_info:
                    self.current_server = srv
                    break

    def _on_header_clicked(self, column: int) -> None:
        # Only the latency columns carry a sortable value.
        if column not in (3, 4):
            return
        if self._sort_column == column:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_column = column
            self._sort_desc = False
        self._sort_by_column(column, descending=self._sort_desc)

    def _sort_by_column(self, column: int, descending: bool) -> None:
        """Sort the active profile's servers by ping (3) or delay (4); unreachable stays last."""
        profile = self.store.profile
        if len(profile.servers) < 2:
            return
        values = self.pings if column == 3 else self.delays
        pinned = [s for s in profile.servers if s.pinned]
        rest = [s for s in profile.servers if not s.pinned]
        known = [s for s in rest if values.get(s.id) is not None]
        unknown = [s for s in rest if values.get(s.id) is None]
        known.sort(
            key=lambda s: (int(values[s.id] or 0), s.name.lower()),
            reverse=descending,
        )
        pinned.sort(key=lambda s: s.name.lower())
        ordered = pinned + known + unknown
        self._show_sort_indicator(column, descending=descending)
        if [server.id for server in ordered] == [server.id for server in profile.servers]:
            return
        profile.servers = ordered
        self.store.save()
        self.refresh_table()

    def _show_sort_indicator(self, column: int, descending: bool) -> None:
        header = self.tree.header()
        header.setSortIndicatorShown(True)
        header.setSortIndicator(
            column, Qt.DescendingOrder if descending else Qt.AscendingOrder
        )

    def _fmt_ms(self, ms: Optional[int]) -> str:
        if ms is None:
            return "\u2014"
        if ms == 0:
            return t(self.lang, "local")
        # U+200E keeps "142 ms" left-to-right inside the RTL table cells.
        return f"\u200e{ms} ms"

    def _address_of(self, link: str) -> str:
        cached = self._address_cache.get(link)
        if cached is not None:
            return cached
        endpoint = endpoint_of(link)
        if endpoint is None:
            text = "\u2014"
        else:
            host, port = endpoint
            text = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
        self._address_cache[link] = text
        return text

    @staticmethod
    def _ms_color(ms: Optional[int]) -> QColor:
        """<600 سبز، ۶۰۰–۱۰۰۰ زرد، بالای ۱۰۰۰ قرمز."""
        if ms is None:
            return QColor("#6B7A90")
        if ms == 0:
            return QColor(ACCENT)
        if ms < 600:
            return QColor(SUCCESS)
        if ms <= 1000:
            return QColor(WARN)
        return QColor(DANGER)

    def _on_selection_changed(self) -> None:
        item = self.tree.currentItem()
        if item is None:
            return
        kind = item.data(0, Qt.UserRole + 1)
        if kind == "profile":
            # Clicking a group header switches the active profile.
            profile_id = int(item.data(0, Qt.UserRole))
            if profile_id != self.store.current_profile_id:
                self.store.current_profile_id = profile_id
                self.store.save()
                self._sync_profile_combo()
                self.current_server = self.store.profile.selected_server
                self.refresh_table()
            return
        if kind != "server":
            return
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        profile_id, server_id = data
        if profile_id != self.store.current_profile_id:
            # Selecting a server in another profile switches to that profile.
            self.store.current_profile_id = profile_id
            self._sync_profile_combo()
        server = self._find_server(profile_id, server_id)
        if server is None:
            return
        if server.is_info:
            # Informational `.info` rows are display-only and never selectable.
            self._set_hint(t(self.lang, "select_server_hint"))
            return
        # Single click only selects: it must not drop or re-establish a live
        # tunnel. Activating (connecting / switching) happens on a double
        # click or Enter — see _activate_server_item.
        self.store.select_server(server.id)
        self.current_server = server
        self._render_state()

    def _row_activated(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        if item is None:
            return
        kind = item.data(0, Qt.UserRole + 1)
        if kind == "profile":
            # Double-clicking the profile name (or the arrow beside it) folds
            # its server list away; clicking the name once switches profile.
            item.setExpanded(not item.isExpanded())
            return
        if kind != "server":
            return
        self._activate_server_item(item)

    def _activate_server_item(self, item: QTreeWidgetItem) -> None:
        """Activate a server row (double click or Enter).

        A single click only selects, so activation is an intentional second
        step: from idle it connects to the server; while connected to a
        different server it switches to it.
        """
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        profile_id, server_id = data
        if profile_id != self.store.current_profile_id:
            self.store.current_profile_id = profile_id
            self._sync_profile_combo()
        server = self._find_server(profile_id, server_id)
        if server is None:
            return
        if server.is_info:
            self._set_hint(t(self.lang, "select_server_hint"))
            return
        connected_id = self.current_server.id if self.current_server else None
        if (
            self._trader_protected()
            and self.state == STATE_CONNECTED
            and not self._busy
            and connected_id != server.id
        ):
            if not self._confirm_trader_release("trader_switch_confirm"):
                return
        self.store.select_server(server.id)
        if self.state == STATE_CONNECTED and not self._busy and connected_id != server.id:
            self._reconnect(server)
            return
        self.current_server = server
        if self.state == STATE_IDLE and not self._busy:
            self._connect_async()

    def eventFilter(self, obj, event) -> bool:
        # Enter (or Return) on a tree row activates it, exactly like a double
        # click: connect while idle, switch while connected.
        if obj is self.tree and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                item = self.tree.currentItem()
                if item is not None:
                    kind = item.data(0, Qt.UserRole + 1)
                    if kind == "profile":
                        item.setExpanded(not item.isExpanded())
                        return True
                    if kind == "server":
                        self._activate_server_item(item)
                        return True
        return super().eventFilter(obj, event)

    def _table_menu(self, position) -> None:
        item = self.tree.itemAt(position)
        if item is None:
            return
        kind = item.data(0, Qt.UserRole + 1)
        menu = QMenu(self)
        if kind == "profile":
            profile_id = int(item.data(0, Qt.UserRole))
            profile = next((p for p in self.store.profiles if p.id == profile_id), None)
            if profile is None:
                return
            refresh = menu.addAction(t(self.lang, "refresh_subscription"))
            edit = menu.addAction(t(self.lang, "edit_profile"))
            delete = menu.addAction(t(self.lang, "delete_profile"))
            chosen = menu.exec(self.tree.viewport().mapToGlobal(position))
            if chosen == refresh:
                self.store.current_profile_id = profile_id
                self._refresh_subscriptions()
            elif chosen == edit:
                self._edit_profile(profile)
            elif chosen == delete:
                self._delete_profile(profile_id)
            return
        if kind != "server":
            return
        profile_id, server_id = item.data(0, Qt.UserRole)
        server = self._find_server(profile_id, server_id)
        if server is None:
            return
        copy = menu.addAction(t(self.lang, "copy_link"))
        share = menu.addAction(t(self.lang, "share"))
        edit = menu.addAction(t(self.lang, "edit"))
        menu.addSeparator()
        delete = menu.addAction(t(self.lang, "delete"))
        chosen = menu.exec(self.tree.viewport().mapToGlobal(position))
        if chosen == copy:
            QGuiApplication.clipboard().setText(server.link)
            self._set_hint(t(self.lang, "copied"))
        elif chosen == share:
            ShareDialog(self.lang, server.link, parent=self).exec()
        elif chosen == edit:
            self._edit_server(server)
        elif chosen == delete:
            self._delete_server(server)

    def _edit_server(self, server: VpnServer) -> None:
        dialog = EditServerDialog(self.lang, server, self)
        if dialog.exec() != QDialog.Accepted:
            return
        server.label = self._label_for(server.link)
        self.store.save()
        self.refresh_table()
        if self.state == STATE_CONNECTED and self.current_server and self.current_server.id == server.id:
            if self._trader_on() and not self._confirm_trader_release("trader_switch_confirm"):
                return
            self._reconnect(server)

    def _delete_server(self, server: VpnServer) -> None:
        answer = QMessageBox.question(
            self, t(self.lang, "delete_server"), t(self.lang, "confirm_delete")
        )
        if answer != QMessageBox.Yes:
            return
        if (
            self._trader_protected()
            and self.current_server
            and self.current_server.id == server.id
        ):
            if not self._confirm_trader_release("trader_switch_confirm"):
                return
        if self.state in (STATE_CONNECTED, STATE_RECONNECTING) and self.current_server and self.current_server.id == server.id:
            self._trader_blocked = False
            self._disconnect_async(quiet=True)
        self.store.remove_server(server.id)
        self.pings.pop(server.id, None)
        self.delays.pop(server.id, None)
        self.refresh_table()

    @staticmethod
    def _label_for(link: str) -> str:
        try:
            parsed = subscription.parse_content(link)
        except Exception:  # noqa: BLE001
            parsed = []
        return parsed[0].label if parsed else ""

    # ------------------------------------------------------------------ import

    def _import_servers(self) -> None:
        dialog = ImportDialog(self.lang, self)
        if dialog.exec() != QDialog.Accepted:
            return
        text = dialog.text().strip()
        self._set_hint(t(self.lang, "importing"))
        self._start_task(
            lambda: self._parse_import(text),
            self._import_done,
            lambda exc: self._set_hint(f"{t(self.lang, 'import_fail')}: {exc}"),
        )

    def _parse_import(self, text: str) -> tuple[list[tuple[str, list[VpnServer]]], list[VpnServer]]:
        """Split pasted text into subscriptions (one profile each) and direct links."""
        subscriptions: list[tuple[str, list[VpnServer]]] = []
        direct: list[VpnServer] = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line.lower().startswith(("http://", "https://")):
                subscriptions.append((line, subscription.fetch(line)))
            else:
                direct.extend(subscription.parse_content(line))
        if not subscriptions and not direct:
            unsupported = subscription.unsupported_in_text(text)
            if unsupported:
                raise ValueError(
                    t(
                        self.lang,
                        "unsupported_protocol",
                        names=", ".join(unsupported),
                    )
                )
            raise ValueError(t(self.lang, "import_fail"))
        return subscriptions, direct

    def _import_done(
        self,
        result: tuple[list[tuple[str, list[VpnServer]]], list[VpnServer]],
    ) -> None:
        subscriptions, direct = result
        active_id = self.store.current_profile_id
        first_sub_id: Optional[int] = None
        count = 0
        for url, servers in subscriptions:
            profile = self.store.add_subscription_profile(url, servers)
            if first_sub_id is None:
                first_sub_id = profile.id
            count += len(profile.servers)
            # Switch selection to the last imported subscription profile.
            active_id = profile.id
        if direct:
            # Direct links join the first subscription's profile (Android parity),
            # then restore the selection to the last imported subscription.
            self.store.current_profile_id = (
                first_sub_id if first_sub_id is not None else active_id
            )
            count += self.store.add_servers(direct, [])
            self.store.current_profile_id = active_id
            self.store.save()
        self._populate_profiles()
        self._log(f"imported {count} servers into {len(subscriptions) or 1} profile(s)")
        self._set_hint(t(self.lang, "import_ok", count=count))
        self.current_server = self.store.profile.selected_server
        self.refresh_table()
        self._test_delays()

    def _refresh_subscriptions(self) -> None:
        urls = list(self.store.profile.subscription_urls)
        if not urls:
            self._set_hint(t(self.lang, "no_subscription"))
            return
        self._set_hint(t(self.lang, "refreshing"))
        self.refresh_button.setEnabled(False)

        def work() -> dict[str, Optional[list[VpnServer]]]:
            fetched: dict[str, Optional[list[VpnServer]]] = {}
            for url in urls:
                try:
                    fetched[url] = subscription.fetch(url)
                except Exception:  # noqa: BLE001 - one dead link keeps its old servers
                    fetched[url] = None
            return fetched

        self._start_task(work, self._refresh_done, self._refresh_failed)

    def _refresh_failed(self, exc: Exception) -> None:
        self.refresh_button.setEnabled(True)
        self._set_hint(f"{t(self.lang, 'refresh_failed')}: {exc}")

    def _refresh_done(self, fetched: dict[str, Optional[list[VpnServer]]]) -> None:
        self.refresh_button.setEnabled(True)
        if not any(fetched.values()):
            self._set_hint(t(self.lang, "refresh_failed"))
            return
        if self._trader_protected() and not self._confirm_trader_release("trader_switch_confirm"):
            return
        if self.state == STATE_CONNECTED or self._trader_blocked:
            self._trader_blocked = False
            self._disconnect_async(quiet=True)

        profile = self.store.profile
        old = list(profile.servers)
        old_selected = profile.selected_server
        old_pings = {
            subscription.dedup_key(s.link, s.name): self.pings[s.id]
            for s in old
            if s.id in self.pings
        }
        old_delays = {
            subscription.dedup_key(s.link, s.name): self.delays[s.id]
            for s in old
            if s.id in self.delays
        }

        merged: list[VpnServer] = []
        seen: set[str] = set()
        fresh: list[VpnServer] = []
        for url, servers in fetched.items():
            if not servers:
                continue
            for server in servers:
                server.source = url
                fresh.append(server)
        kept = [
            server
            for server in old
            if not server.source
            or server.source not in fetched
            or fetched[server.source] is None
        ]
        for server in fresh + kept:
            key = subscription.dedup_key(server.link, server.name)
            if key in seen:
                continue
            seen.add(key)
            merged.append(server)

        if not merged:
            self._set_hint(t(self.lang, "refresh_failed"))
            return

        for index, server in enumerate(merged, 1):
            server.id = index
        profile.servers = merged
        # Restore the selection by identity (link + name): two .info entries may
        # share a link but carry different names.
        selected_key = (
            subscription.dedup_key(old_selected.link, old_selected.name)
            if old_selected
            else None
        )
        first_real = next((s for s in merged if not s.is_info), None)
        profile.selected_server_id = next(
            (
                server.id
                for server in merged
                if not server.is_info
                and selected_key
                and subscription.dedup_key(server.link, server.name) == selected_key
            ),
            first_real.id if first_real else 0,
        )
        for server in old:
            self.pings.pop(server.id, None)
            self.delays.pop(server.id, None)
        for server in merged:
            key = subscription.dedup_key(server.link, server.name)
            if key in old_pings:
                self.pings[server.id] = old_pings[key]
            if key in old_delays:
                self.delays[server.id] = old_delays[key]
        self.store.save()
        self._sort_servers()
        self.refresh_table()

        failed = sum(1 for servers in fetched.values() if servers is None)
        self._log(f"subscription refresh: {len(merged)} servers, {failed} links failed")
        self._set_hint(
            t(self.lang, "refresh_done", count=len(merged), failed=failed)
        )
        self._test_delays()

    # ------------------------------------------------------------------ ping / delay

    def _ping_all(self) -> None:
        # Informational `.info` entries are never pinged.
        servers = [s for s in self.store.profile.servers if not s.is_info]
        if not servers:
            self._set_hint(t(self.lang, "no_servers_to_test"))
            return
        self._set_hint(t(self.lang, "pinging"))
        self._start_task(
            lambda: ping_all([s.link for s in servers]),
            lambda results: self._apply_pings(
                {server.id: value for server, value in zip(servers, results)}
            ),
        )

    def _apply_pings(self, results: dict[int, Optional[int]]) -> None:
        self.pings.update(results)
        self._sort_servers()
        self._set_hint(t(self.lang, "hint_ready") if self.state == STATE_IDLE else self.hint_label.text())
        self._refresh_metrics()

    def _test_delays(self) -> None:
        # Informational `.info` entries are never tested (no tunnel/probe).
        servers = [s for s in self.store.profile.servers if not s.is_info]
        if not servers:
            self._set_hint(t(self.lang, "no_servers_to_test"))
            return
        self._set_hint(t(self.lang, "testing_delay"))
        delay_runner = XrayProcess(data_dir=self.data_dir / "delay")
        self._start_task(
            lambda: measure_delays(servers, runner=delay_runner),
            self._apply_delays,
            lambda exc: self._set_hint(f"{t(self.lang, 'delay_engine_failed')}: {exc}"),
        )

    def _apply_delays(self, results: Optional[dict[int, Optional[int]]]) -> None:
        if results is None:
            self._set_hint(t(self.lang, "delay_engine_failed"))
            return
        self.delays.update(results)
        self._sort_servers()
        # Re-render state AFTER table rebuild so the delay chip gets the right
        # visibility (it must show in idle too when a measurement exists).
        self._render_state()
        self._refresh_metrics()
        self._set_hint(t(self.lang, "delay_done"))

    # ------------------------------------------------------------------ speed

    def _speed_tick(self) -> None:
        if (
            self.state != STATE_CONNECTED
            or not self.client.stats_server
            or self._speed_pending
        ):
            return
        self._speed_pending = True
        server = self.client.stats_server
        self._start_task(
            lambda: speedstats.read_totals(server),
            self._speed_sample,
            lambda _exc: self._speed_sample(None),
        )

    def _speed_sample(self, current: Optional[tuple[int, int]]) -> None:
        self._speed_pending = False
        now = time.monotonic()
        if self.state != STATE_CONNECTED or current is None:
            if current is None and self.state == STATE_CONNECTED and not self._stats_warned:
                self._stats_warned = True
                self._log("stats API unreachable; speed chart has no data")
            self._speed_prev = None
            self._speed_prev_at = None
            return
        if self._speed_prev is not None and self._speed_prev_at is not None:
            measured = speedstats.rates(
                self._speed_prev, current, now - self._speed_prev_at
            )
            if measured is not None:
                down, up = measured
                self._last_rates = (down, up)
                self.speed_chart.push(down, up)
                self.speed_down_label.setText(
                    f"{t(self.lang, 'download')}: {speedstats.format_rate(down)}"
                )
                self.speed_up_label.setText(
                    f"{t(self.lang, 'upload')}: {speedstats.format_rate(up)}"
                )
        self._speed_prev = current
        self._speed_prev_at = now

    def _speed_reset(self) -> None:
        self._timers["speed"].stop()
        self._speed_prev = None
        self._speed_prev_at = None
        self._speed_pending = False
        self._last_rates = None
        self.speed_chart.clear()
        self.speed_chart.setVisible(False)
        self.speed_down_label.setText(f"{t(self.lang, 'download')}: \u2014")
        self.speed_up_label.setText(f"{t(self.lang, 'upload')}: \u2014")

    def _speed_start(self) -> None:
        self.speed_chart.clear()
        self.speed_chart.setVisible(True)
        self._speed_prev = None
        self._speed_prev_at = None
        self._speed_pending = False
        self._last_rates = None
        self._stats_warned = False
        self._timers["speed"].start(1000)

    # ------------------------------------------------------------------ updates

    def _check_update(self, _checked: bool = False, *, allow_same: bool = False) -> None:
        if not self.update_action.isEnabled():
            return
        if updater.is_store_packaged():
            # The Microsoft Store delivers updates itself.
            self._set_hint(t(self.lang, "update_store_managed"))
            return
        self.update_action.setEnabled(False)
        self._set_hint(t(self.lang, "checking_update"))
        self._start_task(
            lambda: updater.check(__version__, allow_same=allow_same),
            self._update_checked,
            self._update_check_failed,
        )

    def _update_checked(self, info: Optional[updater.UpdateInfo]) -> None:
        self.update_action.setEnabled(True)
        if info is None:
            self._set_hint(t(self.lang, "up_to_date", version=__version__))
            return
        self._pending_update = info
        if not updater.can_self_install():
            self._set_hint(t(self.lang, "update_source_run", version=info.version))
            QDesktopServices.openUrl(QUrl(updater.RELEASE_PAGE))
            return
        answer = QMessageBox.question(
            self,
            t(self.lang, "check_update"),
            t(self.lang, "update_available", version=info.version),
        )
        if answer == QMessageBox.Yes:
            self._download_update(info)

    def _update_check_failed(self, exc: Exception) -> None:
        self.update_action.setEnabled(True)
        self._set_hint(f"{t(self.lang, 'update_failed')}: {exc}")

    def _download_update(self, info: updater.UpdateInfo) -> None:
        self.update_action.setEnabled(False)
        self._download_percent = -1
        self._cancel_update = False
        self._set_hint(t(self.lang, "downloading_update", version=info.version))
        dialog = _UpdateProgressDialog(self, info.version)
        self._update_dialog = dialog
        dialog.cancelled.connect(self._on_update_cancel)
        dialog.show()
        self._start_task(
            lambda: updater.download(
                info,
                progress=self._emit_update_progress,
                cancel=lambda: self._cancel_update,
            ),
            self._update_downloaded,
            self._update_download_failed,
        )

    def _on_update_cancel(self) -> None:
        self._cancel_update = True

    def _emit_update_progress(self, done: int, total: int) -> None:
        # Worker thread: hand the numbers to the UI thread through a signal.
        if total > 0:
            self.update_progress.emit((int(done), int(total)))

    def _update_progress_changed(self, payload: object) -> None:
        if self._installing:
            return
        try:
            done, total = payload  # type: ignore[misc]
        except (TypeError, ValueError):
            return
        if total <= 0:
            return
        percent = max(0, min(100, int(done * 100 / total)))
        if percent == self._download_percent:
            return
        self._download_percent = percent
        info = self._pending_update
        version = info.version if info else ""
        self._set_hint(
            t(self.lang, "downloading_update_progress", version=version, percent=percent)
        )
        dialog = self._update_dialog
        if dialog is not None:
            dialog.set_progress(percent, done, total)

    def _update_downloaded(self, path: Path) -> None:
        self.update_action.setEnabled(True)
        self._close_update_dialog()
        if self._installing:
            return
        info = self._pending_update
        version = info.version if info else ""
        self._set_hint(t(self.lang, "update_ready", version=version))
        answer = QMessageBox.question(
            self,
            t(self.lang, "check_update"),
            t(self.lang, "restart_for_update"),
        )
        if answer != QMessageBox.Yes:
            # Keep the verified file: the next Update click will download()
            # again, find the complete .part, and resume from here.
            return
        self._installing = True
        self.update_action.setEnabled(False)
        self._set_hint(t(self.lang, "installing_update"))
        # install() waits for the helper handshake; keep the window responsive.
        self._start_task(
            lambda: updater.install(Path(path), version=version),
            lambda _result: self._install_started(version),
            self._install_failed,
        )

    def _install_started(self, version: str) -> None:
        self._log(f"installing update {version}")
        self._quit()

    def _install_failed(self, exc: Exception) -> None:
        self._installing = False
        self.update_action.setEnabled(True)
        self._set_hint(f"{t(self.lang, 'install_failed')}: {exc}")
        # The status line is overwritten by the connection monitor, so also
        # show a dialog: otherwise a failed helper looked like "nothing
        # happened" after the download finished.
        QMessageBox.warning(
            self,
            t(self.lang, "install_failed"),
            f"{t(self.lang, 'install_failed')}: {exc}",
        )

    def _update_download_failed(self, exc: Exception) -> None:
        self.update_action.setEnabled(True)
        self._close_update_dialog()
        if isinstance(exc, updater.UpdateCancelled):
            self._cancel_update = False
            self._set_hint(t(self.lang, "update_cancelled"))
            return
        self._set_hint(f"{t(self.lang, 'update_failed')}: {exc}")

    def _close_update_dialog(self) -> None:
        dialog = self._update_dialog
        self._update_dialog = None
        if dialog is not None:
            try:
                dialog.close()
            except RuntimeError:
                pass

    # ------------------------------------------------------------------ notices

    def check_notices(self) -> None:
        """Ask the static page and the admin Worker once per run; offline means nothing."""
        if self._notices_checked:
            return
        self._notices_checked = True
        install_id = self._install_id()
        version = __version__
        lang = self.lang
        platform = notices.platform_name()

        def load():
            # Both endpoints are independent; waiting on them one after the
            # other made the startup check twice as slow as it had to be.
            with ThreadPoolExecutor(max_workers=2) as pool:
                static_future = pool.submit(notices.fetch, version, platform)
                remote_future = pool.submit(
                    admin.hello, install_id, version, lang, platform
                )
                return static_future.result(), remote_future.result()

        self._start_task(load, self._notices_loaded, lambda _exc: None)

    def _install_id(self) -> str:
        install_id = str(self.store.get_setting("install_id", "") or "")
        if len(install_id) < 8:
            install_id = uuid.uuid4().hex
            self.store.set_setting("install_id", install_id)
        return install_id

    def _notices_loaded(self, result) -> None:
        static, remote = result if isinstance(result, tuple) else (result, None)
        items = list(static)
        if remote is not None:
            items.extend(remote.notices)
        seen = {str(item) for item in self.store.get_setting("seen_notices", []) or []}
        fresh = [notice for notice in items if notice.id not in seen]
        if fresh:
            seen.update(notice.id for notice in fresh)
            self.store.set_setting("seen_notices", sorted(seen))
            self._pending_notices.extend(fresh)
            self._show_next_notice()
        if remote is not None:
            self._run_commands(remote.commands)

    def _run_commands(self, commands: list) -> None:
        if not commands:
            return
        install_id = self._install_id()
        for command in commands:
            try:
                status = self._run_command(command)
            except Exception:
                status = "error"
            self._start_task(
                lambda c=command, s=status: admin.ack(install_id, c.id, s),
                lambda _result: None,
                lambda _exc: None,
            )

    def _run_command(self, command) -> str:
        if command.kind == "disconnect":
            if self.state in (STATE_CONNECTED, STATE_RECONNECTING):
                # A remote stop must never leak the real IP while Trader is on.
                self._disconnect_async(quiet=True, keep_blocked=self._trader_on())
            return "done"
        if command.kind == "setting":
            return self._apply_remote_setting(command.payload)
        if command.kind == "force_update":
            min_version = str(command.payload.get("min_version") or "").strip()
            if not min_version or not updater.is_newer(min_version, __version__):
                return "ignored"
            self._pending_notices.append(
                admin.command_notice(
                    command,
                    t(self.lang, "remote_update_title"),
                    t(self.lang, "remote_update_message", version=min_version),
                )
            )
            self._show_next_notice()
            return "done"
        if command.kind == "notice":
            self._pending_notices.append(
                admin.command_notice(
                    command,
                    t(self.lang, "notice_title"),
                    t(self.lang, "notice_title"),
                )
            )
            self._show_next_notice()
            return "done"
        return "unsupported"

    def _apply_remote_setting(self, payload: dict) -> str:
        key = str(payload.get("key") or "").strip()
        value = payload.get("value")
        if key == "language":
            if value not in LANGS:
                return "ignored"
            self.store.set_setting("language", value)
            self.apply_language(value, persist=False)
            return "done"
        if key == "theme":
            if value not in ("dark", "light"):
                return "ignored"
            self.store.set_setting("theme", value)
            self._apply_stylesheet()
            self._update_theme_button()
            return "done"
        if key in ("smart_connect", "always_on", "use_system_proxy", "use_tun", "minimize_to_tray"):
            if not isinstance(value, bool):
                return "ignored"
            self.store.set_setting(key, value)
            return "done"
        if key in ("socks_port", "http_port"):
            if not isinstance(value, int) or isinstance(value, bool) or not (1 <= value <= 65535):
                return "ignored"
            self.store.set_setting(key, value)
            return "done"
        return "unsupported"

    def _maybe_show_new_year_greeting(self) -> None:
        """Show the Gregorian New Year card once per season (Dec 25 – Jan 7)."""
        if getattr(self, "_quitting", False):
            return
        last_seen = str(self.store.get_setting("new_year_seen", "") or "") or None
        now = datetime.now()
        if not newyear.should_show_greeting(now, last_seen):
            return
        self.store.set_setting("new_year_seen", newyear.season_key(now))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle(t(self.lang, "new_year_title"))
        box.setText(t(self.lang, "new_year_message"))
        ok = box.addButton(t(self.lang, "new_year_ok"), QMessageBox.AcceptRole)
        box.setDefaultButton(ok)
        box.setWindowModality(Qt.WindowModal)
        box.show()

    def _show_next_notice(self) -> None:
        if not self._pending_notices:
            return
        notice = self._pending_notices.pop(0)
        icon = {
            "critical": QMessageBox.Critical,
            "warning": QMessageBox.Warning,
        }.get(notice.level, QMessageBox.Information)
        box = QMessageBox(self)
        box.setIcon(icon)
        box.setWindowTitle(notices.localized(notice.title, self.lang))
        box.setText(notices.localized(notice.message, self.lang))
        update_button = None
        if notice.update:
            update_button = box.addButton(t(self.lang, "notice_update"), QMessageBox.AcceptRole)
        close_button = box.addButton(t(self.lang, "notice_close"), QMessageBox.RejectRole)
        box.setDefaultButton(update_button or close_button)
        box.setWindowModality(Qt.WindowModal)
        self._notice_box = box

        def finished(button) -> None:
            if self._notice_box is box:
                self._notice_box = None
            box.deleteLater()
            if update_button is not None and button is update_button:
                # A notice can ask users on the current version to reinstall
                # the refreshed build of the same release.
                QTimer.singleShot(0, lambda: self._check_update(allow_same=True))
            QTimer.singleShot(400, self._show_next_notice)

        box.buttonClicked.connect(finished)
        box.show()

    # ------------------------------------------------------------------ connect

    # ------------------------------------------------------------------ trader

    def _trader_on(self) -> bool:
        return bool(self.store.get_setting("trader", False))

    def _trader_protected(self) -> bool:
        """True while Trader holds the kill switch (connected, recovering or blocked)."""
        return self._trader_on() and (
            self._recovering
            or self._trader_blocked
            or self.state in (STATE_CONNECTED, STATE_RECONNECTING)
        )

    def _trader_blackhole(self) -> None:
        """Worker-thread step: cut the system off but keep the core able to retry."""
        settings = self.store.settings
        self.client.blackhole(
            int(settings.get("socks_port", 10808)),
            int(settings.get("http_port", 10809)),
        )

    def _ask_trader_disconnect(self) -> str:
        """Ask what to do on manual disconnect in Trader mode.

        Returns "block" (keep internet blocked), "release" (drop protection
        and restore internet) or "cancel".
        """
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t(self.lang, "trader_confirm_title"))
        box.setText(t(self.lang, "trader_confirm_text"))
        box.setInformativeText(t(self.lang, "trader_confirm_warning"))
        keep = box.addButton(t(self.lang, "trader_keep_blocked"), QMessageBox.DestructiveRole)
        release = box.addButton(t(self.lang, "trader_release"), QMessageBox.AcceptRole)
        cancel = box.addButton(t(self.lang, "cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is keep:
            return "block"
        if clicked is release:
            return "release"
        return "cancel"

    def _confirm_trader_release(self, message_key: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t(self.lang, "trader_confirm_title"))
        box.setText(t(self.lang, message_key))
        box.setInformativeText(t(self.lang, "trader_confirm_warning"))
        release = box.addButton(t(self.lang, "trader_release"), QMessageBox.AcceptRole)
        cancel = box.addButton(t(self.lang, "cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is release

    def _connect_clicked(self) -> None:
        if self.state in (STATE_CONNECTED, STATE_RECONNECTING):
            if self._trader_on():
                choice = self._ask_trader_disconnect()
                if choice == "cancel":
                    return
                self._disconnect_async(keep_blocked=(choice == "block"))
                return
            self._disconnect_async()
            return
        if self._busy:
            return
        self._recovering = False
        self._failed_servers.clear()
        if self._trader_on():
            # Trader always reconnects the same server; never auto-pick another.
            self._connect_async()
            return
        if self.store.get_setting("smart_connect", False):
            self._connect_smart_async()
        else:
            self._connect_async()

    def _connect_smart_async(self) -> None:
        servers = [
            s for s in self.store.profile.servers if s.link and not s.is_info
        ]
        if not servers:
            self._set_hint(t(self.lang, "select_server_hint"))
            return
        self._monitor_failures = 0
        self._busy = True
        self._conn_seq += 1
        seq = self._conn_seq
        self._set_state(STATE_CONNECTING)
        self._set_hint(t(self.lang, "testing_servers"))
        # Re-check the uplink while pings are being measured: on a filtered
        # network the compatible exits must be preferred during selection.
        QTimer.singleShot(0, self._detect_network_mode)
        self._log(f"smart connect: measuring {len(servers)} servers")
        self._start_task(
            lambda: ping_all([s.link for s in servers]),
            lambda results: self._smart_measured(seq, servers, results),
            lambda exc: self._smart_failed(seq, exc),
        )

    def _smart_measured(self, seq: int, servers: list, results: list) -> None:
        if seq != self._conn_seq:
            return
        pings = {s.id: value for s, value in zip(servers, results)}
        self.pings.update(pings)
        self._refresh_table_metrics()
        self._busy = False
        prefer = (
            (lambda s: national_compatible(s.link))
            if self._national_prefers_compatible()
            else None
        )
        best = rank_servers(servers, pings, {}, prefer=prefer)
        if not best:
            self._smart_failed(seq, None)
            return
        chosen = best[0]
        self._log(f"smart connect picked {chosen.name} ({self._fmt_ms(pings.get(chosen.id))})")
        self._set_hint(t(self.lang, "best_server", name=chosen.name))
        if chosen.id != self.store.profile.selected_server_id:
            self.store.select_server(chosen.id)
            self.refresh_table()
        self.current_server = chosen
        self._connect_async()

    def _smart_failed(self, seq: int, exc: Optional[Exception]) -> None:
        if seq != self._conn_seq:
            return
        self._busy = False
        self._log(f"smart connect measurement failed: {exc}" if exc else "smart connect: no candidates")
        self.current_server = self.store.profile.selected_server
        self._connect_async()

    def _connect_async(self) -> None:
        server = self.current_server or self.store.profile.selected_server
        if server is not None and server.is_info:
            server = next(
                (s for s in self.store.profile.servers if not s.is_info), None
            )
        if server is None:
            self._set_hint(t(self.lang, "select_server_hint"))
            return
        self.current_server = server
        self._monitor_failures = 0
        self._conn_seq += 1
        seq = self._conn_seq
        recovering = self._recovering
        settings = self.store.settings
        socks = int(settings.get("socks_port", 10808))
        http = int(settings.get("http_port", 10809))
        use_proxy = bool(settings.get("use_system_proxy", True))
        use_tun = bool(settings.get("use_tun", False))
        self._tun_fallback = False
        if use_tun and not is_admin():
            # The wintun adapter needs elevation. Fall back to the WinINET
            # system proxy so the user still connects, and surface a warning.
            use_tun = False
            use_proxy = True
            self._tun_fallback = True
            self._log("TUN needs elevation; using the system proxy instead")

        self._busy = True
        self._set_state(STATE_RECONNECTING if recovering else STATE_CONNECTING)
        self._speed_reset()
        if recovering and self._trader_on():
            self._set_hint(t(self.lang, "trader_reconnecting_hint"))
        elif recovering:
            self._set_hint(t(self.lang, "reconnecting_to", name=server.name))
        else:
            self._set_hint(t(self.lang, "connecting_to", name=server.name))
        self._log(f"connecting to {server.name} ({server.label})")

        heavy = self._national_prefers_compatible()
        self._start_task(
            lambda: self.client.connect(
                server.link, socks, http, use_proxy, tun=use_tun, heavy=heavy
            ),
            lambda latency: self._connect_done(seq, server, int(latency)),
            lambda exc: self._connect_error(seq, exc),
        )

    def _connect_done(self, seq: int, server: VpnServer, latency: int) -> None:
        if seq != self._conn_seq:
            self._discard_stale_connect()
            return
        self._connected(server, latency)

    def _connect_error(self, seq: int, exc: Exception) -> None:
        if seq != self._conn_seq:
            self._discard_stale_connect()
            return
        self._connect_failed(exc)

    def _discard_stale_connect(self) -> None:
        # The user cancelled while a connect was in flight; never leave an
        # orphan tunnel (or a stale SOCKS port) behind.
        if self.state == STATE_IDLE and self.client.running:
            self._log("cancelled connect finished late; closing the tunnel")
            self._start_task(self.client.disconnect)

    def _connected(self, server: VpnServer, latency: int) -> None:
        self._busy = False
        self.current_server = server
        self.state = STATE_CONNECTED
        self.connected_at = time.monotonic()
        recovered = self._recovering
        self._recovering = False
        self._reconnect_attempt = 0
        self._monitor_failures = 0
        self._flow_warning = False
        self._failed_servers.clear()
        self.delays[server.id] = latency
        requested = int(self.store.get_setting("socks_port", 10808))
        if self.client.socks_port != requested:
            self._log(
                f"local port {requested} was busy; using SOCKS "
                f"{self.client.socks_port} / HTTP {self.client.http_port}"
            )
        self._log(f"connected: {server.name} via {server.label}, {latency} ms")
        self._trader_blocked = False
        kill_switch = getattr(self.client, "kill_switch", None)
        if self._trader_on() and kill_switch is not None and getattr(kill_switch, "active", False):
            # The tunnel is healthy again: restore normal outbound policy now.
            self._start_task(kill_switch.disable, lambda _result=None: None, lambda _exc=None: None)
        if recovered and self._trader_on():
            self._log(f"trader: tunnel restored on {server.name}")
        elif recovered and self.store.get_setting("mr_network", True):
            self._log(f"mr network: tunnel restored on {server.name}")
            self._mr_notice(t(self.lang, "mr_network_recovered", name=server.name))
        self._render_state()
        self._set_hint(t(self.lang, "data_flow_ok"))
        if self._tun_fallback:
            self._tun_fallback = False
            self._set_hint(t(self.lang, "tun_admin_warning"))
        self._refresh_metrics()
        self._start_monitor()
        self._speed_start()
        # The tunnel probe above already proved data flows through the
        # tunnel. Fetching both egress IPs is best-effort evidence for the
        # "connected but the public IP did not change" case; it can only
        # refine the hint, never demote a verified connection.
        verify = getattr(self.client, "verify_public_ip", None)
        if callable(verify):
            self._start_task(
                verify,
                self._public_ip_done,
                lambda _exc: None,
            )
        self._update_tray()

    def _public_ip_done(self, result: tuple) -> None:
        if self.state != STATE_CONNECTED:
            return
        tunnel_ip, direct_ip = result
        self._log(f"public ip: tunnel {tunnel_ip or '?'}, direct {direct_ip or '?'}")
        if tunnel_ip and direct_ip and tunnel_ip == direct_ip:
            # The tunnel egresses from the user's own address: a local link or
            # a pass-through outbound. The IP not changing is expected, and the
            # hint says so instead of promising a VPN effect.
            self._set_hint(t(self.lang, "ip_same", ip=tunnel_ip))
        elif not tunnel_ip or not direct_ip:
            # Unverifiable here; keep the verified connection but point at
            # the usual bypass causes when the user's own IP still shows.
            self._set_hint(t(self.lang, "ip_unverified"))
        else:
            self._set_hint(
                t(self.lang, "ip_verified", tunnel=tunnel_ip, direct=direct_ip)
            )

    def _connect_failed(self, exc: Exception) -> None:
        self._busy = False
        key = getattr(exc, "key", None)
        if key:
            text = t(self.lang, key)
            detail = getattr(exc, "detail", "") or ""
            if detail:
                first_line = detail.strip().splitlines()[-1][:200]
                text = f"{text} \u2014 {first_line}"
        else:
            text = f"{t(self.lang, 'xray_error')}: {exc}"
        self._log(f"connect failed: {text}")
        self._speed_reset()
        if self._trader_on():
            # Trader never falls back to another server and never gives up:
            # cut the whole system off and retry the same config until it
            # answers with a working tunnel.
            if self._recovering:
                self._reconnect_attempt += 1
                self._set_hint(t(self.lang, "trader_reconnecting_hint"))
                self._schedule_recovery()
                return
            self._recovering = True
            self._reconnect_attempt = 0
            self._failed_servers.clear()
            self._stop_monitor()
            self._busy = True
            self.connected_at = None
            self._set_state(STATE_RECONNECTING)
            self._set_hint(t(self.lang, "trader_reconnecting_hint"))
            self._log("trader: connect failed; internet stays blocked until the same server answers")
            self._start_task(
                self._trader_blackhole,
                lambda _result=None: self._recovery_after_stop(),
                lambda _exc=None: self._recovery_after_stop(),
            )
            return
        if self._recovering:
            server = self.current_server
            if server is not None:
                self._failed_servers.add(server.id)
            self._reconnect_attempt += 1
            self._set_hint(t(self.lang, "reconnecting_attempt", n=self._reconnect_attempt))
            self._schedule_recovery()
            return
        if self.store.get_setting("mr_network", True):
            # Mr. Network bootstrap: when filtering blocks the first config,
            # keep probing the remaining exits (compatible / CDN / domain-
            # fronted ones first on the national network) through a real
            # tunnel until one carries data. Only that verified config is
            # selected; there is no offline fallback config.
            server = self.current_server or self.store.profile.selected_server
            if server is not None:
                self._failed_servers.add(server.id)
            nxt = self._bootstrap_next_server()
            if nxt is not None:
                self._log(
                    f"mr network bootstrap: {server.name if server else '?'} did not carry data; "
                    f"trying {nxt.name} ({nxt.label})"
                )
                self._set_hint(t(self.lang, "mr_network_bootstrap", name=nxt.name))
                self._set_state(STATE_CONNECTING)
                if nxt.id != self.store.profile.selected_server_id:
                    self.store.select_server(nxt.id)
                    self.refresh_table()
                self.current_server = nxt
                QTimer.singleShot(0, self._connect_async)
                return
            self._failed_servers.clear()
            self._log("mr network bootstrap: every candidate failed to carry data")
            self._set_hint(t(self.lang, "mr_network_gave_up"))
            self._mr_notice(t(self.lang, "mr_network_gave_up"))
        self.state = STATE_IDLE
        if self.store.get_setting("mr_network", True):
            QTimer.singleShot(0, self._detect_network_mode)
        self._set_hint(text)
        self._render_state()
        self._update_tray()

    def _disconnect_async(self, quiet: bool = False, keep_blocked: bool = False) -> None:
        was_reconnecting = self.state == STATE_RECONNECTING
        self._recovering = False
        self._failed_servers.clear()
        self._conn_seq += 1
        if self._busy and not was_reconnecting:
            return
        if self.state == STATE_IDLE and not self._trader_blocked:
            self._render_state()
            return
        self._busy = True
        self._stop_monitor()
        self._speed_reset()
        self._set_state(STATE_DISCONNECTING)
        self._log("disconnecting (internet kept blocked)" if keep_blocked else "disconnecting")
        if keep_blocked:
            self._start_task(
                self._trader_blackhole,
                lambda _result=None: self._disconnected(quiet, keep_blocked=True),
                lambda exc: self._disconnected(quiet, keep_blocked=True),
            )
        else:
            self._start_task(
                self.client.disconnect,
                lambda _result=None: self._disconnected(quiet),
                lambda exc: self._disconnected(quiet),
            )

    def _disconnected(self, quiet: bool, keep_blocked: bool = False) -> None:
        self._busy = False
        self.state = STATE_IDLE
        self._trader_blocked = bool(keep_blocked and self._trader_on())
        self.connected_at = None
        self.delay_chip.setVisible(False)
        self.uptime_chip.setVisible(False)
        self._speed_reset()
        self._render_state()
        if self._trader_blocked:
            self._set_hint(t(self.lang, "trader_blocked_status"))
        elif not quiet:
            self._set_hint(t(self.lang, "disconnected_info"))
        self._log("disconnected (trader: internet blocked)" if self._trader_blocked else "disconnected")
        self._update_tray()

    def _reconnect(self, server: VpnServer) -> None:
        self._recovering = False
        self._failed_servers.clear()
        if self._busy:
            return
        self._conn_seq += 1
        self._busy = True
        self._stop_monitor()
        self._speed_reset()
        self._set_state(STATE_DISCONNECTING)
        self._start_task(
            self.client.disconnect,
            lambda _result=None: self._reconnect_after_stop(server),
            lambda exc: self._reconnect_after_stop(server),
        )

    def _reconnect_after_stop(self, server: VpnServer) -> None:
        self._busy = False
        self.state = STATE_IDLE
        self.connected_at = None
        self.current_server = server
        self._connect_async()

    def _start_monitor(self) -> None:
        interval = int(self.store.get_setting("probe_interval", 20)) * 1000
        self._monitoring = False
        self._timers["monitor"].start(max(5000, interval))

    def _stop_monitor(self) -> None:
        self._timers["monitor"].stop()
        self._monitoring = False

    def _monitor_tick(self, attempt: int = 0) -> None:
        if self.state != STATE_CONNECTED or self._monitoring:
            return
        self._monitoring = True
        # Use the ports the tunnel actually bound: they can differ from the
        # settings when the preferred ports were owned by another program.
        socks = self.client.socks_port
        http = self.client.http_port

        def check() -> tuple[bool, Optional[int]]:
            if not self.client.running:
                return False, None
            # The browser reaches the tunnel through the HTTP inbound and real
            # pages are https. Probing only SOCKS with plain http:// reported a
            # healthy tunnel while every browser request timed out.
            latency = probe_https_proxy(http, 2500)
            if latency is not None:
                return True, latency
            if self._national_prefers_compatible():
                # National/filtered mode: require real multi-KB traffic so a
                # header-only or half-open path is not reported as healthy.
                heavy = probe_heavy(socks, HEAVY_TIMEOUT_MS)
                if heavy is not None:
                    return True, heavy
            # Use a generous per-endpoint slice here: this is a "is the tunnel
            # still alive" check, not a latency measurement. A short slice
            # (used by the delay test) made slow-but-working servers look dead
            # and caused repeated disconnects/reconnects.
            return True, probe_with_latency(socks, 3500, slice_ms=1200)

        self._start_task(
            check,
            lambda result: self._monitor_result(result[0], result[1], attempt),
            lambda exc: self._monitor_result(True, None, attempt),
        )

    def _monitor_result(
        self, alive: bool, latency: Optional[int], attempt: int = 0
    ) -> None:
        self._monitoring = False
        if self.state != STATE_CONNECTED:
            return
        if latency is None:
            if alive and attempt == 0:
                QTimer.singleShot(3000, lambda: self._monitor_tick(1))
                return
            self._monitor_failures += 1
            if not alive:
                self._log("xray process exited")
                self._monitor_failures = MAX_MONITOR_FAILURES
            if self._monitor_failures < MAX_MONITOR_FAILURES:
                self._log("tunnel probe failed; will retry")
                if not self._flow_warning:
                    self._flow_warning = True
                    self._set_hint(t(self.lang, "data_flow_off"))
                return
            self._log("tunnel stopped passing data; reconnecting")
            self._set_hint(t(self.lang, "reconnecting"))
            if self.tray.isVisible():
                self.tray.showMessage(
                    "SchnellVPN",
                    t(self.lang, "reconnecting"),
                    connected_icon(),
                    4000,
                )
            self._start_recovery()
            return
        self._monitor_failures = 0
        if self._flow_warning:
            self._flow_warning = False
            self._set_hint(t(self.lang, "data_flow_ok"))
        if self.current_server:
            self.delays[self.current_server.id] = int(latency)
        self._refresh_metrics()

    def _start_recovery(self) -> None:
        server = self.current_server
        if server is None or self._recovering:
            return
        self._recovering = True
        self._monitor_failures = 0
        self._reconnect_attempt = 0
        trader = self._trader_on()
        self._failed_servers = set() if trader else {server.id}
        self._stop_monitor()
        self._speed_reset()
        self._busy = True
        self._conn_seq += 1
        self.connected_at = None
        self.delay_chip.setVisible(False)
        self.uptime_chip.setVisible(False)
        self._set_state(STATE_RECONNECTING)
        self._log("recovering tunnel")
        if trader:
            self._set_hint(t(self.lang, "trader_reconnecting_hint"))
            self._log("trader: tunnel dropped; keeping internet blocked until the same server answers")
            self._start_task(
                self._trader_blackhole,
                lambda _result=None: self._recovery_after_stop(),
                lambda exc: self._recovery_after_stop(),
            )
            return
        if self.store.get_setting("mr_network", True):
            self._log("mr network: connection dropped; the assistant is looking for the best exit")
        self._start_task(
            self.client.disconnect,
            lambda _result=None: self._recovery_after_stop(),
            lambda exc: self._recovery_after_stop(),
        )

    def _recovery_after_stop(self) -> None:
        if not self._recovering:
            return
        self._busy = False
        self._schedule_recovery()

    def _schedule_recovery(self) -> None:
        if not self._recovering or self.state != STATE_RECONNECTING:
            return
        if not self._trader_on() and not self.store.get_setting("always_on", True):
            if self._reconnect_attempt >= 3:
                self._give_up_recovery()
                return
        index = min(self._reconnect_attempt, len(RECONNECT_DELAYS) - 1)
        QTimer.singleShot(RECONNECT_DELAYS[index] * 1000, self._recovery_attempt)

    def _give_up_recovery(self) -> None:
        self._recovering = False
        self._failed_servers.clear()
        self._busy = False
        self.state = STATE_IDLE
        self.connected_at = None
        self._log("auto reconnect gave up")
        if self.store.get_setting("mr_network", True):
            self._log("mr network: every candidate exit failed; waiting for the user")
            self._mr_notice(t(self.lang, "mr_network_gave_up"))
        self._render_state()
        self._update_tray()
        self._set_hint(t(self.lang, "auto_reconnect_failed"))

    def _recovery_attempt(self) -> None:
        if not self._recovering or self._busy or self.state != STATE_RECONNECTING:
            return
        server = self._recovery_server()
        if server is None:
            self._failed_servers.clear()
            self._log("every server failed this cycle; starting over")
            server = self._recovery_server()
        if server is None:
            self._reconnect_attempt += 1
            self._schedule_recovery()
            return
        previous = self.current_server
        if previous is None or server.id != previous.id:
            self._log(f"switching server to {server.name}")
            self._set_hint(t(self.lang, "switching_server", name=server.name))
            self.store.select_server(server.id)
            self.current_server = server
            self.refresh_table()
            if self.store.get_setting("mr_network", True):
                self._mr_notice(t(self.lang, "mr_network_notice", name=server.name))
        self._connect_async()

    def _mr_notice(self, message: str) -> None:
        """Tray notification signed by Mr. Network, the assistant."""
        if self.tray.isVisible():
            self.tray.showMessage(
                t(self.lang, "mr_network_title"),
                message,
                connected_icon(),
                6000,
            )

    def _bootstrap_next_server(self) -> Optional[VpnServer]:
        """Next exit to probe while looking for a working path on a filtered uplink."""
        prefer = (
            (lambda s: national_compatible(s.link))
            if self._national_prefers_compatible()
            else None
        )
        ranked = rank_servers(
            self.store.profile.servers,
            self.pings,
            self.delays,
            exclude=self._failed_servers,
            prefer=prefer,
        )
        return ranked[0] if ranked else None

    def _recovery_server(self) -> Optional[VpnServer]:
        # Trader is pinned to the user's chosen config; no failover at all.
        if self._trader_on():
            server = self.current_server or self.store.profile.selected_server
            if server is not None and not server.is_info:
                return server
            return self.store.profile.selected_server
        # The assistant ranks every exit so the replacement is the best one
        # still available, not just the last server.
        if self.store.get_setting("smart_connect", False) or self.store.get_setting("mr_network", True):
            prefer = (
                (lambda s: national_compatible(s.link))
                if self._national_prefers_compatible()
                else None
            )
            ranked = rank_servers(
                self.store.profile.servers,
                self.pings,
                self.delays,
                exclude=self._failed_servers,
                prefer=prefer,
            )
            return ranked[0] if ranked else None
        if self.current_server is not None and not self.current_server.is_info:
            return self.current_server
        return next(
            (s for s in self.store.profile.servers if not s.is_info), None
        )

    # ------------------------------------------------------------------ state / chips

    def _set_state(self, state: str) -> None:
        self.state = state
        self._render_state()
        self._update_tray()

    def _render_state(self) -> None:
        if not hasattr(self, "connect_button"):
            return
        if self.state == STATE_CONNECTED and self.current_server:
            status = t(self.lang, "connected_to", name=self.current_server.name)
            dot = SUCCESS
            button = t(self.lang, "disconnect")
            enabled = True
            self.delay_chip.setVisible(True)
            self.uptime_chip.setVisible(True)
        elif self.state == STATE_RECONNECTING:
            status = t(self.lang, "reconnecting")
            dot = WARN
            button = t(self.lang, "disconnect")
            enabled = True
            self.delay_chip.setVisible(False)
            self.uptime_chip.setVisible(False)
        elif self.state == STATE_CONNECTING:
            status = t(self.lang, "connecting")
            dot = WARN
            button = t(self.lang, "connecting")
            enabled = False
            self.delay_chip.setVisible(False)
            self.uptime_chip.setVisible(False)
        elif self.state == STATE_DISCONNECTING:
            status = t(self.lang, "disconnecting")
            dot = WARN
            button = t(self.lang, "disconnecting")
            enabled = False
        elif self._trader_blocked:
            status = t(self.lang, "trader_blocked_status")
            dot = WARN
            button = t(self.lang, "connect")
            enabled = not self._busy
            self.delay_chip.setVisible(False)
            self.uptime_chip.setVisible(False)
        else:
            status = t(self.lang, "status_idle")
            dot = "#5B6B80"
            button = t(self.lang, "connect")
            enabled = not self._busy
            # Keep the latency chip visible when there are measurements even
            # while idle; the user should be able to see results between uses.
            server_id = self.current_server.id if self.current_server else 0
            has_measurement = (
                self.delays.get(server_id) is not None
                or self.pings.get(server_id) is not None
            )
            self.delay_chip.setVisible(has_measurement)
            self.uptime_chip.setVisible(False)

        self.status_label.setText(status)
        self.status_dot.setStyleSheet(f"color: {dot}; font-size: 11px;")
        self.connect_button.setText(button)
        self.connect_button.setToolTip(button)
        self.connect_button.setAccessibleName(button)
        self.connect_button.setEnabled(enabled)
        self.connect_button.setProperty(
            "state", "on" if self.state in (STATE_CONNECTED, STATE_RECONNECTING) else "off"
        )
        self.connect_button.style().unpolish(self.connect_button)
        self.connect_button.style().polish(self.connect_button)
        if hasattr(self.connect_button, "set_visual_state"):
            self.connect_button.set_visual_state(self.state)
        self._update_proxy_chip()

    def _refresh_metrics(self) -> None:
        server = self.current_server
        if server:
            latency = self.delays.get(server.id)
            ping = self.pings.get(server.id)
            # Show whichever measurement is available (delay beats ping).
            text = (
                f"{t(self.lang, 'latency')}: {self._fmt_ms(latency)}"
                if latency is not None
                else (
                    f"{t(self.lang, 'ping')}: {self._fmt_ms(ping)}"
                    if ping is not None else None
                )
            )
            if text:
                self.delay_chip.setText(text)
                self.delay_chip.setObjectName("chipOk" if self.state == STATE_CONNECTED else "chip")
                self.delay_chip.style().unpolish(self.delay_chip)
                self.delay_chip.style().polish(self.delay_chip)
        self._update_uptime()
        self._refresh_table_metrics()

    def _refresh_table_metrics(self) -> None:
        """Refresh the ping/delay cells of every server in every profile."""
        for index in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(index)
            for child in range(group.childCount()):
                item = group.child(child)
                data = item.data(0, Qt.UserRole)
                if not data or item.data(0, Qt.UserRole + 1) != "server":
                    continue
                server_id = data[1]
                ping = self.pings.get(server_id)
                delay = self.delays.get(server_id)
                item.setText(3, self._fmt_ms(ping))
                item.setForeground(3, self._ms_color(ping))
                item.setText(4, self._fmt_ms(delay))
                item.setForeground(4, self._ms_color(delay))

    def _update_uptime(self) -> None:
        if self.state != STATE_CONNECTED or self.connected_at is None:
            return
        seconds = int(time.monotonic() - self.connected_at)
        self.uptime_chip.setText(f"{t(self.lang, 'uptime')}: {self._format_duration(seconds)}")

    @staticmethod
    def _format_duration(seconds: int) -> str:
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        if hours:
            return f"{hours:02d}:{minutes:02d}:{secs:02d}"
        return f"{minutes:02d}:{secs:02d}"

    def _national_mode_active(self) -> bool:
        """True when the national-network setting or detection applies."""
        return bool(
            self.store.get_setting("national_network", False)
            or getattr(self, "_network_mode", "open") == "national"
        )

    def _national_prefers_compatible(self) -> bool:
        return (
            self.store.get_setting("mr_network", True)
            and not self.store.get_setting("trader", False)
            and self._national_mode_active()
        )

    def _detect_network_mode(self) -> None:
        """Best-effort background check for the national whitelist network."""
        self._start_task(
            lambda: network_mode(1.0),
            self._network_mode_done,
            lambda _exc: None,
        )

    def _network_mode_done(self, mode: object) -> None:
        self._network_mode = str(mode or "offline")
        if hasattr(self, "network_chip"):
            self._update_network_chip()
        if self._network_mode == "national":
            self._log("national network detected; compatible exits are preferred in Mr. Network")
            if not getattr(self, "_national_notified", False):
                self._national_notified = True
                self._set_hint(t(self.lang, "national_network_hint"))
                if self.tray.isVisible():
                    self._mr_notice(t(self.lang, "national_network_notice"))

    def _update_network_chip(self) -> None:
        """Mr. Network status: on by default, toggleable from settings."""
        if not hasattr(self, "network_chip"):
            return
        if self.store.get_setting("mr_network", True):
            if self._national_mode_active():
                self.network_chip.setText(t(self.lang, "national_network_chip"))
                self.network_chip.setToolTip(t(self.lang, "national_network_hint"))
            else:
                self.network_chip.setText(t(self.lang, "mr_network_active"))
                self.network_chip.setToolTip(t(self.lang, "mr_network_identity"))
            self.network_chip.setObjectName("chipOk")
        else:
            self.network_chip.setText(t(self.lang, "mr_network_off"))
            self.network_chip.setToolTip(t(self.lang, "mr_network_identity"))
            self.network_chip.setObjectName("chip")
        self.network_chip.style().unpolish(self.network_chip)
        self.network_chip.style().polish(self.network_chip)

    def _update_proxy_chip(self) -> None:
        if not hasattr(self, "proxy_chip"):
            return
        tun_active = bool(getattr(self.client, "tun_active", False))
        if self.state == STATE_CONNECTED and tun_active:
            self.proxy_chip.setText(t(self.lang, "tun_on"))
            self.proxy_chip.setObjectName("chipOk")
        elif self.state == STATE_CONNECTED and self.store.get_setting("use_system_proxy", True):
            port = self.client.http_port
            self.proxy_chip.setText(t(self.lang, "proxy_on", port=port))
            self.proxy_chip.setObjectName("chipOk")
        else:
            self.proxy_chip.setText(t(self.lang, "proxy_off"))
            self.proxy_chip.setObjectName("chip")
        self.proxy_chip.style().unpolish(self.proxy_chip)
        self.proxy_chip.style().polish(self.proxy_chip)

    def _update_engine_chip(self) -> None:
        binary = find_binary()
        if binary:
            self.engine_chip.setText(f"{t(self.lang, 'engine')}: {t(self.lang, 'engine_found')}")
            self.engine_chip.setObjectName("chipOk")
        else:
            self.engine_chip.setText(f"{t(self.lang, 'engine')}: {t(self.lang, 'engine_missing')}")
            self.engine_chip.setObjectName("chipBad")
        self.engine_chip.style().unpolish(self.engine_chip)
        self.engine_chip.style().polish(self.engine_chip)

    def _set_hint(self, text: str) -> None:
        self.hint_label.setText(text)

    def _log(self, message: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self._events.append(f"[{stamp}] {message}")

    # ------------------------------------------------------------------ dialogs

    def _open_settings(self) -> None:
        dialog = SettingsDialog(
            self.lang,
            self.store.settings,
            self,
            version=__version__,
            on_check_updates=self._check_update,
        )
        if dialog.exec() != QDialog.Accepted:
            return
        values = dialog.values()
        language_changed = values["language"] != self.lang
        theme_changed = values["theme"] != self.store.get_setting("theme", "dark")
        trader_was = bool(self.store.get_setting("trader", False))
        # National-network invariants: it needs Mr. Network and excludes Trader.
        if values.get("national_network"):
            values["mr_network"] = True
            values["trader"] = False
        if not values.get("mr_network") or values.get("trader"):
            values["national_network"] = False
        for key, value in values.items():
            self.store.settings[key] = value
        self.store.save()
        trader_now = bool(values.get("trader", False))
        if trader_now != trader_was:
            if trader_now:
                self._set_hint(t(self.lang, "trader_on"))
            elif self._trader_blocked:
                self._set_hint(t(self.lang, "trader_off"))
                self._disconnect_async(quiet=True)
            else:
                self._set_hint(t(self.lang, "trader_off"))
        self._update_network_chip()
        if theme_changed:
            self._apply_stylesheet()
            self._update_theme_button()
        if language_changed:
            self.apply_language(values["language"], persist=False)
        if self.state == STATE_CONNECTED:
            self._set_hint(t(self.lang, "hint_ready"))

    def _open_logs(self) -> None:
        def fetch() -> str:
            app_lines = "\n".join(self._events)
            engine = self.client.logs(20000)
            return f"{app_lines}\n\n----- xray -----\n{engine}"

        LogsDialog(self.lang, fetch, self, version=__version__).exec()

    def _open_about(self) -> None:
        AboutDialog(self.lang, __version__, self).exec()

    # ------------------------------------------------------------------ tray / lifecycle

    def _tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.Trigger,
            QSystemTrayIcon.DoubleClick,
        ):
            self._show_window()

    def _show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _update_tray(self) -> None:
        connected = self.state in (STATE_CONNECTED, STATE_RECONNECTING)
        # Green shield while connected, blue shield otherwise — both in the
        # tray and in the window title/header.
        icon = connected_icon() if connected else app_icon()
        self.tray.setIcon(icon)
        self.setWindowIcon(icon)
        if hasattr(self, "logo_label"):
            self.logo_label.setPixmap(icon.pixmap(46, 46))
        if self.state == STATE_CONNECTED and self.current_server:
            self.tray.setToolTip(f"SchnellVPN \u00b7 {t(self.lang, 'connected_to', name=self.current_server.name)}")
            self.tray_connect_action.setText(t(self.lang, "disconnect"))
        elif self.state == STATE_RECONNECTING:
            self.tray.setToolTip(f"SchnellVPN \u00b7 {t(self.lang, 'reconnecting')}")
            self.tray_connect_action.setText(t(self.lang, "disconnect"))
        elif self._trader_blocked:
            self.tray.setToolTip(f"SchnellVPN \u00b7 {t(self.lang, 'trader_blocked_status')}")
            self.tray_connect_action.setText(t(self.lang, "connect"))
        else:
            self.tray.setToolTip("SchnellVPN")
            self.tray_connect_action.setText(t(self.lang, "connect"))

    def _quit(self) -> None:
        if self._trader_protected() and not self._confirm_trader_release("trader_quit_confirm"):
            return
        self._quitting = True
        try:
            self.shutdown()
        except Exception as exc:  # noqa: BLE001 - quitting must never stall
            self._log(f"shutdown error: {exc}")
        QApplication.quit()

    def shutdown(self) -> None:
        self._recovering = False
        self._stop_monitor()
        self._timers["uptime"].stop()
        self._timers["speed"].stop()
        try:
            if self.client.runner.running or self.client.connected:
                self.client.disconnect()
        except Exception as exc:  # noqa: BLE001 - best effort on exit
            self._log(f"shutdown error: {exc}")
        self.tray.hide()

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange and hasattr(self, "_backdrop"):
            self._backdrop.sync_snow()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._quitting:
            self.shutdown()
            event.accept()
            return
        tray_usable = self.tray.isVisible() and (
            sys.platform == "win32" or QSystemTrayIcon.isSystemTrayAvailable()
        )
        if self.store.get_setting("minimize_to_tray", True) and tray_usable:
            event.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(
                    "SchnellVPN",
                    t(self.lang, "tray_hint"),
                    connected_icon()
                    if self.state == STATE_CONNECTED
                    else app_icon(),
                    3000,
                )
            return
        if self._trader_protected() and not self._confirm_trader_release("trader_quit_confirm"):
            event.ignore()
            return
        self._quitting = True
        self.shutdown()
        event.accept()

    # ------------------------------------------------------------------ helpers

    def _start_task(
        self,
        fn: Callable[[], object],
        ok: Optional[Callable] = None,
        err: Optional[Callable] = None,
    ) -> Task:
        task = Task(fn, self)
        # Connect before the thread starts: a task that fails instantly (for
        # example with no internet) must still reach the UI instead of leaving
        # it stuck waiting for a signal that was already emitted.
        task.ok.connect(ok or (lambda _result: None), Qt.QueuedConnection)
        task.err.connect(err or (lambda _exc: None), Qt.QueuedConnection)
        self._tasks.append(task)
        if len(self._tasks) > 64:
            self._tasks = [t for t in self._tasks if t is not None][-32:]
        task.start()
        return task
