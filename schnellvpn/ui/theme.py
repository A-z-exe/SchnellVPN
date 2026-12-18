"""Qt stylesheets, palette and painter-drawn icons (Happ-style indigo UI)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

# Happ-inspired indigo/violet accent. Success/Warn/Danger keep the exact
# latency thresholds the rest of the UI and tests rely on.
ACCENT = "#6C6BF5"
ACCENT_DARK = "#4F4FD8"
ACCENT_SOFT = "#8F8DFF"
SUCCESS = "#34D399"
WARN = "#FBBF24"
DANGER = "#F87171"


def download_icon(size: int = 18, color: QColor | None = None) -> QPixmap:
    """Arrow-into-tray glyph, drawn instead of a font so stylesheets cannot
    override the typeface (Qt style sheets ignore widget setFont)."""
    tint = color or QColor("#E6EDF3")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(tint)
    pen.setWidthF(max(1.6, size * 0.11))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)

    cx = size / 2
    top = size * 0.10
    tip = size * 0.60
    wing = size * 0.22
    painter.drawLine(QPointF(cx, top), QPointF(cx, tip))
    painter.drawLine(QPointF(cx - wing, tip - wing), QPointF(cx, tip))
    painter.drawLine(QPointF(cx + wing, tip - wing), QPointF(cx, tip))

    tray_y = size * 0.80
    half = size * 0.28
    tick = size * 0.14
    painter.drawLine(QPointF(cx - half, tray_y), QPointF(cx + half, tray_y))
    painter.drawLine(QPointF(cx - half, tray_y), QPointF(cx - half, tray_y - tick))
    painter.drawLine(QPointF(cx + half, tray_y), QPointF(cx + half, tray_y - tick))
    painter.end()
    return pm


def gear_icon(size: int = 18, color: QColor | None = None) -> QPixmap:
    """Cogwheel glyph drawn with a painter; no icon font required."""
    tint = color or QColor("#E6EDF3")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(tint)
    center = size / 2
    tooth_w = size * 0.20
    tooth_top = -size * 0.47
    tooth_h = size * 0.20
    radius = size * 0.045
    for index in range(8):
        painter.save()
        painter.translate(center, center)
        painter.rotate(index * 45)
        painter.drawRoundedRect(
            QRectF(-tooth_w / 2, tooth_top, tooth_w, tooth_h), radius, radius
        )
        painter.restore()
    ring = QPainterPath()
    ring.setFillRule(Qt.OddEvenFill)
    ring.addEllipse(QPointF(center, center), size * 0.33, size * 0.33)
    ring.addEllipse(QPointF(center, center), size * 0.135, size * 0.135)
    painter.drawPath(ring)
    painter.end()
    return pm


def plus_icon(size: int = 22, color: QColor | None = None) -> QPixmap:
    """Clean plus sign for the Happ-style header."""
    tint = color or QColor("#EDEDFF")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(tint)
    pen.setWidthF(max(1.8, size * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    c = size / 2
    arm = size * 0.32
    painter.drawLine(QPointF(c, c - arm), QPointF(c, c + arm))
    painter.drawLine(QPointF(c - arm, c), QPointF(c + arm, c))
    painter.end()
    return pm


def refresh_icon(size: int = 20, color: QColor | None = None) -> QPixmap:
    """Two-arrow refresh glyph."""
    tint = color or QColor("#C9C9F0")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(tint)
    pen.setWidthF(max(1.6, size * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    margin = size * 0.17
    box = QRectF(margin, margin, size - 2 * margin, size - 2 * margin)
    radius = box.width() / 2
    # Top arc (from right side over the top to the left) and bottom arc.
    painter.drawArc(box, 35 * 16, 140 * 16)
    painter.drawArc(box, 215 * 16, 140 * 16)
    # Arrow heads at the ends of the arcs.
    cx, cy = box.center().x(), box.center().y()
    right_x = cx + radius * 0.82
    top_y = cy - radius * 0.56
    wing = size * 0.14
    painter.drawLine(QPointF(right_x, top_y), QPointF(right_x - wing, top_y))
    painter.drawLine(QPointF(right_x, top_y), QPointF(right_x, top_y - wing))
    left_x = cx - radius * 0.82
    bottom_y = cy + radius * 0.56
    painter.drawLine(QPointF(left_x, bottom_y), QPointF(left_x + wing, bottom_y))
    painter.drawLine(QPointF(left_x, bottom_y), QPointF(left_x, bottom_y + wing))
    painter.end()
    return pm


def gauge_icon(size: int = 20, color: QColor | None = None) -> QPixmap:
    """Speedometer/ping glyph: open dial with a needle."""
    tint = color or QColor("#C9C9F0")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(tint)
    pen.setWidthF(max(1.6, size * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    margin = size * 0.16
    box = QRectF(margin, margin + size * 0.05, size - 2 * margin, size - 2 * margin)
    painter.drawArc(box, 200 * 16, -220 * 16)
    cx, cy = box.center().x(), box.center().y() + size * 0.04
    painter.drawLine(QPointF(cx, cy), QPointF(cx + size * 0.18, cy - size * 0.20))
    painter.setBrush(tint)
    painter.drawEllipse(QPointF(cx, cy), size * 0.055, size * 0.055)
    painter.end()
    return pm


def more_icon(size: int = 20, color: QColor | None = None) -> QPixmap:
    """Horizontal three-dot menu glyph."""
    tint = color or QColor("#C9C9F0")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(tint)
    cy = size / 2
    r = size * 0.085
    for fx in (0.22, 0.50, 0.78):
        painter.drawEllipse(QPointF(size * fx, cy), r, r)
    painter.end()
    return pm


def sun_icon(size: int = 22, color: QColor | None = None) -> QPixmap:
    """Sun glyph for the light/dark toggle."""
    tint = color or QColor("#EDEDFF")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    c = size / 2
    pen = QPen(tint)
    pen.setWidthF(max(1.6, size * 0.085))
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawEllipse(QPointF(c, c), size * 0.20, size * 0.20)
    for index in range(8):
        painter.save()
        painter.translate(c, c)
        painter.rotate(index * 45)
        painter.drawLine(QPointF(0, -size * 0.31), QPointF(0, -size * 0.41))
        painter.restore()
    painter.end()
    return pm


def moon_icon(size: int = 22, color: QColor | None = None) -> QPixmap:
    """Crescent moon glyph for the light/dark toggle."""
    tint = color or QColor("#EDEDFF")
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addEllipse(QPointF(size * 0.52, size * 0.50), size * 0.33, size * 0.33)
    cut = QPainterPath()
    cut.addEllipse(QPointF(size * 0.68, size * 0.38), size * 0.30, size * 0.30)
    painter.setPen(Qt.NoPen)
    painter.setBrush(tint)
    painter.drawPath(path.subtracted(cut))
    painter.end()
    return pm


DARK_QSS = """
QWidget#root { background: transparent; }
QWidget { color: #F2F2FF; font-size: 13px; }
QLabel { background: transparent; }
QLabel#title { font-size: 17px; font-weight: 700; letter-spacing: 0.3px; color: #FFFFFF; }
QLabel#version { color: #9A9AD0; font-size: 10px; font-weight: 600;
                 border: 1px solid rgba(255, 255, 255, 0.14); border-radius: 8px; padding: 1px 7px; }
