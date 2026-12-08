"""
Shared look for the host app: fonts, colours, SVG icons, button styles and a wrapping layout.
Used by host_gui.py (main window) and dialogs.py (branded pop-ups).
"""
import sys

from PySide6.QtCore import QByteArray, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLayout

FONT_FAMILIES = ["DM Sans", "Segoe UI Variable Text", "Segoe UI", "Arial"]

RED = "#D7372F"
RED_TEXT = "#C62D25"
INK = "#1C1917"
MUTED = "#57534E"
DIVIDER = "#F3ECE9"

_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{}</svg>')
ICON_LIVE = _SVG.format('<circle cx="12" cy="12" r="9"/><path d="M10 8l6 4-6 4z"/>')
ICON_PLAYERS = _SVG.format('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M16 4.5a3.5 3.5 0 010 7M18.5 14.8c1.6.8 2.7 2.6 3 5.2"/>')
ICON_HISTORY = _SVG.format('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>')
ICON_SAVES = _SVG.format('<path d="M3 6.5A1.5 1.5 0 014.5 5H9l2 2.5h8.5A1.5 1.5 0 0121 9v9.5a1.5 1.5 0 01-1.5 1.5h-15A1.5 1.5 0 013 18.5z"/>')
ICON_QR = _SVG.format('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>')
ICON_CROWN = _SVG.format('<path d="M3 7l4 4 5-7 5 7 4-4-2 12H5z"/>')
ICON_USER_PLUS = _SVG.format('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M19 8v6M16 11h6"/>')
ICON_USER_MINUS = _SVG.format('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.5 3.4-5.5 6.5-5.5s5.7 2 6.5 5.5M16 11h6"/>')
ICON_PENCIL = _SVG.format('<path d="M4 20h4L19 9a2.8 2.8 0 00-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>')
ICON_ALERT = _SVG.format('<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5M12 17.5v.01"/>')
ICON_CARDS = _SVG.format('<rect x="3" y="5" width="11" height="15" rx="2" transform="rotate(-8 8.5 12.5)"/><rect x="10" y="4" width="11" height="15" rx="2"/><path d="M15.5 9.5c-.9-1.1-2.5-.5-2.5.8 0 1.4 2.5 3 2.5 3s2.5-1.6 2.5-3c0-1.3-1.6-1.9-2.5-.8z"/>')
ICON_FOLDER_OPEN = _SVG.format('<path d="M3 18.5V6.5A1.5 1.5 0 014.5 5H9l2 2.5h7A1.5 1.5 0 0119.5 9v1.5"/><path d="M3 18.5l2.6-7A1.5 1.5 0 017 10.5h13.4a1 1 0 01.95 1.3l-2.1 6.7a1.5 1.5 0 01-1.4 1H4.5A1.5 1.5 0 013 18.5z"/>')
ICON_TAG = _SVG.format('<path d="M3 12V4.5A1.5 1.5 0 014.5 3H12l9 9-9 9z"/><circle cx="8" cy="8" r="1.5"/>')
ICON_WIFI_OFF = _SVG.format('<path d="M2 8.5a15 15 0 0120 0M5 12a10 10 0 0114 0M8.5 15.5a5 5 0 017 0M12 19v.01M3 3l18 18"/>')

BUTTON_QSS = """
QPushButton[variant="primary"] { background: #D7372F; color: #FFFFFF; border: 0; border-radius: 12px;
                                 padding: 0 22px; min-height: 48px; font-size: 15px; font-weight: 700; }
QPushButton[variant="primary"]:hover { background: #C2302A; }
QPushButton[variant="primary"]:pressed { background: #A92822; }
QPushButton[variant="primary"]:disabled { background: #EBC3C0; color: #FFFFFF; }
QPushButton[variant="primary"]:focus { border: 2px solid #1C1917; }
QPushButton[variant="ghost"], QPushButton[variant="danger"] {
    background: #FFFFFF; border: 1px solid #E7DEDA; border-radius: 10px; padding: 0 14px;
    min-height: 40px; font-size: 14px; font-weight: 600; color: #1C1917; }
QPushButton[variant="danger"] { border-color: #F3C4C0; color: #B4231C; }
QPushButton[variant="ghost"]:hover, QPushButton[variant="danger"]:hover { background: #FBF7F5; }
QPushButton[variant="ghost"]:focus, QPushButton[variant="danger"]:focus { border: 2px solid #1C1917; }
QPushButton[variant="ghost"]:disabled, QPushButton[variant="danger"]:disabled { color: #A8A29E; border-color: #EFE7E3; }
"""


def base_font(px: int = 14) -> QFont:
    f = QFont()
    f.setFamilies(FONT_FAMILIES)
    f.setPixelSize(px)
    return f


def svg_pixmap(svg: str, color: str, size: int, dpr: float = 2.0) -> QPixmap:
    renderer = QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode("utf-8")))
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)
    painter = QPainter(pm)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pm


class FlowLayout(QLayout):
    """Lays children out left-to-right and wraps onto new lines."""

    def __init__(self, parent=None, spacing=6):
        super().__init__(parent)
        self._items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._arrange(QRect(0, 0, width, 0), dry_run=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._arrange(rect, dry_run=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _arrange(self, rect, dry_run):
        x, y, line_h = rect.x(), rect.y(), 0
        gap = self.spacing()
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line_h > 0:
                x = rect.x()
                y += line_h + gap
                line_h = 0
            if not dry_run:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + gap
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y()


BG = "#FBF7F5"


def style_title_bar(widget, caption: str = BG, text: str = INK) -> None:
    """On Windows 11, paint the native title bar in the app's colours instead of the
    Windows accent colour. Does nothing on other systems or older Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        def colorref(hex_colour):
            h = hex_colour.lstrip("#")
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return ctypes.c_int(r | (g << 8) | (b << 16))

        hwnd = int(widget.winId())
        dwm = ctypes.windll.dwmapi
        for attr, value in ((35, colorref(caption)),   # DWMWA_CAPTION_COLOR
                            (36, colorref(text)),      # DWMWA_TEXT_COLOR
                            (34, colorref("#E7DEDA"))):  # DWMWA_BORDER_COLOR
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
