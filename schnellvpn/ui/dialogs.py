"""Dialogs: import, server editor, settings, logs, share and about."""

from __future__ import annotations

import io
import platform
import re
import threading
from typing import Callable, Optional

import segno
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, QUrlQuery, Signal
from PySide6.QtGui import QColor, QDesktopServices, QIntValidator, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import billing
from ..core.billing import CheckoutResult, OrderStatus, Plan
from ..core.links import LinkError, is_info_link, parse_outbound
from ..core.models import VpnServer
from ..core.runner import app_data_dir, find_binary
from .i18n import LANGS, t

REPORT_EMAIL = "amirHosseinzarei.org@gmail.com"
ACCEPT_RE = re.compile(
    r"(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})\S*\s+from\s+(\S+)\s+"
    r"accepted\s+(tcp|udp):(\S+)"
)
MAX_CONNECTIONS = 500


def link_style() -> str:
    """Violet link colour that keeps readable contrast on both themes."""
    return 'style="color: #8F8DFF;"'


class BaseDialog(QDialog):
    def __init__(self, lang: str, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.lang = lang
        self.setModal(True)
        self.setMinimumWidth(440)

    def tr_(self, key: str, **values) -> str:
        return t(self.lang, key, **values)


def _buttons(dialog: QDialog, lang: str, save_key: str = "save") -> QDialogButtonBox:
    box = QDialogButtonBox()
    accept = box.addButton(t(lang, save_key), QDialogButtonBox.AcceptRole)
    cancel = box.addButton(t(lang, "cancel"), QDialogButtonBox.RejectRole)
    accept.setDefault(True)
    cancel.setAutoDefault(False)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


class ImportDialog(BaseDialog):
    def __init__(self, lang: str, parent: Optional[QWidget] = None):
        super().__init__(lang, parent)
        self.setWindowTitle(self.tr_("import_title"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        hint = QLabel(self.tr_("import_hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.editor = QPlainTextEdit()
        self.editor.setLayoutDirection(Qt.LeftToRight)
        self.editor.setPlaceholderText(self.tr_("import_placeholder"))
        self.editor.setMinimumHeight(150)
        layout.addWidget(self.editor)

        self.error = QLabel("")
        self.error.setStyleSheet("color: #F87171; font-size: 11px;")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)

        box = QDialogButtonBox()
        ok = box.addButton(self.tr_("import_button"), QDialogButtonBox.AcceptRole)
        cancel = box.addButton(self.tr_("cancel"), QDialogButtonBox.RejectRole)
        ok.setDefault(True)
        cancel.setAutoDefault(False)
        ok.clicked.connect(self._accept)
        cancel.clicked.connect(self.reject)
        layout.addWidget(box)

    def _accept(self) -> None:
        if not self.text().strip():
            self.error.setText(self.tr_("invalid_url"))
            return
        self.accept()

    def text(self) -> str:
        return self.editor.toPlainText()


class EditProfileDialog(BaseDialog):
    """Create or edit a profile: its display name and its subscription URL."""

    def __init__(
        self,
        lang: str,
        name: str = "",
        url: str = "",
        editing: bool = False,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(lang, parent)
        self.setWindowTitle(self.tr_("edit_profile" if editing else "new_profile"))
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        form = QFormLayout()
        form.setSpacing(10)
        self.name_edit = QLineEdit(name)
        self.name_edit.setPlaceholderText(self.tr_("profile_name"))
        self.url_edit = QPlainTextEdit(url)
        self.url_edit.setLayoutDirection(Qt.LeftToRight)
        self.url_edit.setMinimumHeight(70)
        self.url_edit.setPlaceholderText(self.tr_("subscription_url_hint"))
        form.addRow(self.tr_("profile_name"), self.name_edit)
        form.addRow(self.tr_("subscription_url"), self.url_edit)
        layout.addLayout(form)

        hint = QLabel(self.tr_("profile_url_hint"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.error = QLabel("")
        self.error.setStyleSheet("color: #F87171; font-size: 11px;")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, lang))

    def accept(self) -> None:
        name = self.name_edit.text().strip()
        url = self.url_edit.toPlainText().strip()
        if not name:
            self.error.setText(self.tr_("profile_name"))
            return
        if url and not url.lower().startswith(("http://", "https://")):
            self.error.setText(self.tr_("invalid_subscription_url"))
            return
        super().accept()

    def values(self) -> tuple[str, str]:
        return self.name_edit.text().strip(), self.url_edit.toPlainText().strip()


class EditServerDialog(BaseDialog):
    def __init__(self, lang: str, server: VpnServer, parent: Optional[QWidget] = None):
        super().__init__(lang, parent)
        self.server = server
        self.setWindowTitle(self.tr_("edit_server"))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(10)

        self.name_edit = QLineEdit(server.name)
        self.link_edit = QPlainTextEdit(server.link)
        self.link_edit.setLayoutDirection(Qt.LeftToRight)
        self.link_edit.setMinimumHeight(110)
        form.addRow(self.tr_("name"), self.name_edit)
        form.addRow(self.tr_("link"), self.link_edit)
        layout.addLayout(form)

        self.error = QLabel("")
        self.error.setStyleSheet("color: #F87171; font-size: 11px;")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        layout.addWidget(_buttons(self, lang))

    def accept(self) -> None:
        link = self.link_edit.toPlainText().strip()
        if not link:
            self.error.setText(self.tr_("invalid_url"))
            return
        try:
            parse_outbound(link)
        except LinkError as exc:
            self.error.setText(str(exc))
            return
        self.server.name = self.name_edit.text().strip() or self.server.name
        self.server.link = link
        super().accept()


class SettingsDialog(BaseDialog):
    def __init__(
        self,
        lang: str,
        settings: dict,
        parent: Optional[QWidget] = None,
        version: str = "",
        on_check_updates: Optional[Callable[[], None]] = None,
        selected_link: str = "",
    ):
        super().__init__(lang, parent)
        self.settings = dict(settings)
        self.version = version
        self.selected_link = (selected_link or "").strip()
        self.emergency_link = str(self.settings.get("emergency_link", "") or "").strip()
        self.setWindowTitle(self.tr_("settings"))
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        tabs = QTabWidget()
        self.tabs = tabs
        tabs.addTab(self._build_general(), self.tr_("general"))
        tabs.addTab(self._build_about(on_check_updates), self.tr_("about"))
        layout.addWidget(tabs)
        layout.addWidget(_buttons(self, lang))

    def _build_general(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        settings = self.settings
        form = QFormLayout()
        form.setSpacing(10)

        self.language = QComboBox()
        labels = {"fa": "فارسی", "en": "English", "de": "Deutsch"}
        for code in LANGS:
            self.language.addItem(labels[code], code)
        index = self.language.findData(settings.get("language", "fa"))
        self.language.setCurrentIndex(max(0, index))

        self.theme = QComboBox()
        self.theme.addItem(self.tr_("dark"), "dark")
        self.theme.addItem(self.tr_("light"), "light")
        index = self.theme.findData(settings.get("theme", "dark"))
        self.theme.setCurrentIndex(max(0, index))

        self.socks = QLineEdit(str(settings.get("socks_port", 10808)))
        self.socks.setValidator(QIntValidator(1024, 65535, self))
        self.http = QLineEdit(str(settings.get("http_port", 10809)))
        self.http.setValidator(QIntValidator(1024, 65535, self))

        self.system_proxy = QCheckBox(self.tr_("use_system_proxy"))
        self.system_proxy.setChecked(bool(settings.get("use_system_proxy", True)))
        self.use_tun = QCheckBox(self.tr_("use_tun"))
        self.use_tun.setChecked(bool(settings.get("use_tun", False)))
        self.use_tun.setToolTip(self.tr_("use_tun_hint"))
        self.use_tun.toggled.connect(self._sync_proxy_enable)
        self.tray = QCheckBox(self.tr_("minimize_to_tray"))
        self.tray.setChecked(bool(settings.get("minimize_to_tray", True)))
        self.smart_connect = QCheckBox(self.tr_("smart_connect"))
        self.smart_connect.setChecked(bool(settings.get("smart_connect", False)))
        self.always_on = QCheckBox(self.tr_("always_on"))
        self.always_on.setChecked(bool(settings.get("always_on", True)))
        self.mr_network = QCheckBox(self.tr_("mr_network_setting"))
        self.mr_network.setChecked(bool(settings.get("mr_network", True)))
        self.trader = QCheckBox(self.tr_("trader_setting"))
        self.trader.setChecked(bool(settings.get("trader", False)))
        self.trader.setToolTip(self.tr_("trader_hint"))

        form.addRow(self.tr_("language"), self.language)
        form.addRow(self.tr_("theme"), self.theme)
        form.addRow(self.tr_("socks_port"), self.socks)
        form.addRow(self.tr_("http_port"), self.http)
        form.addRow("", self.system_proxy)
        form.addRow("", self.use_tun)
        form.addRow("", self.tray)
        form.addRow("", self.smart_connect)
        form.addRow("", self.always_on)
        form.addRow("", self.mr_network)
        form.addRow("", self.trader)
        layout.addLayout(form)
        self._sync_proxy_enable()
        layout.addWidget(self._build_emergency())

        binary = find_binary()
        engine_caption = QLabel(f"{self.tr_('engine')}:")
        engine_path = QLabel(str(binary) if binary else self.tr_("engine_missing"))
        engine_path.setLayoutDirection(Qt.LeftToRight)
        engine_path.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        engine_path.setWordWrap(True)
        engine_path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        for label in (engine_caption, engine_path):
            label.setStyleSheet("color: #9A9AD0; font-size: 11px;")
        layout.addWidget(engine_caption)
        layout.addWidget(engine_path)

        note = QLabel(self.tr_("startup_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: #9A9AD0; font-size: 11px;")
        layout.addWidget(note)

        folder_row = QHBoxLayout()
        open_folder = QPushButton(self.tr_("open_folder"))
        open_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(app_data_dir())))
        )
        folder_row.addWidget(open_folder)
        folder_row.addStretch(1)
        layout.addLayout(folder_row)
        layout.addStretch(1)
        return page

    @staticmethod
    def _valid_emergency(link: str) -> bool:
        clean = (link or "").strip()
        if not clean or clean.lower().startswith(("http://", "https://")):
            return False
        if is_info_link(clean):
            return False
        try:
            parse_outbound(clean)
        except LinkError:
            return False
        return True

    def _build_emergency(self) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.setSpacing(6)

        title = QLabel(self.tr_("emergency_section"))
        title.setStyleSheet("font-weight: 600;")
        layout.addWidget(title)

        hint = QLabel(self.tr_("emergency_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #9A9AD0; font-size: 11px;")
        layout.addWidget(hint)

        self.emergency_edit = QLineEdit(self.emergency_link)
        self.emergency_edit.setLayoutDirection(Qt.LeftToRight)
        self.emergency_edit.setPlaceholderText("vless://...")
        self.emergency_edit.textChanged.connect(self._sync_emergency_status)
        layout.addWidget(self.emergency_edit)

        self.emergency_status = QLabel("")
        self.emergency_status.setStyleSheet("font-size: 11px;")
        layout.addWidget(self.emergency_status)

        row = QHBoxLayout()
        save_selected = QPushButton(self.tr_("emergency_save_selected"))
        save_selected.clicked.connect(self._save_selected_emergency)
        row.addWidget(save_selected)
        show_qr = QPushButton(self.tr_("emergency_show_qr"))
        show_qr.clicked.connect(self._show_emergency_qr)
        row.addWidget(show_qr)
        clear = QPushButton(self.tr_("emergency_clear"))
        clear.clicked.connect(self.emergency_edit.clear)
        row.addWidget(clear)
        row.addStretch(1)
        layout.addLayout(row)
        self._sync_emergency_status()
        return box

    def _sync_emergency_status(self, _text: str = "") -> None:
        valid = self._valid_emergency(self.emergency_edit.text())
        if valid:
            self.emergency_status.setText(self.tr_("emergency_saved"))
            self.emergency_status.setStyleSheet("color: #34D399; font-size: 11px;")
        else:
            self.emergency_status.setText(
                self.tr_("emergency_empty")
                if not self.emergency_edit.text().strip()
                else self.tr_("emergency_invalid")
            )
            self.emergency_status.setStyleSheet("color: #9A9AD0; font-size: 11px;")

    def _save_selected_emergency(self) -> None:
        if not self._valid_emergency(self.selected_link):
            self.emergency_status.setText(self.tr_("emergency_invalid"))
            self.emergency_status.setStyleSheet("color: #F87171; font-size: 11px;")
            return
        self.emergency_edit.setText(self.selected_link)

    def _show_emergency_qr(self) -> None:
        link = self.emergency_edit.text().strip()
        if not self._valid_emergency(link):
            self.emergency_status.setText(self.tr_("emergency_need_link"))
            self.emergency_status.setStyleSheet("color: #F87171; font-size: 11px;")
            return
        ShareDialog(
            self.lang,
            link,
            copied_key="share_copied",
            parent=self,
            title=self.tr_("emergency_qr_title"),
        ).exec()

    def _build_about(
        self, on_check_updates: Optional[Callable[[], None]]
    ) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        update_row = QHBoxLayout()
        version_label = QLabel(self.tr_("version", version=self.version))
        version_label.setStyleSheet("color: #9A9AD0; font-size: 11.5px;")
        update_row.addWidget(version_label)
        update_row.addStretch(1)
        check_update = QPushButton(self.tr_("check_update"))
        if on_check_updates is not None:
            check_update.clicked.connect(on_check_updates)
        else:
            check_update.setEnabled(False)
        update_row.addWidget(check_update)
        layout.addLayout(update_row)

        body = QLabel(self.tr_("about_body"))
        body.setWordWrap(True)
        layout.addWidget(body)

        engine = QLabel(f"{self.tr_('engine')}: Xray-core")
        engine.setStyleSheet("color: #9A9AD0; font-size: 11.5px;")
        engine.setLayoutDirection(Qt.LeftToRight)
        layout.addWidget(engine)

        developer = QLabel(
            f'{self.tr_("developer")}: '
            f'<a {link_style()} href="https://github.com/A-z-exe">'
            "A-z-exe (Amirhosseinzarei)</a>"
        )
        developer.setOpenExternalLinks(True)
        layout.addWidget(developer)

        support = QLabel(
            f'{self.tr_("support")}: '
            f'<a {link_style()} href="https://t.me/SchnellVPN">t.me/SchnellVPN</a>'
        )
        support.setOpenExternalLinks(True)
        layout.addWidget(support)

        email = QLabel(
            f'<a {link_style()} href="mailto:{REPORT_EMAIL}">{REPORT_EMAIL}</a>'
        )
        email.setOpenExternalLinks(True)
        email.setLayoutDirection(Qt.LeftToRight)
        layout.addWidget(email)

        repository = QLabel(
            f'<a {link_style()} href="https://github.com/A-z-exe/SchnellVPN">'
            "github.com/A-z-exe/SchnellVPN</a>"
        )
        repository.setOpenExternalLinks(True)
        layout.addWidget(repository)
        layout.addStretch(1)
        return page

    def _sync_proxy_enable(self, _checked: bool = False) -> None:
        """TUN tunnels the whole system, so the WinINET proxy is redundant."""
        self.system_proxy.setEnabled(not self.use_tun.isChecked())

    def values(self) -> dict:
        def port(edit: QLineEdit, fallback: int) -> int:
            text = edit.text().strip()
            return int(text) if text.isdigit() else fallback

        return {
            "language": self.language.currentData(),
            "theme": self.theme.currentData(),
            "socks_port": port(self.socks, int(self.settings.get("socks_port", 10808))),
            "http_port": port(self.http, int(self.settings.get("http_port", 10809))),
            "use_system_proxy": self.system_proxy.isChecked(),
            "use_tun": self.use_tun.isChecked(),
            "minimize_to_tray": self.tray.isChecked(),
            "smart_connect": self.smart_connect.isChecked(),
            "always_on": self.always_on.isChecked(),
            "mr_network": self.mr_network.isChecked(),
            "trader": self.trader.isChecked(),
            "emergency_link": self.emergency_edit.text().strip(),
        }


class LogsDialog(BaseDialog):
    def __init__(
        self,
        lang: str,
        fetch_logs: Callable[[], str],
        parent: Optional[QWidget] = None,
        version: str = "",
    ):
        super().__init__(lang, parent)
        self.setWindowTitle(self.tr_("logs"))
        self.resize(780, 520)
        self._fetch = fetch_logs
        self.version = version
        self._seen: set[tuple[str, str, str, str]] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(8)

        self.tabs = QTabWidget()
        connections = QWidget()
        conn_layout = QVBoxLayout(connections)
        conn_layout.setContentsMargins(10, 10, 10, 10)
        self.conn_view = QTableWidget(0, 4)
        self.conn_view.setHorizontalHeaderLabels(
            [
                self.tr_("time"),
                self.tr_("network"),
                self.tr_("destination"),
                self.tr_("source"),
            ]
        )
        self.conn_view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.conn_view.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.conn_view.setSelectionMode(QAbstractItemView.SingleSelection)
        self.conn_view.verticalHeader().setVisible(False)
        self.conn_view.verticalHeader().setDefaultSectionSize(30)
        self.conn_view.setFocusPolicy(Qt.NoFocus)
        header = self.conn_view.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setHighlightSections(False)
        conn_layout.addWidget(self.conn_view)
        self.conn_empty = QLabel(self.tr_("no_connections"))
        self.conn_empty.setObjectName("hint")
        self.conn_empty.setAlignment(Qt.AlignCenter)
        conn_layout.addWidget(self.conn_empty)
        self.tabs.addTab(connections, self.tr_("connections"))

        logs_page = QWidget()
        logs_layout = QVBoxLayout(logs_page)
        logs_layout.setContentsMargins(10, 10, 10, 10)
        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.view.setLayoutDirection(Qt.LeftToRight)
        font = self.view.font()
        font.setFamily("Cascadia Mono")
        font.setPointSize(9)
        self.view.setFont(font)
        logs_layout.addWidget(self.view)
        self.tabs.addTab(logs_page, self.tr_("logs"))
        layout.addWidget(self.tabs)

        hint = QLabel(self.tr_("report_hint"))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        row = QHBoxLayout()
        report = QPushButton(self.tr_("report_bug"))
        report.clicked.connect(self._report)
        row.addWidget(report)
        copy = QPushButton(self.tr_("copy_logs"))
        copy.clicked.connect(self._copy_logs)
        row.addWidget(copy)
        row.addStretch(1)
        refresh = QPushButton(self.tr_("refresh"))
        refresh.clicked.connect(self.refresh)
        row.addWidget(refresh)
        close = QPushButton(self.tr_("close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)

        self._feedback = QLabel("")
        self._feedback.setStyleSheet("color: #34D399; font-size: 11px;")
        self._feedback.setWordWrap(True)
        layout.addWidget(self._feedback)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(2000)
        self.refresh()

    def refresh(self) -> None:
        text = self._fetch() or ""
        bar = self.view.verticalScrollBar()
        at_bottom = bar.value() >= bar.maximum() - 4
        self.view.setPlainText(text)
        if at_bottom:
            bar.setValue(bar.maximum())
        self._harvest(text)

    def _harvest(self, text: str) -> None:
        fresh: list[tuple[str, str, str, str]] = []
        for match in ACCEPT_RE.finditer(text):
            key = match.groups()
            if key in self._seen:
                continue
            self._seen.add(key)
            fresh.append(key)
        if not fresh:
            return
        for stamp, source, network, destination in fresh:
            self.conn_view.insertRow(0)
            values = (stamp[11:], network, destination, source)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(
                    Qt.AlignCenter
                    if column == 1
                    else Qt.AlignLeft | Qt.AlignVCenter
                )
                if column == 3:
                    item.setForeground(QColor("#9A9AD0"))
                self.conn_view.setItem(0, column, item)
        while self.conn_view.rowCount() > MAX_CONNECTIONS:
            self.conn_view.removeRow(self.conn_view.rowCount() - 1)
        self.conn_empty.setVisible(self.conn_view.rowCount() == 0)

    def _report_body(self) -> str:
        header = (
            f"SchnellVPN {self.version}\n"
            f"{platform.platform()}\n"
        )
        logs = self.view.toPlainText()
        return f"{header}\n----- logs (tail) -----\n{logs[-1600:]}"

    def _report(self) -> None:
        logs = self.view.toPlainText()
        body = self._report_body()
        app = QApplication.instance()
        if app is not None:
            app.clipboard().setText(
                f"SchnellVPN {self.version}\n{platform.platform()}\n\n"
                f"----- logs -----\n{logs}"
            )
        url = QUrl(f"mailto:{REPORT_EMAIL}")
        query = QUrlQuery()
        query.addQueryItem("subject", f"SchnellVPN {self.version} bug report")
        query.addQueryItem("body", body)
        url.setQuery(query)
        opened = QDesktopServices.openUrl(url)
        self._feedback.setText(
            self.tr_("report_opened" if opened else "report_copied", email=REPORT_EMAIL)
        )

    def _copy_logs(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.clipboard().setText(self.view.toPlainText())
        self._feedback.setText(self.tr_("copied"))


def qr_pixmap(text: str, size: int = 220) -> QPixmap:
    qr = segno.make(text, error="m")
    buffer = io.BytesIO()
    qr.save(buffer, kind="png", scale=8, border=2, dark="#191950", light="#FFFFFF")
    pixmap = QPixmap()
    pixmap.loadFromData(buffer.getvalue())
    return pixmap.scaled(
        size,
        size,
        Qt.KeepAspectRatio,
        Qt.SmoothTransformation,
    )


class ShareDialog(BaseDialog):
    def __init__(
        self,
        lang: str,
        text: str,
        copied_key: str = "copied",
        parent: Optional[QWidget] = None,
        title: str = "",
    ):
        super().__init__(lang, parent)
        self.setWindowTitle(title or self.tr_("share"))
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(12)

        qr = QLabel()
        qr.setAlignment(Qt.AlignCenter)
        qr.setPixmap(qr_pixmap(text))
        layout.addWidget(qr)

        link = QLabel(text)
        link.setWordWrap(True)
        link.setTextInteractionFlags(Qt.TextSelectableByMouse)
        link.setLayoutDirection(Qt.LeftToRight)
        link.setAlignment(Qt.AlignCenter)
        link.setStyleSheet("color: #9A9AD0; font-size: 11px;")
        layout.addWidget(link)

        row = QHBoxLayout()
        copy = QPushButton(self.tr_("copy_link"))
        copy.clicked.connect(self._copy)
        row.addWidget(copy)
        row.addStretch(1)
        close = QPushButton(self.tr_("close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        layout.addLayout(row)
        self._text = text
        self._copied_key = copied_key
        self._feedback = QLabel("")
        self._feedback.setStyleSheet("color: #34D399; font-size: 11px;")
        self._feedback.setAlignment(Qt.AlignCenter)
        layout.addWidget(self._feedback)

    def _copy(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.clipboard().setText(self._text)
        self._feedback.setText(self.tr_(self._copied_key))


class AboutDialog(BaseDialog):
    def __init__(self, lang: str, version: str, parent: Optional[QWidget] = None):
        super().__init__(lang, parent)
        self.setWindowTitle(self.tr_("about"))
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(8)

        title = QLabel("SchnellVPN")
        title.setObjectName("title")
        layout.addWidget(title)

        subtitle = QLabel(self.tr_("version", version=version))
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        body = QLabel(self.tr_("about_body"))
        body.setWordWrap(True)
        layout.addWidget(body)

        layout.addSpacing(6)
        engine = QLabel(f"{self.tr_('engine')}: Xray-core")
        engine.setStyleSheet("color: #9A9AD0; font-size: 11.5px;")
        engine.setLayoutDirection(Qt.LeftToRight)
        layout.addWidget(engine)

        developer = QLabel(
            f'{self.tr_("developer")}: '
            f'<a {link_style()} href="https://github.com/A-z-exe">'
            "A-z-exe (Amirhosseinzarei)</a>"
        )
        developer.setOpenExternalLinks(True)
        layout.addWidget(developer)

        support = QLabel(
            f'{self.tr_("support")}: '
            f'<a {link_style()} href="https://t.me/SchnellVPN">t.me/SchnellVPN</a>'
        )
        support.setOpenExternalLinks(True)
        layout.addWidget(support)

        repository = QLabel(
            f'<a {link_style()} href="https://github.com/A-z-exe/SchnellVPN">'
            "github.com/A-z-exe/SchnellVPN</a>"
        )
        repository.setOpenExternalLinks(True)
        layout.addWidget(repository)

        layout.addStretch(1)
        box = QDialogButtonBox()
        close = box.addButton(self.tr_("close"), QDialogButtonBox.AcceptRole)
        close.clicked.connect(self.accept)
        layout.addWidget(box)


class _BgTask(QObject):
    """Runs a callable in a daemon thread, delivering the result on the UI thread."""

    ok = Signal(object)
    err = Signal(object)

    def __init__(self, fn: Callable[[], object], parent: Optional[QObject] = None):
        super().__init__(parent)
        self._fn = fn

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self.ok.emit(self._fn())
        except Exception as exc:  # noqa: BLE001 - surfaced in the UI
            self.err.emit(exc)


class BuyDialog(BaseDialog):
    """In-app storefront: pick a plan, pay with crypto, get the sub link.

    The dialog polls the billing worker while the customer pays (NOWPayments
    invoice), and hands the fresh subscription link back to the caller when
    the order is settled. If plans cannot be fetched, it degrades to opening
    the web checkout page.
    """

    def __init__(
        self,
        lang: str,
        default_email: str = "",
        resume_order_id: str = "",
        parent: Optional[QWidget] = None,
    ):
        super().__init__(lang, parent)
        self.setWindowTitle(self.tr_("buy_title"))
        self.setMinimumWidth(540)

        self._plans: list[Plan] = []
        self._order: Optional[CheckoutResult] = None
        self._poll_task: Optional[_BgTask] = None
        self._timers: list[QTimer] = []
        self.result_sub_link = ""
        self.result_username = ""
        self.result_plan_title = ""
        self.pending_order_id = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        plans_label = QLabel(self.tr_("buy_plans"))
        plans_label.setObjectName("subtitle")
        layout.addWidget(plans_label)

        self.plans_list = QListWidget()
        self.plans_list.setMinimumHeight(120)
        layout.addWidget(self.plans_list)

        form = QFormLayout()
        self.email_edit = QLineEdit(default_email)
        self.email_edit.setLayoutDirection(Qt.LeftToRight)
        self.email_edit.setPlaceholderText("name@example.com")
        form.addRow(self.tr_("buy_email"), self.email_edit)
        layout.addLayout(form)

        self.status_label = QLabel(self.tr_("buy_loading"))
        self.status_label.setObjectName("hint")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #9A9AD0; font-size: 12px;")
        layout.addWidget(self.status_label)

        self.buy_button = QPushButton(self.tr_("buy_now"))
        self.buy_button.setEnabled(False)
        self.buy_button.clicked.connect(self._start_checkout)
        layout.addWidget(self.buy_button)

        # -- payment panel (shown after the order exists) ----------------
        self.pay_panel = QWidget()
        pay_layout = QVBoxLayout(self.pay_panel)
        pay_layout.setContentsMargins(0, 8, 0, 0)
        pay_layout.setSpacing(6)
        pay_hint = QLabel(self.tr_("buy_payment_hint"))
        pay_hint.setWordWrap(True)
        pay_hint.setObjectName("hint")
        pay_layout.addWidget(pay_hint)
        self.pay_url_label = QLabel("")
        self.pay_url_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.pay_url_label.setLayoutDirection(Qt.LeftToRight)
        self.pay_url_label.setWordWrap(True)
        self.pay_url_label.setStyleSheet("font-size: 11px; color: #5EEAD4; word-break: break-all;")
        pay_layout.addWidget(self.pay_url_label)
        pay_row = QHBoxLayout()
        self.open_button = QPushButton(self.tr_("buy_open"))
        self.copy_button = QPushButton(self.tr_("copy"))
        self.open_button.clicked.connect(self._open_pay_url)
        self.copy_button.clicked.connect(self._copy_pay_url)
        pay_row.addWidget(self.open_button)
        pay_row.addWidget(self.copy_button)
        pay_row.addStretch(1)
        pay_layout.addLayout(pay_row)
        self.pay_panel.setVisible(False)
        layout.addWidget(self.pay_panel)

        # -- success panel -----------------------------------------------
        self.success_panel = QWidget()
        s_ok = QLabel(self.tr_("buy_paid"))
        s_ok.setStyleSheet("color: #34D399; font-size: 14px; font-weight: 600;")
        self.sub_link_label = QLabel("")
        self.sub_link_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.sub_link_label.setLayoutDirection(Qt.LeftToRight)
        self.sub_link_label.setWordWrap(True)
        self.sub_link_label.setStyleSheet("color: #5EEAD4; font-size: 12px; word-break: break-all;")
        s_copy = QPushButton(self.tr_("copy"))
        s_copy.clicked.connect(self._copy_sub_link)
        self.import_button = QPushButton(self.tr_("buy_import"))
        self.import_button.clicked.connect(self.accept)
        s_row = QHBoxLayout()
        s_row.addWidget(s_copy)
        s_row.addWidget(self.import_button)
        s_row.addStretch(1)
        success_layout = QVBoxLayout(self.success_panel)
        success_layout.setContentsMargins(0, 8, 0, 0)
        success_layout.setSpacing(6)
        success_layout.addWidget(s_ok)
        success_layout.addWidget(self.sub_link_label)
        success_layout.addLayout(s_row)
        self.success_panel.setVisible(False)
        layout.addWidget(self.success_panel)

        layout.addStretch(1)

        # -- bottom actions: always-visible cancel + conditional fallback --
        close_row = QHBoxLayout()
        self.web_fallback = QPushButton("🌐 " + self.tr_("buy_fallback"))
        self.web_fallback.clicked.connect(self._open_web_checkout)
        self.web_fallback.setVisible(False)
        self.web_fallback.setMinimumHeight(36)
        close_row.addWidget(self.web_fallback)
        close_row.addStretch(1)
        self.cancel_button = QPushButton(self.tr_("cancel"))
        self.cancel_button.setMinimumHeight(36)
        self.cancel_button.clicked.connect(self.reject)
        close_row.addWidget(self.cancel_button)
        layout.addLayout(close_row)

        if resume_order_id:
            self._resume(resume_order_id)
        else:
            self._load_plans()

    # ------------------------------------------------------------------ api

    def selected_plan(self) -> Optional[Plan]:
        item = self.plans_list.currentItem()
        if item is None:
            return None
        plan_id = item.data(Qt.UserRole)
        return next((p for p in self._plans if p.id == plan_id), None)

    # ------------------------------------------------------------------ plans

    def _load_plans(self) -> None:
        task = _BgTask(lambda: billing.fetch_plans(), self)
        task.ok.connect(self._plans_loaded)
        task.err.connect(self._plans_failed)
        task.start()

    def _plans_loaded(self, plans: list[Plan]) -> None:
        self._plans = plans
        self.plans_list.clear()
        for plan in plans:
            price = f"{plan.price_usdt:g} USD"
            if plan.price_toman:
                price += f" ({plan.price_toman:,} {self.tr_('buy_toman')})"
            item = QListWidgetItem(f"{plan.title(self.lang)}  ·  {plan.subtitle(self.lang)}  ·  {price}")
            item.setData(Qt.UserRole, plan.id)
            self.plans_list.addItem(item)
        if self.plans_list.count():
            self.plans_list.setCurrentRow(0)
            self.buy_button.setEnabled(True)
            self.status_label.setText(self.tr_("buy_ready"))
            self.status_label.setStyleSheet("color: #9A9AD0; font-size: 12px;")
        else:
            self.buy_button.setEnabled(False)
            self._show_error(self.tr_("buy_load_fail"))

    def _plans_failed(self, exc: Exception) -> None:
        self._show_error(f"{self.tr_('buy_load_fail')} ({exc})")

    def _resume(self, order_id: str) -> None:
        self.status_label.setText(self.tr_("buy_resuming"))
        self.status_label.setStyleSheet("color: #9A9AD0; font-size: 12px;")
        self.buy_button.setEnabled(False)
        # Always expose the web checkout fallback in case polling stalls or fails.
        self.web_fallback.setVisible(True)
        self._poll(order_id, resume=True)

    # ------------------------------------------------------------------ checkout

    def _start_checkout(self) -> None:
        plan = self.selected_plan()
        email = self.email_edit.text().strip()
        if plan is None:
            return
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            self.status_label.setText(self.tr_("buy_bad_email"))
            return
        self.buy_button.setEnabled(False)
        self.status_label.setText(self.tr_("buy_creating"))
        task = _BgTask(lambda: billing.create_order(email, plan.id), self)
        task.ok.connect(lambda result: self._checkout_done(result, plan))
        task.err.connect(self._checkout_failed)
        task.start()

    def _checkout_done(self, result: CheckoutResult, plan: Plan) -> None:
        self._order = result
        self.pending_order_id = result.order_id
        self.result_plan_title = plan.title(self.lang)
        self.pay_url_label.setText(result.pay_url)
        self.pay_panel.setVisible(True)
        self.status_label.setText(self.tr_("buy_wait"))
        timer = QTimer(self)
        timer.setInterval(4000)
        timer.timeout.connect(lambda: self._poll(result.order_id))
        timer.start()
        self._timers.append(timer)

    def _checkout_failed(self, exc: Exception) -> None:
        self.buy_button.setEnabled(True)
        self._show_error(f"{self.tr_('buy_fail')}: {exc}")

    def _poll(self, order_id: str, resume: bool = False) -> None:
        if not resume and self._poll_task is not None:
            return
        task = _BgTask(lambda: billing.check_order(order_id), self)
        task.ok.connect(lambda status: self._poll_done(status, resume=resume))
        task.err.connect(self._poll_failed)
        task.start()
        self._poll_task = task

    def _poll_done(self, status: OrderStatus, resume: bool = False) -> None:
        self._poll_task = None
        if status.status == "paid" and status.sub_link:
            self._stop_timers()
            self.result_sub_link = status.sub_link
            self.result_username = status.username
            self.sub_link_label.setText(status.sub_link)
            self.success_panel.setVisible(True)
            self.pay_panel.setVisible(False)
            self.status_label.setText("")
            return
        if status.status == "failed":
            self._stop_timers()
            self.buy_button.setEnabled(True)
            self._show_error(f"{self.tr_('buy_fail')}: {status.error or ''}".rstrip(": "))
            return
        if not resume:
            self.status_label.setText(self.tr_("buy_wait"))
            self.status_label.setStyleSheet("color: #9A9AD0; font-size: 12px;")

    def _poll_failed(self, exc: Exception) -> None:
        self._poll_task = None
        # Only surface the error on resume or after repeated failures.
        # Transient network hiccups are ignored so polling can retry.
        if not self.web_fallback.isVisible():
            self._show_error(f"{self.tr_('buy_wait')} ({exc})")

    def _stop_timers(self) -> None:
        for timer in self._timers:
            timer.stop()
        self._timers.clear()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._stop_timers()

    # ------------------------------------------------------------------ helpers

    def _show_error(self, msg: str) -> None:
        self.status_label.setText(f"⚠️ {msg}")
        self.status_label.setStyleSheet("color: #FBBF24; font-size: 12px;")
        self.buy_button.setEnabled(False)
        self.web_fallback.setVisible(True)

    def _open_pay_url(self) -> None:
        text = self.pay_url_label.text()
        if text:
            QDesktopServices.openUrl(QUrl(text))

    def _copy_pay_url(self) -> None:
        QApplication.clipboard().setText(self.pay_url_label.text())

    def _copy_sub_link(self) -> None:
        QApplication.clipboard().setText(self.sub_link_label.text())

    def _open_web_checkout(self) -> None:
        QDesktopServices.openUrl(QUrl("https://a-z-exe.github.io/SchnellVPN/checkout.html"))
