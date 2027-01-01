"""Happ-style custom painted widgets for the desktop window.

The design language follows the Happ proxy utility: an indigo gradient
backdrop with soft wave lines, a large circular power hero, and a rounded
bottom sheet whose server rows show an icon tile, name, protocol and latency.
"""

from __future__ import annotations

import math
import random
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QPushButton, QStyle, QStyledItemDelegate, QWidget

from .theme import ACCENT, DANGER, SUCCESS, WARN


class Backdrop(QWidget):
    """Full-window indigo gradient with soft glow and subtle wave lines."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("root")
        self._theme = "dark"
        self._new_year = False
        self._snow_phase = 0.0
        self._flakes: list[tuple[float, float, int, float, float, float, float]] = []
        self._snow_timer = QTimer(self)
        self._snow_timer.setInterval(50)
        self._snow_timer.timeout.connect(self._tick_snow)

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.update()

    # ------------------------------------------------------------------ snow
    def set_new_year(self, enabled: bool) -> None:
        """Enable/disable the festive snowfall overlay (Dec 25 – Jan 7)."""
        self._new_year = bool(enabled)
        if self._new_year and not self._flakes:
            rnd = random.Random(2027)
            self._flakes = [
                (
                    rnd.random(),
                    rnd.random(),
                    rnd.choice((1, 2)),
                    0.012 + rnd.random() * 0.032,
                    rnd.random() * 2.0 * math.pi,
                    1.3 + rnd.random() * 2.4,
                    0.30 + rnd.random() * 0.50,
                )
                for _ in range(40)
            ]
        self.sync_snow()
        self.update()

    def sync_snow(self) -> None:
        """Run the snow timer only while the window is visible and not minimized."""
        if not self._new_year:
            self._snow_timer.stop()
            return
        win = self.window()
        active = self.isVisible() and (
            win is None or (win.isVisible() and not win.isMinimized())
        )
        if active:
            if not self._snow_timer.isActive():
                self._snow_timer.start()
        else:
            self._snow_timer.stop()

    def _tick_snow(self) -> None:
        self._snow_phase = (self._snow_phase + 0.011) % 1.0
        self.update()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self.sync_snow()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._snow_timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        w, h = rect.width(), rect.height()
        if w <= 0 or h <= 0:
            painter.end()
            return

        gradient = QLinearGradient(0, 0, w, h)
        if self._theme == "light":
            gradient.setColorAt(0.0, QColor("#F6F6FF"))
            gradient.setColorAt(0.5, QColor("#EEF0FF"))
            gradient.setColorAt(1.0, QColor("#E4E7FB"))
        else:
            gradient.setColorAt(0.0, QColor("#212164"))
            gradient.setColorAt(0.45, QColor("#191950"))
            gradient.setColorAt(1.0, QColor("#101036"))
        painter.fillRect(rect, gradient)

        # Soft violet glow behind the power hero.
        glow = QRadialGradient(QPointF(w * 0.5, h * 0.30), max(w, h) * 0.62)
        if self._theme == "light":
            glow.setColorAt(0.0, QColor(108, 107, 245, 42))
            glow.setColorAt(1.0, QColor(108, 107, 245, 0))
        else:
            glow.setColorAt(0.0, QColor(108, 107, 245, 82))
            glow.setColorAt(0.55, QColor(80, 80, 210, 26))
            glow.setColorAt(1.0, QColor(80, 80, 210, 0))
        painter.fillRect(rect, glow)

        # Subtle wave curves, like the Happ main screen background.
        if self._theme == "light":
            wave_colors = [
                QColor(91, 91, 214, 22),
                QColor(91, 91, 214, 16),
                QColor(91, 91, 214, 12),
            ]
        else:
            wave_colors = [
                QColor(255, 255, 255, 16),
                QColor(255, 255, 255, 12),
                QColor(255, 255, 255, 9),
            ]
        paths = [
            (0.76, 0.55, 0.92, 0.70, 1.04, 0.52),
            (0.86, 0.62, 0.96, 0.80, 1.06, 0.74),
            (0.66, 0.90, 0.90, 0.84, 1.06, 0.92),
        ]
        for index, (c1y, c2y, c3y, c4y, c5y, c6y) in enumerate(paths):
            path = QPainterPath()
            path.moveTo(-w * 0.08, h * (0.55 + index * 0.12))
            path.cubicTo(
                QPointF(w * 0.28, h * c1y),
                QPointF(w * 0.62, h * c2y),
                QPointF(w * 1.08, h * c3y),
            )
            path.cubicTo(
                QPointF(w * c4y, h * (c5y + 0.12)),
                QPointF(w * 0.75, h * c6y),
                QPointF(-w * 0.08, h * (0.55 + index * 0.12)),
            )
            pen = QPen(wave_colors[index % len(wave_colors)])
            pen.setWidthF(1.4)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)

        if self._new_year and self._flakes:
            painter.setPen(Qt.NoPen)
            two_pi = 2.0 * math.pi
            for x0, y0, speed, sway, phase, radius, alpha in self._flakes:
                y = ((y0 + self._snow_phase * speed) % 1.0) * h
                sx = x0 + math.sin(self._snow_phase * two_pi + phase) * sway
                x = ((sx % 1.0) + 1.0) % 1.0 * w
                if self._theme == "light":
                    color = QColor(91, 91, 214, int(alpha * 150))
                else:
                    color = QColor(255, 255, 255, int(alpha * 215))
                painter.setBrush(color)
                painter.drawEllipse(QPointF(x, y), radius, radius)
        painter.end()


class PowerButton(QPushButton):
    """Large circular connect/disconnect button with concentric gradient rings."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setObjectName("powerButton")
        self.setFixedSize(176, 176)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFlat(True)
        self._visual_state = "idle"
        self._phase = 0
        self._spin = QTimer(self)
        self._spin.setInterval(50)
        self._spin.timeout.connect(self._advance)

    def set_visual_state(self, state: str) -> None:
        self._visual_state = state
        if state in ("connecting", "reconnecting"):
            if not self._spin.isActive():
                self._spin.start()
        else:
            self._spin.stop()
            self._phase = 0
        self.update()

    def _advance(self) -> None:
        self._phase = (self._phase + 6) % 360
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(176, 176)

    def _palette(self):
        state = self._visual_state
        if state == "connected":
            ring = (QColor("#4ADE9F"), QColor("#22B8A6"))
            disc = (QColor("#1D4A46"), QColor("#182C52"))
            glyph = QColor("#EAFFF7")
            accent = QColor(SUCCESS)
        elif state in ("connecting", "reconnecting"):
            ring = (QColor("#FCD34D"), QColor("#D98A0B"))
            disc = (QColor("#473617"), QColor("#2A2350"))
            glyph = QColor("#FFF4D6")
            accent = QColor(WARN)
        elif state == "disconnecting":
            ring = (QColor("#B8B8D8"), QColor("#74749E"))
            disc = (QColor("#30305F"), QColor("#22224A"))
            glyph = QColor("#E4E4F6")
            accent = QColor("#A5A5C8")
        else:
            ring = (QColor("#807EFF"), QColor("#4F4FD8"))
            disc = (QColor("#34347E"), QColor("#22225A"))
            glyph = QColor("#EDEDFF")
            accent = QColor(ACCENT)
        if self.underMouse():
            ring = (ring[0].lighter(112), ring[1].lighter(112))
        if self.isDown():
            ring = (ring[0].darker(112), ring[1].darker(112))
        if not self.isEnabled() and state not in ("connecting", "disconnecting"):
            ring = (ring[0].darker(125), ring[1].darker(125))
            glyph = QColor(230, 230, 246, 150)
        return ring, disc, glyph, accent

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        size = float(min(self.width(), self.height()))
        cx, cy = self.width() / 2.0, self.height() / 2.0
        ring_cols, disc_cols, glyph, accent = self._palette()

        # Outer thin decorative ring.
        painter.setPen(QPen(QColor(255, 255, 255, 30), 1.2))
        painter.setBrush(Qt.NoBrush)
        r_outer = size * 0.485
        painter.drawEllipse(QPointF(cx, cy), r_outer, r_outer)

        # Animated arc while connecting/reconnecting.
        if self._visual_state in ("connecting", "reconnecting"):
            arc_pen = QPen(accent, max(2.0, size * 0.018))
            arc_pen.setCapStyle(Qt.RoundCap)
            painter.setPen(arc_pen)
            arc_rect = QRectF(cx - r_outer, cy - r_outer, r_outer * 2, r_outer * 2)
            painter.drawArc(arc_rect, int(self._phase * 16), int(70 * 16))

        # Soft halo around the ring.
        halo = QRadialGradient(QPointF(cx, cy), size * 0.52)
        halo.setColorAt(0.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        halo.setColorAt(0.72, QColor(accent.red(), accent.green(), accent.blue(), 26))
        halo.setColorAt(1.0, QColor(accent.red(), accent.green(), accent.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QPointF(cx, cy), size * 0.52, size * 0.52)

        # Thick gradient ring.
        r_ring = size * 0.405
        ring_grad = QLinearGradient(cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring)
        ring_grad.setColorAt(0.0, ring_cols[0])
        ring_grad.setColorAt(1.0, ring_cols[1])
        painter.setBrush(ring_grad)
        painter.drawEllipse(QPointF(cx, cy), r_ring, r_ring)

        # Inner disc.
        r_disc = size * 0.315
        disc_grad = QLinearGradient(cx, cy - r_disc, cx, cy + r_disc)
        disc_grad.setColorAt(0.0, disc_cols[0])
        disc_grad.setColorAt(1.0, disc_cols[1])
        painter.setBrush(disc_grad)
        painter.drawEllipse(QPointF(cx, cy), r_disc, r_disc)

        # Power glyph: open arc + vertical stroke.
        pen = QPen(glyph)
        pen.setWidthF(max(2.6, size * 0.042))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        r_arc = size * 0.155
        arc_rect = QRectF(cx - r_arc, cy - r_arc + size * 0.015, r_arc * 2, r_arc * 2)
        painter.drawArc(arc_rect, 60 * 16, -300 * 16)
        painter.drawLine(
            QPointF(cx, cy - size * 0.185),
            QPointF(cx, cy - size * 0.015),
        )
        painter.end()


class ServerItemDelegate(QStyledItemDelegate):
    """Paints profile headers and server rows in the Happ list style."""

    PROFILE_HEIGHT = 34
    SERVER_HEIGHT = 64

    def __init__(self, tree, parent: Optional[QWidget] = None):
        super().__init__(parent or tree)
        self.tree = tree
        self._theme = "dark"

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.tree.viewport().update()

    # ---- helpers -----------------------------------------------------
    def _colors(self):
        if self._theme == "light":
            return {
                "text": QColor("#191940"),
                "dim": QColor("#6B6D96"),
                "selected": QColor(91, 91, 214, 24),
                "hover": QColor(91, 91, 214, 12),
                "divider": QColor(25, 25, 64, 16),
                "chevron": QColor(107, 109, 150, 190),
                "tile": QColor(91, 91, 214, 20),
                "bar": QColor(ACCENT),
            }
        return {
            "text": QColor("#FFFFFF"),
            "dim": QColor("#A9A9D6"),
            "selected": QColor(255, 255, 255, 22),
            "hover": QColor(255, 255, 255, 10),
            "divider": QColor(255, 255, 255, 16),
            "chevron": QColor(201, 201, 240, 180),
            "tile": QColor(255, 255, 255, 22),
            "bar": QColor("#A5A4FF"),
        }

    def _protocol_tint(self, label: str) -> QColor:
        low = (label or "").lower()
        if "hysteria" in low:
            return QColor("#FF9F43")
        if "xhttp" in low or "cdn" in low:
            return QColor("#22D3EE")
        if "reality" in low:
            return QColor("#22C55E")
        if low.startswith("trojan"):
            return QColor("#F87171")
        if low.startswith("shadowsocks") or low.startswith("ss"):
            return QColor("#8B7CF6")
        if low.startswith("vmess"):
            return QColor("#4F8EF7")
        if low.startswith("vless"):
            return QColor("#6C6BF5")
        return QColor("#6B6D96")

    def _draw_chevron(self, painter: QPainter, cx: float, cy: float, size: float, color: QColor, direction: str, rtl: bool) -> None:
        pen = QPen(color)
        pen.setWidthF(max(1.5, size * 0.14))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        path = QPainterPath()
        if direction == "down":
            path.moveTo(cx - size / 2, cy - size / 4)
            path.lineTo(cx, cy + size / 4)
            path.lineTo(cx + size / 2, cy - size / 4)
        elif direction == "up":
            path.moveTo(cx - size / 2, cy + size / 4)
            path.lineTo(cx, cy - size / 4)
            path.lineTo(cx + size / 2, cy + size / 4)
        else:
            sign = -1.0 if rtl else 1.0
            path.moveTo(cx - sign * size / 4, cy - size / 2)
            path.lineTo(cx + sign * size / 4, cy)
            path.lineTo(cx - sign * size / 4, cy + size / 2)
        painter.drawPath(path)

    # ---- delegate API ------------------------------------------------
    def sizeHint(self, option, index) -> QSize:  # noqa: N802 - Qt override
        width = option.rect.width() if option.rect.width() > 0 else 320
        kind = index.data(Qt.UserRole + 1)
        height = self.PROFILE_HEIGHT if kind == "profile" else self.SERVER_HEIGHT
        return QSize(width, height)

    def paint(self, painter: QPainter, option, index) -> None:  # noqa: N802
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        colors = self._colors()
        rect = QRectF(option.rect)
        kind = index.data(Qt.UserRole + 1)
        rtl = option.direction == Qt.RightToLeft
        selected = bool(option.state & QStyle.State_Selected)
        hover = bool(option.state & QStyle.State_MouseOver)
        base_font = QFont(option.font)
        if base_font.pointSizeF() <= 0:
            base_font.setPointSizeF(9.5)
        item = self.tree.itemFromIndex(index)

        # Row background (rounded hover/selection highlight).
        if selected or hover:
            painter.setPen(Qt.NoPen)
            painter.setBrush(colors["selected"] if selected else colors["hover"])
            painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 14, 14)

        if kind == "profile":
            self._paint_profile(painter, option, index, item, rect, colors, rtl, base_font)
        else:
            self._paint_server(painter, option, index, item, rect, colors, rtl, base_font, selected)
        painter.restore()

    def _paint_profile(self, painter, option, index, item, rect, colors, rtl, base_font) -> None:
        active = bool(index.data(Qt.UserRole + 2))
        stored_label = index.data(Qt.UserRole + 4)
        if stored_label:
            label = str(stored_label)
        else:
            raw = str(index.data(Qt.DisplayRole) or "")
            name = raw.split("\u2713")[0].strip() or raw
            count = item.childCount() if item is not None else 0
            label = f"{name}  \u00b7  {count}" if count else name
        inner = rect.adjusted(16, 0, -16, 0)
        expanded = item.isExpanded() if item is not None else True
        chev_x = inner.left() + 6 if rtl else inner.right() - 6
        self._draw_chevron(
            painter, chev_x, rect.center().y(), 9,
            colors["text"] if active else colors["chevron"],
            "down" if expanded else "right", rtl,
        )
        font = QFont(base_font)
        font.setPointSizeF(max(7.5, base_font.pointSizeF() - 1.2))
        font.setBold(True)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 0.9)
        painter.setFont(font)
        painter.setPen(colors["text"] if active else colors["dim"])
        text_rect = QRectF(inner)
        if rtl:
            text_rect.setLeft(inner.left() + 20)
            align = Qt.AlignLeft | Qt.AlignVCenter
        else:
            text_rect.setRight(inner.right() - 20)
            align = Qt.AlignRight | Qt.AlignVCenter
        # Align the label with the start edge of the server rows.
        if rtl:
            align = Qt.AlignLeft | Qt.AlignVCenter
            text_rect.setLeft(inner.left() + 22)
        else:
            align = Qt.AlignLeft | Qt.AlignVCenter
            text_rect.setLeft(inner.left() + 2)
        metrics = painter.fontMetrics()
        text = metrics.elidedText(label.upper(), Qt.ElideRight, int(max(10, text_rect.width())))
        painter.drawText(text_rect, align, text)

    def _paint_server(self, painter, option, index, item, rect, colors, rtl, base_font, selected) -> None:
        inner = rect.adjusted(14, 0, -14, 0)
        name = str(index.data(Qt.DisplayRole) or "")
        icon_text = ""
        if item is not None:
            stored_name = item.data(0, Qt.UserRole + 2)
            stored_icon = item.data(0, Qt.UserRole + 3)
            if stored_name:
                name = str(stored_name)
            if stored_icon:
                icon_text = str(stored_icon)
            else:
                icon_text = item.text(0)[:2].strip()
                full = item.text(0)
                if icon_text and full.startswith(icon_text):
                    name = full[len(icon_text):].strip()
            protocol = item.text(2)
            host = item.text(1)
            ping_text = item.text(3).replace("\u200e", "")
            delay_text = item.text(4).replace("\u200e", "")
            delay_color = item.foreground(4).color()
            ping_color = item.foreground(3).color()
        else:
            protocol = str(index.sibling(0, 2).data(Qt.DisplayRole) or "")
            host = ""
            ping_text = ""
            delay_text = ""
            delay_color = colors["dim"]
            ping_color = colors["dim"]

        # Leading accent bar for the selected server.
        if selected:
            bar_x = inner.right() + 2 if rtl else inner.left() - 10
            painter.setPen(Qt.NoPen)
            painter.setBrush(colors["bar"])
            painter.drawRoundedRect(QRectF(bar_x, rect.center().y() - 15, 3, 30), 1.5, 1.5)

        # Icon tile (rounded square with protocol tint + flag/emoji).
        tile = QRectF(0, 0, 38, 38)
        tile.moveTop(rect.center().y() - 19)
        if rtl:
            tile.moveRight(inner.right())
        else:
            tile.moveLeft(inner.left())
        tint = self._protocol_tint(protocol)
        fill = QColor(tint)
        fill.setAlpha(58 if self._theme == "dark" else 46)
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawRoundedRect(tile, 11, 11)
        emoji_font = QFont(base_font)
        if hasattr(emoji_font, "setFamilies"):
            emoji_font.setFamilies(["Segoe UI Emoji", "Noto Color Emoji", base_font.family()])
        emoji_font.setPointSizeF(max(11.0, base_font.pointSizeF() + 1.0))
        painter.setFont(emoji_font)
        painter.setPen(colors["text"] if self._theme == "light" else QColor("#FFFFFF"))
        glyph = (icon_text or "\U0001F310")[:2]
        painter.drawText(tile, Qt.AlignCenter, glyph)

        # Text block: name (bold) + protocol (dim).
        if rtl:
            text_left = inner.left() + 86
            text_right = inner.right() - 48
        else:
            text_left = inner.left() + 48
            text_right = inner.right() - 86
        text_rect = QRectF(text_left, rect.top() + 10, max(10, text_right - text_left), 22)
        name_font = QFont(base_font)
        name_font.setPointSizeF(max(9.5, base_font.pointSizeF() + 0.8))
        name_font.setBold(True)
        painter.setFont(name_font)
        painter.setPen(colors["text"])
        elided = painter.fontMetrics().elidedText(str(name), Qt.ElideRight, int(text_rect.width()))
        painter.drawText(
            text_rect,
            (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter,
            elided,
        )

        proto_rect = QRectF(text_left, rect.top() + 32, max(10, text_right - text_left), 18)
        proto_font = QFont(base_font)
        proto_font.setPointSizeF(max(7.5, base_font.pointSizeF() - 1.5))
        painter.setFont(proto_font)
        painter.setPen(colors["dim"])
        proto = str(protocol or "")
        if host:
            proto = f"{proto}  ·  {host}" if proto else str(host)
        proto_elided = painter.fontMetrics().elidedText(proto, Qt.ElideRight, int(proto_rect.width()))
        painter.drawText(
            proto_rect,
            (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter,
            proto_elided,
        )

        # Latency on the trailing side (delay beats ping), then chevron.
        latency = delay_text if delay_text and delay_text != "\u2014" else ping_text
        latency_color = delay_color if delay_text and delay_text != "\u2014" else ping_color
        if not latency or latency == "\u2014":
            latency = "n/a"
            latency_color = colors["dim"]
        lat_font = QFont(base_font)
        lat_font.setPointSizeF(max(8.5, base_font.pointSizeF()))
        lat_font.setBold(True)
        painter.setFont(lat_font)
        painter.setPen(QColor(latency_color) if isinstance(latency_color, QColor) else colors["dim"])
        lat_w = 58.0
        if rtl:
            lat_rect = QRectF(inner.left() + 18, rect.center().y() - 10, lat_w, 20)
            lat_align = Qt.AlignLeft | Qt.AlignVCenter
        else:
            lat_rect = QRectF(inner.right() - 18 - lat_w, rect.center().y() - 10, lat_w, 20)
            lat_align = Qt.AlignRight | Qt.AlignVCenter
        painter.drawText(lat_rect, lat_align, str(latency))

        chev_x = inner.left() + 6 if rtl else inner.right() - 6
        self._draw_chevron(painter, chev_x, rect.center().y(), 10, colors["chevron"], "right", rtl)

        # Row divider.
        painter.setPen(QPen(colors["divider"], 1.0))
        painter.drawLine(
            QPointF(rect.left() + 14, rect.bottom() - 0.5),
            QPointF(rect.right() - 14, rect.bottom() - 0.5),
        )