QLabel#subtitle { color: #A9A9D6; font-size: 11px; }
QLabel#section { color: #A9A9D6; font-size: 11px; font-weight: 600;
                 letter-spacing: 1.2px; text-transform: uppercase; }
QLabel#hint { color: #B4B4DE; font-size: 11px; }
QLabel#status { font-size: 13px; font-weight: 600; color: #D9D9FF; }
QLabel#meta { color: #B9B9E0; font-size: 11px; }
QLabel#chip { background: rgba(255, 255, 255, 0.04); border: 1px solid rgba(255, 255, 255, 0.20);
              border-radius: 9px; padding: 3px 9px; color: #CFCFF2; font-size: 11px; }
QLabel#chipOk { background: rgba(52, 211, 153, 0.12); border: 1px solid rgba(52, 211, 153, 0.38);
                border-radius: 9px; padding: 3px 9px; color: #6EE7B7; font-size: 11px; }
QLabel#chipBad { background: rgba(248, 113, 113, 0.12); border: 1px solid rgba(248, 113, 113, 0.38);
                 border-radius: 9px; padding: 3px 9px; color: #FCA5A5; font-size: 11px; }
QFrame#sheet, QFrame#card { background: #26265E; border: 1px solid #37377C; border-radius: 24px; }
QFrame#divider { background: rgba(255, 255, 255, 0.08); max-height: 1px; border: none; }
QPushButton { background: rgba(255, 255, 255, 0.06); border: 1px solid rgba(255, 255, 255, 0.14);
              border-radius: 12px; padding: 8px 14px; color: #E8E8FF; }
QPushButton:hover { background: rgba(255, 255, 255, 0.11); border-color: rgba(255, 255, 255, 0.24); }
QPushButton:pressed { background: rgba(255, 255, 255, 0.04); }
QPushButton:disabled { color: #7676A8; border-color: rgba(255, 255, 255, 0.06); background: rgba(255, 255, 255, 0.02); }
QPushButton#primary { background: #6C6BF5; color: #FFFFFF;
                      border: none; border-radius: 14px; font-size: 15px; font-weight: 700;
                      padding: 14px 22px; }
QPushButton#primary:hover { background: #7D7CFF; }
QPushButton#primary:pressed { background: #5A59E0; }
QPushButton#primary[state="on"] { background: #EF4444; color: #FFFFFF; }
QPushButton#primary[state="on"]:hover { background: #F87171; }
QPushButton#primary[state="on"]:pressed { background: #DC2626; }
QPushButton#buy { background: rgba(108, 107, 245, 0.20); border: 1px solid rgba(143, 141, 255, 0.55);
                  border-radius: 10px; padding: 6px 14px; color: #DCDCFF; font-weight: 600; }
QPushButton#buy:hover { background: rgba(108, 107, 245, 0.34); }
QToolButton { background: transparent; border: none; border-radius: 17px;
              padding: 7px; color: #E8E8FF; }
QToolButton:hover { background: rgba(255, 255, 255, 0.09); }
QToolButton:pressed { background: rgba(255, 255, 255, 0.04); }
QToolButton:disabled { color: #66669A; }
QToolButton::menu-indicator { image: none; }
QToolButton#ghost { font-size: 17px; }
QToolButton#sheetAction { padding: 6px; }
QToolButton#menuItem { background: transparent; border: none; padding: 7px 10px; }
QToolButton#menuItem:hover { background: rgba(255, 255, 255, 0.08); }
QComboBox { background: rgba(255, 255, 255, 0.05); border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 12px; padding: 6px 10px; color: #F2F2FF; min-height: 20px; }
QComboBox:hover { border-color: rgba(255, 255, 255, 0.26); }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("__ARROW__"); width: 10px; height: 6px; }
QComboBox QAbstractItemView { background: #26265E; border: 1px solid #37377C;
            selection-background-color: #3C3C8E; color: #F2F2FF; padding: 4px; outline: none; }
QComboBox#profileCombo { background: transparent; border: none; padding: 2px 4px;
            font-size: 17px; font-weight: 700; color: #FFFFFF; min-height: 26px; }
QComboBox#profileCombo:hover { background: rgba(255, 255, 255, 0.05); border-radius: 10px; }
QTableWidget { background: transparent; border: none; outline: none;
               gridline-color: transparent; selection-background-color: transparent; }
QTableWidget::item { border-bottom: 1px solid rgba(255, 255, 255, 0.06); padding: 6px 4px; }
QTableWidget::item:selected { background: rgba(255, 255, 255, 0.08); color: #FFFFFF; }
QTreeWidget { background: transparent; border: none; outline: none;
              selection-background-color: transparent; color: #F2F2FF; }
QTreeWidget::item { background: transparent; border: none; padding: 0; }
QTreeWidget::item:hover { background: transparent; }
QTreeWidget::item:selected { background: transparent; color: #FFFFFF; }
QTreeWidget::branch { background: transparent; }
QTreeWidget::branch:has-children:!has-siblings:closed,
QTreeWidget::branch:closed:has-children:has-siblings { border-image: none; image: url("__ARROW_RIGHT__"); }
QTreeWidget::branch:open:has-children:!has-siblings,
QTreeWidget::branch:open:has-children:has-siblings { border-image: none; image: url("__ARROW__"); }
QHeaderView { background: transparent; border: none; }
QHeaderView::section { background: transparent; color: #9A9AD0; border: none;
                       padding: 6px 8px; font-size: 11px; font-weight: 600; }
QTableCornerButton::section { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 0.18); border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 0.30); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QPlainTextEdit, QLineEdit, QSpinBox { background: rgba(0, 0, 0, 0.20); border: 1px solid rgba(255, 255, 255, 0.14);
            border-radius: 10px; padding: 7px 9px; color: #F2F2FF;
            selection-background-color: #6C6BF5; }
QPlainTextEdit:focus, QLineEdit:focus, QSpinBox:focus { border-color: #8F8DFF; }
QCheckBox { spacing: 8px; color: #DCDCFF; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 6px;
            border: 1px solid rgba(255, 255, 255, 0.26); background: rgba(0, 0, 0, 0.20); }
QCheckBox::indicator:checked { background: #6C6BF5; border-color: #6C6BF5; }
QDialog { background: #191936; }
QMenu { background: #26265E; border: 1px solid #37377C; border-radius: 12px; padding: 6px; }
QMenu::item { padding: 8px 16px; border-radius: 8px; color: #F2F2FF; }
QMenu::item:selected { background: #3C3C8E; }
QMenu::separator { height: 1px; background: rgba(255, 255, 255, 0.10); margin: 5px 8px; }
QTabWidget::pane { background: #232355; border: 1px solid #37377C; border-radius: 16px; margin-top: 6px; }
QTabBar::tab { background: transparent; color: #9A9AB5; padding: 8px 16px;
               border: none; font-size: 12px; }
QTabBar::tab:hover { color: #DCDCFF; }
QTabBar::tab:selected { color: #FFFFFF; border-bottom: 2px solid #6C6BF5; }
QToolTip { background: #26265E; color: #F2F2FF; border: 1px solid #37377C; padding: 5px; }
QMessageBox { background: #191936; }
QStatusBar { background: transparent; color: #9A9AD0; }
"""

LIGHT_QSS = """
QWidget#root { background: transparent; }
QWidget { color: #191940; font-size: 13px; }
QLabel { background: transparent; }
QLabel#title { font-size: 17px; font-weight: 700; letter-spacing: 0.3px; color: #191940; }
QLabel#version { color: #6B6D96; font-size: 10px; font-weight: 600;
                 border: 1px solid #D5D7F5; border-radius: 8px; padding: 1px 7px; }
QLabel#subtitle, QLabel#section { color: #6B6D96; font-size: 11px; }
QLabel#hint { color: #6B6D96; font-size: 11px; }
QLabel#status { font-size: 13px; font-weight: 600; color: #2E2E6A; }
QLabel#meta { color: #5E6090; font-size: 11px; }
QLabel#chip { background: rgba(91, 91, 214, 0.05); border: 1px solid #D5D7F5; border-radius: 9px;
              padding: 3px 9px; color: #44467A; font-size: 11px; }
QLabel#chipOk { background: #DCFCE7; border: 1px solid #86EFAC; border-radius: 9px;
                padding: 3px 9px; color: #166534; font-size: 11px; }
QLabel#chipBad { background: #FEE2E2; border: 1px solid #FCA5A5; border-radius: 9px;
                 padding: 3px 9px; color: #991B1B; font-size: 11px; }
QFrame#sheet, QFrame#card { background: #FFFFFF; border: 1px solid #DADCF5; border-radius: 24px; }
QFrame#divider { background: #E7E8F8; max-height: 1px; border: none; }
QPushButton { background: #FFFFFF; border: 1px solid #D5D7F5; border-radius: 12px;
              padding: 8px 14px; color: #26265E; }
QPushButton:hover { background: #F4F4FF; border-color: #B9BCEB; }
QPushButton:disabled { color: #A2A4C4; border-color: #E7E8F8; background: #FAFAFF; }
QPushButton#primary { background: #5B5BD6; color: #FFFFFF; border: none;
                      border-radius: 14px; font-size: 15px; font-weight: 700; padding: 14px 22px; }
QPushButton#primary:hover { background: #6C6BF5; }
QPushButton#primary:pressed { background: #4F4FD8; }
QPushButton#primary[state="on"] { background: #EF4444; color: #FFFFFF; }
QPushButton#primary[state="on"]:hover { background: #F87171; }
QPushButton#buy { background: #ECECFF; border: 1px solid #C9C9F5; border-radius: 10px;
                  padding: 6px 14px; color: #4F4FD8; font-weight: 600; }
QPushButton#buy:hover { background: #E0E0FF; }
QToolButton { background: transparent; border: none; border-radius: 17px;
              padding: 7px; color: #2E2E6A; }
QToolButton:hover { background: rgba(91, 91, 214, 0.09); }
QToolButton:disabled { color: #A2A4C4; }
QToolButton::menu-indicator { image: none; }
QToolButton#ghost { font-size: 17px; }
QToolButton#sheetAction { padding: 6px; }
QToolButton#menuItem { background: transparent; border: none; padding: 7px 10px; color: #2E2E6A; }
QToolButton#menuItem:hover { background: #ECECFF; }
QComboBox, QLineEdit, QSpinBox, QPlainTextEdit { background: #FFFFFF; border: 1px solid #D5D7F5;
              border-radius: 10px; padding: 6px 10px; color: #191940; }
QComboBox::drop-down { border: none; width: 22px; }
QComboBox::down-arrow { image: url("__ARROW__"); width: 10px; height: 6px; }
QComboBox QAbstractItemView { background: #FFFFFF; border: 1px solid #D5D7F5;
            selection-background-color: #ECECFF; color: #191940; outline: none; }
QComboBox#profileCombo { background: transparent; border: none; padding: 2px 4px;
            font-size: 17px; font-weight: 700; color: #191940; min-height: 26px; }
QComboBox#profileCombo:hover { background: rgba(91, 91, 214, 0.06); border-radius: 10px; }
QTableWidget { background: transparent; border: none; gridline-color: transparent; }
QTableWidget::item { border-bottom: 1px solid #E7E8F8; padding: 6px 4px; }
QTableWidget::item:selected { background: #ECECFF; color: #191940; }
QTreeWidget { background: transparent; border: none; outline: none;
              selection-background-color: transparent; color: #191940; }
QTreeWidget::item { background: transparent; border: none; padding: 0; }
QTreeWidget::item:hover { background: transparent; }
QTreeWidget::item:selected { background: transparent; color: #191940; }
QTreeWidget::branch { background: transparent; }
QTreeWidget::branch:has-children:!has-siblings:closed,
QTreeWidget::branch:closed:has-children:has-siblings { border-image: none; image: url("__ARROW_RIGHT__"); }
QTreeWidget::branch:open:has-children:!has-siblings,
QTreeWidget::branch:open:has-children:has-siblings { border-image: none; image: url("__ARROW__"); }
QHeaderView { background: transparent; border: none; }
QHeaderView::section { background: transparent; color: #6B6D96; border: none;
                       padding: 6px 8px; font-size: 11px; font-weight: 600; }
QTableCornerButton::section { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 6px; margin: 2px; }
QScrollBar::handle:vertical { background: #C9CCEB; border-radius: 3px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QDialog { background: #F4F4FA; }
QMenu { background: #FFFFFF; border: 1px solid #D5D7F5; border-radius: 12px; padding: 6px; }
QMenu::item { padding: 8px 16px; border-radius: 8px; }
QMenu::item:selected { background: #ECECFF; }
QMenu::separator { height: 1px; background: #E7E8F8; margin: 5px 8px; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #DADCF5; border-radius: 16px; margin-top: 6px; }
QTabBar::tab { background: transparent; color: #6B6D96; padding: 8px 16px;
               border: none; font-size: 12px; }
QTabBar::tab:hover { color: #2E2E6A; }
QTabBar::tab:selected { color: #191940; border-bottom: 2px solid #5B5BD6; }
QToolTip { background: #FFFFFF; color: #191940; border: 1px solid #D5D7F5; padding: 5px; }
QMessageBox { background: #F4F4FA; }
QStatusBar { background: transparent; color: #6B6D96; }
"""


def _arrow_png(color: str, direction: str = "down") -> str:
    """QSS can only reference images by path, so draw the arrow once."""
    target = Path(tempfile.gettempdir()) / (
        f"schnellvpn-arrow-v3-{direction}-{color.lstrip('#')}.png"
    )
    if not target.is_file():
        pixmap = QPixmap(20, 12)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        head = QPainterPath()
        if direction == "right":
            head.moveTo(QPointF(5, 2))
            head.lineTo(QPointF(5, 10))
            head.lineTo(QPointF(12, 6))
        else:
            head.moveTo(QPointF(5, 3))
            head.lineTo(QPointF(15, 3))
            head.lineTo(QPointF(10, 9))
        head.closeSubpath()
        painter.drawPath(head)
        painter.end()
        pixmap.save(str(target))
    return target.as_posix()


def stylesheet(theme: str) -> str:
    qss = LIGHT_QSS if theme == "light" else DARK_QSS
    arrow_color = "#6B6D96" if theme == "light" else "#C9C9F0"
    return qss.replace("__ARROW__", _arrow_png(arrow_color)).replace(
        "__ARROW_RIGHT__", _arrow_png(arrow_color, "right")
    )


def make_logo(size: int = 128, green: bool = False) -> QPixmap:
    """The launcher/app icon: white shield, orange bolt, cyan ring.

    Uses the real PNG when it is committed in the repo (so CI builds get the
    same icon); falls back to the vector-drawn version for bare source trees.
    `green=True` draws the connected-state shield in green.
    """
    import sys

    if green:
        name = "schnellvpn_connected.png"
        roots = [Path(__file__).resolve().parents[2]]
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            roots.insert(0, Path(bundle))
        for root in roots:
            for candidate in (
                root / "resources" / name,
                root / "windows" / "resources" / name,
            ):
                if candidate.is_file():
                    loaded = QPixmap(str(candidate))
                    if not loaded.isNull():
                        return loaded.scaled(
                            size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                        )
        # Fall through to the vector drawing with a green tint.

    roots = [Path(__file__).resolve().parents[2]]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        roots.insert(0, Path(bundle))
    candidates = [root / "docs" / "icon.png" for root in roots]
    candidates += [root / "resources" / "schnellvpn.png" for root in roots]
    for path in candidates:
        if path.is_file():
            loaded = QPixmap(str(path))
            if not loaded.isNull():
                return loaded.scaled(
                    size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    unit = size / 100.0

    def point(x: float, y: float) -> QPointF:
        return QPointF(x * unit, y * unit)

    tile = QPainterPath()
    tile.addRoundedRect(
        QRectF(0, 0, size, size), 22 * unit, 22 * unit
    )
    gradient = QLinearGradient(0, 0, 0, size)
    if green:
        gradient.setColorAt(0.0, QColor("#0E5A2A"))
        gradient.setColorAt(1.0, QColor("#0A3D1E"))
    else:
        gradient.setColorAt(0.0, QColor("#0B192E"))
        gradient.setColorAt(1.0, QColor("#0F263E"))
    painter.setPen(Qt.NoPen)
    painter.setBrush(gradient)
    painter.drawPath(tile)

    glow = QRadialGradient(
        QPointF(74 * unit, 36 * unit), 58 * unit
    )
    glow.setColorAt(0.0, QColor(28, 71, 99, 110))
    glow.setColorAt(1.0, QColor(28, 71, 99, 0))
    painter.setBrush(glow)
    painter.drawPath(tile)

    shield = QPainterPath()
    shield.moveTo(point(50, 18.8))
    shield.lineTo(point(72.5, 30.8))
    shield.lineTo(point(72.5, 57.0))
    shield.lineTo(point(50, 82.0))
    shield.lineTo(point(27.5, 57.0))
    shield.lineTo(point(27.5, 30.8))
    shield.closeSubpath()
    painter.setBrush(QColor("#E8F9EE" if green else "#FFFFFF"))
    painter.drawPath(shield)

    bolt = QPainterPath()
    bolt.moveTo(point(55.7, 31.2))
    bolt.lineTo(point(40.6, 55.0))
    bolt.lineTo(point(49.5, 55.0))
    bolt.lineTo(point(44.3, 70.6))
    bolt.lineTo(point(60.4, 46.4))
    bolt.lineTo(point(50.4, 46.4))
    bolt.closeSubpath()
    painter.setBrush(QColor("#F5A623"))
    painter.drawPath(bolt)
    painter.end()
    return pixmap


def _icon_from(name: str) -> Optional[QIcon]:
    import sys

    roots = [Path(__file__).resolve().parents[2]]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        roots.insert(0, Path(bundle))
    candidates = [root / "resources" / name for root in roots]
    candidates += [root / "windows" / "resources" / name for root in roots]
    if name == "schnellvpn.png":
        candidates += [root / "docs" / "icon.png" for root in roots]
    for path in candidates:
        if path.is_file():
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                icon = QIcon()
                for size in (16, 24, 32, 48, 64, 128, 256):
                    icon.addPixmap(
                        pixmap.scaled(
                            size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                        )
                    )
                return icon
    return None


def app_icon() -> QIcon:
    """Default (disconnected) icon: blue shield."""
    return _icon_from("schnellvpn.png") or _drawn_icon()


def connected_icon() -> QIcon:
    """Connected-state icon: green shield (tray + header + notifications).

    Always returns a *green* icon, even in an older bundle that does not ship
    the green PNG: the fallback recolours the drawn shield at runtime so the
    tray never stays blue while connected.
    """
    return _icon_from("schnellvpn_connected.png") or _drawn_icon(green=True)


def _drawn_icon(green: bool = False) -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pixmap = make_logo(size, green=green)
        icon.addPixmap(pixmap)
    return icon
