"""
Euchre Host Console: the host's main window.

Layout (left to right):
  - Rail: slim dark navigation with the join-QR button.
  - Centre: round header with the "scores in" bar, LIVE stats ticker, table
    assignments, the sitting-out and added/removed panels, and a footer with the
    admin link and connection status.
  - Leaderboard: its own full-height column, with leader and runner-up cards.

All data comes from the Flask server (GET /state and /host/current_round every
2 seconds); host actions POST to the /host/* endpoints.
"""
import io
import json
import socket

import qrcode
import requests
from PySide6.QtCore import QElapsedTimer, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLayout, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget,
)

from host import dialogs, sounds
from host.pages import PAGES_QSS, HistoryPage, PlayersPage, SavesPage
from host.stats import compute_facts
from host.theme import (
    style_title_bar,
    BUTTON_QSS, DIVIDER, FONT_FAMILIES, ICON_ALERT, ICON_CROWN, ICON_HISTORY, ICON_LIVE,
    ICON_PLAYERS, ICON_QR, ICON_SAVES, ICON_USER_MINUS, ICON_WIFI_OFF, INK, MUTED, RED_TEXT,
    FlowLayout, svg_pixmap,
)

SERVER = "http://127.0.0.1:5000"
PORT = 5000
REFRESH_MS = 2000

WAITING_ROW = "#FFFBFA"

ROSTER_STYLES = {
    "Pending add": ("#FEF3C7", "#92400E"),
    "Pending removal": ("#FDE8E6", "#9F1F18"),
    "Added": ("#DCFCE7", "#166534"),
    "Removed": ("#F5EFEC", "#57534E"),
}

STYLESHEET = """
#hostRoot { background: #FBF7F5; }

/* Rail */
#rail { background: #1C1917; }
#logo { background: #D7372F; color: #FFFFFF; border-radius: 12px; font-size: 15px; font-weight: 700; }
#railBtn { color: #D6CFCB; background: transparent; border: 0; border-radius: 12px; font-size: 11px; font-weight: 500; }
#railBtn:hover { background: #2E2926; }
#railBtn[active="true"] { background: #2E2926; color: #FFFFFF; font-weight: 600; }
#railBtn:disabled { color: #9C938E; }

/* Header band */
#band { background: #FFFFFF; border-bottom: 1px solid #EFE7E3; }
#roundBadge { background: #D7372F; border-radius: 18px; }
#roundBadgeLabel { color: #FFFFFF; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#roundBadgeNumber { color: #FFFFFF; font-size: 34px; font-weight: 700; }
#gameName { color: #1C1917; font-size: 26px; font-weight: 700; }
#roundBox { background: #EFE7E3; color: #57534E; border-radius: 7px; font-size: 12px; font-weight: 700; }
#roundBox[current="true"] { background: #D7372F; color: #FFFFFF; }
#scoresLabel { color: #1C1917; font-size: 14px; font-weight: 700; }
#progressDetail { color: #57534E; font-size: 14px; font-weight: 600; }
#scoresBar { background: #F5EFEC; border: 0; border-radius: 6px; }
#scoresBar::chunk { background: #16A34A; border-radius: 6px; }

/* LIVE ticker strip */
#tickerStrip { background: #FFFFFF; border-bottom: 1px solid #EFE7E3; }
#liveBlock { background: #D7372F; }
#liveText { color: #FFFFFF; font-size: 20px; font-weight: 700; letter-spacing: 2px; }
#statsText { color: #FFE4E1; font-size: 11px; font-weight: 700; letter-spacing: 2px; }

/* Cards */
#card { background: #FFFFFF; border: 1px solid #EFE7E3; border-radius: 16px; }
#cardTitle { color: #1C1917; font-size: 16px; font-weight: 700; }
#cardNote { color: #57534E; font-size: 13px; }
#emptyNote { color: #57534E; font-size: 14px; }
#card QTableWidget { border: 0; background: transparent; font-size: 14px; color: #1C1917; }
#card QTableWidget::item { border-bottom: 1px solid #F3ECE9; padding: 0 8px; }
#card QHeaderView::section { background: #FFFFFF; color: #57534E; border: 0; border-bottom: 1px solid #F3ECE9;
                             padding: 8px; font-size: 12px; font-weight: 600; }
#barRed, #barGreen { background: #F5EFEC; border: 0; border-radius: 4px; }
#barRed::chunk { background: #D7372F; border-radius: 4px; }
#barGreen::chunk { background: #15803D; border-radius: 4px; }
#pill { border-radius: 6px; padding: 3px 8px; font-size: 12px; font-weight: 600; }

/* Leaderboard column */
#aside { background: #FFFFFF; border-left: 1px solid #EFE7E3; }
#asideTitle { color: #1C1917; font-size: 18px; font-weight: 700; }
#leaderCard { background: #D7372F; border-radius: 14px; border: 3px solid #D7372F; }
#leaderCard[selected="true"] { border-color: #1C1917; }
#leaderName { color: #FFFFFF; font-size: 18px; font-weight: 700; }
#leaderSub { color: #FFE4E1; font-size: 13px; }
#leaderScore { color: #FFFFFF; font-size: 26px; font-weight: 700; }
#runnerCard { background: #FDE8E6; border-radius: 12px; border: 2px solid #FDE8E6; }
#runnerCard[selected="true"] { border-color: #C62D25; }
#runnerRank { color: #9F1F18; font-size: 12px; font-weight: 700; }
#runnerName { color: #1C1917; font-size: 15px; font-weight: 700; }
#runnerScore { color: #57534E; font-size: 14px; font-weight: 600; }
#playerRow { border-radius: 10px; background: transparent; }
#playerRow:hover { background: #FBF3F1; }
#playerRow[selected="true"] { background: #FDE8E6; }
#rankBadge { border-radius: 8px; font-size: 13px; font-weight: 700; background: #F5EFEC; color: #57534E; }
#rowName { color: #1C1917; font-size: 15px; font-weight: 600; }
#rowScore { color: #1C1917; font-size: 16px; font-weight: 700; }
#selHint { color: #57534E; font-size: 13px; }
#divider { background: #F3ECE9; }

/* Footer + toast */
#footer { background: #FFFFFF; border-top: 1px solid #EFE7E3; }
#footerText { color: #57534E; font-size: 13px; }
#toast { background: #1C1917; border-radius: 12px; }
#toast[error="true"] { background: #9F1F18; }
#toastText { color: #FFFFFF; font-size: 14px; }
#toastClose { color: #FFFFFF; background: transparent; border: 0; font-size: 16px; font-weight: 700; }
#toastClose:hover { background: rgba(255, 255, 255, 0.15); border-radius: 6px; }

/* Thin scrollbars */
#hostRoot QScrollBar:vertical { width: 10px; background: transparent; margin: 2px; }
#hostRoot QScrollBar::handle:vertical { background: #D6CCC7; border-radius: 3px; min-height: 30px; }
#hostRoot QScrollBar::add-line:vertical, #hostRoot QScrollBar::sub-line:vertical { height: 0; }
#hostRoot QScrollBar:horizontal { height: 10px; background: transparent; margin: 2px; }
#hostRoot QScrollBar::handle:horizontal { background: #D6CCC7; border-radius: 3px; min-width: 30px; }
#hostRoot QScrollBar::add-line:horizontal, #hostRoot QScrollBar::sub-line:horizontal { width: 0; }
""" + BUTTON_QSS + PAGES_QSS


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def svg_icon(svg: str, color: str, disabled_color: str = "#9C938E", size: int = 20) -> QIcon:
    icon = QIcon()
    icon.addPixmap(svg_pixmap(svg, color, size), QIcon.Normal)
    icon.addPixmap(svg_pixmap(svg, disabled_color, size), QIcon.Disabled)
    return icon


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def repolish(widget: QWidget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def clear_layout(layout: QLayout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            # detach now so stale rows never paint over new ones, then free later
            w.hide()
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def button(text: str, variant: str) -> QPushButton:
    btn = QPushButton(text)
    btn.setProperty("variant", variant)
    btn.setCursor(Qt.PointingHandCursor)
    return btn


def norm(name) -> str:
    return str(name or "").strip().lower()


class ClickableFrame(QFrame):
    """A frame that calls `on_click` when clicked or activated with Space/Enter."""

    def __init__(self, on_click, parent=None):
        super().__init__(parent)
        self._on_click = on_click
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_Hover, True)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_click()
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self._on_click()
        else:
            super().keyPressEvent(event)


class Ticker(QWidget):
    """Horizontally scrolling stats crawl. Pauses while the mouse is over it."""

    SPEED_PX_PER_S = 55.0
    PAD = 32
    GAP = 16

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(112)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._facts = []
        self._widths = []
        self._cycle = 0.0
        self._offset = 0.0
        self._paused = False

        self._big_font = self._font(40, QFont.Bold)
        self._tag_font = self._font(12, QFont.Bold)
        self._tag_font.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        self._text_font = self._font(18, QFont.DemiBold)

        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)

    @staticmethod
    def _font(px, weight):
        f = QFont()
        f.setFamilies(FONT_FAMILIES)
        f.setPixelSize(px)
        f.setWeight(weight)
        return f

    def set_facts(self, facts):
        if facts == self._facts:
            return
        self._facts = list(facts)
        big_m, tag_m, text_m = QFontMetricsF(self._big_font), QFontMetricsF(self._tag_font), QFontMetricsF(self._text_font)
        self._widths = []
        for f in self._facts:
            words = max(tag_m.horizontalAdvance(f["tag"].upper()), text_m.horizontalAdvance(f["text"]))
            self._widths.append(self.PAD + big_m.horizontalAdvance(f["big"]) + self.GAP + words + self.PAD)
        self._cycle = sum(self._widths)
        if self._cycle:
            self._offset %= self._cycle
        self.setToolTip("\n".join(f"{f['tag']}: {f['text']}" for f in self._facts))
        self.update()

    def enterEvent(self, event):
        self._paused = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._paused = False
        super().leaveEvent(event)

    def _tick(self):
        dt = self._clock.restart() / 1000.0
        if self._paused or not self._cycle or not self.isVisible():
            return
        self._offset = (self._offset + self.SPEED_PX_PER_S * min(dt, 0.1)) % self._cycle
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))
        if not self._facts:
            return
        h = self.height()
        mid = h / 2.0
        big_m = QFontMetricsF(self._big_font)
        x = -self._offset
        i = 0
        while x < self.width():
            idx = i % len(self._facts)
            fact, w = self._facts[idx], self._widths[idx]
            if x + w > 0:
                bx = x + self.PAD
                bw = big_m.horizontalAdvance(fact["big"])
                painter.setFont(self._big_font)
                painter.setPen(QColor(RED_TEXT))
                painter.drawText(QRectF(bx, 0, bw + 2, h), Qt.AlignVCenter | Qt.AlignLeft, fact["big"])
                tx = bx + bw + self.GAP
                tw = w - (tx - x) - self.PAD + 2
                painter.setFont(self._tag_font)
                painter.drawText(QRectF(tx, mid - 26, tw, 20), Qt.AlignBottom | Qt.AlignLeft, fact["tag"].upper())
                painter.setFont(self._text_font)
                painter.setPen(QColor(INK))
                painter.drawText(QRectF(tx, mid - 2, tw, 28), Qt.AlignTop | Qt.AlignLeft, fact["text"])
                painter.setPen(QPen(QColor(DIVIDER), 1))
                painter.drawLine(int(x + w), 0, int(x + w), h)
            x += w
            i += 1
        painter.end()


class Toast(QFrame):
    """Dismissible pop-up message shown over the bottom-right of the centre area."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 8, 12)
        lay.setSpacing(10)
        self._text = label("", "toastText", wrap=True)
        self._text.setMaximumWidth(420)
        self._text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        close = QToolButton()
        close.setObjectName("toastClose")
        close.setText("✕")
        close.setToolTip("Dismiss")
        close.setAccessibleName("Dismiss message")
        close.setFixedSize(32, 32)
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.hide)
        lay.addWidget(self._text, 1)
        lay.addWidget(close, 0, Qt.AlignTop)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, error: bool = False, timeout_ms: int = 7000):
        self._text.setText(text)
        self.setProperty("error", error)
        repolish(self)
        self.adjustSize()
        self.show()
        self.raise_()
        if timeout_ms:
            self._timer.start(timeout_ms)
        else:
            self._timer.stop()
        parent = self.parentWidget()
        if parent is not None and hasattr(parent, "_place_toast"):
            parent._place_toast()


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class HostGUI(QWidget):
    def __init__(self, game_state=None):
        super().__init__()
        self.game_state = game_state
        self.setObjectName("hostRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("Euchre Host Console")
        self.setMinimumSize(1100, 720)
        self.resize(1440, 900)

        base_font = QFont()
        base_font.setFamilies(FONT_FAMILIES)
        base_font.setPixelSize(14)
        self.setFont(base_font)
        self.setStyleSheet(STYLESHEET)

        # live data
        self.latest_scores = {}
        self.selected_player = None
        self._last_sig = None
        self._last_state = {}
        self._connected = None
        self._shown_round = None
        self._last_current = {}
        self._local_ip = self._get_local_ip()
        self._ip_refresh_counter = 0
        # what the room has already heard a chime for (None until the first state arrives)
        self._heard_game = None
        self._heard_round = None
        self._heard_loners = None

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_rail())

        self.center_col = QWidget()
        center = QVBoxLayout(self.center_col)
        center.setContentsMargins(0, 0, 0, 0)
        center.setSpacing(0)
        live = QWidget()
        live_lay = QVBoxLayout(live)
        live_lay.setContentsMargins(0, 0, 0, 0)
        live_lay.setSpacing(0)
        live_lay.addWidget(self._build_band())
        live_lay.addWidget(self._build_ticker())
        live_lay.addWidget(self._build_main(), 1)
        self.players_page = PlayersPage(self)
        self.history_page = HistoryPage(self)
        self.saves_page = SavesPage(self)
        self.pages = QStackedWidget()
        self._page_widgets = {"live": live, "players": self.players_page,
                              "history": self.history_page, "saves": self.saves_page}
        for w in self._page_widgets.values():
            self.pages.addWidget(w)
        center.addWidget(self.pages, 1)
        center.addWidget(self._build_footer())
        root.addWidget(self.center_col, 1)

        root.addWidget(self._build_leaderboard())

        self.toast = Toast(self)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_scores)
        self.timer.start(REFRESH_MS)
        self.update_scores()

    # ======= Layout builders =======
    def _build_rail(self):
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(84)
        lay = QVBoxLayout(rail)
        lay.setContentsMargins(10, 18, 10, 18)
        lay.setSpacing(8)
        lay.setAlignment(Qt.AlignHCenter)

        logo = label("EU", "logo")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(40, 40)
        lay.addWidget(logo, 0, Qt.AlignHCenter)
        lay.addSpacing(14)

        self._rail = {}

        def rail_btn(svg, text, active=False, enabled=True, tip="", page=None):
            b = QToolButton()
            b.setObjectName("railBtn")
            b.setText(text)
            b.setIcon(svg_icon(svg, "#FFFFFF" if active else "#D6CFCB"))
            b.setIconSize(QSize(20, 20))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setFixedSize(64, 60)
            b.setProperty("active", active)
            b.setEnabled(enabled)
            b.setToolTip(tip)
            b.setAccessibleName(text)
            if enabled:
                b.setCursor(Qt.PointingHandCursor)
            if page:
                self._rail[page] = (b, svg)
                b.clicked.connect(lambda _=False, p=page: self.show_page(p))
            lay.addWidget(b, 0, Qt.AlignHCenter)
            return b

        rail_btn(ICON_LIVE, "Live", active=True, tip="Live round: tables, scores and stats", page="live")
        rail_btn(ICON_PLAYERS, "Players", tip="Every player with their stats", page="players")
        rail_btn(ICON_HISTORY, "History", tip="Tables and points for every round", page="history")
        rail_btn(ICON_SAVES, "Saves", tip="Switch games or save a copy", page="saves")
        lay.addStretch(1)
        self.show_qr_btn = rail_btn(ICON_QR, "QR", tip="Show the join QR code for phones")
        self.show_qr_btn.clicked.connect(self.on_show_qr)
        return rail

    def _build_band(self):
        band = QFrame()
        band.setObjectName("band")
        lay = QVBoxLayout(band)
        lay.setContentsMargins(28, 20, 28, 18)
        lay.setSpacing(16)

        row = QHBoxLayout()
        row.setSpacing(20)
        badge = QFrame()
        badge.setObjectName("roundBadge")
        badge.setFixedSize(76, 76)
        b_lay = QVBoxLayout(badge)
        b_lay.setContentsMargins(0, 8, 0, 8)
        b_lay.setSpacing(0)
        badge_lbl = label("ROUND", "roundBadgeLabel")
        badge_lbl.setAlignment(Qt.AlignCenter)
        self.round_number_label = label("–", "roundBadgeNumber")
        self.round_number_label.setAlignment(Qt.AlignCenter)
        b_lay.addWidget(badge_lbl)
        b_lay.addWidget(self.round_number_label)
        row.addWidget(badge, 0, Qt.AlignTop)

        title_col = QVBoxLayout()
        title_col.setSpacing(8)
        self.game_name_label = label("Euchre", "gameName", wrap=True)
        title_col.addWidget(self.game_name_label)
        self.round_boxes_host = QWidget()
        self.round_boxes = FlowLayout(self.round_boxes_host, spacing=6)
        title_col.addWidget(self.round_boxes_host)
        row.addLayout(title_col, 1)

        self.next_round_btn = button("Next round  →", "primary")
        self.next_round_btn.clicked.connect(self.on_next_round)
        row.addWidget(self.next_round_btn, 0, Qt.AlignVCenter)
        lay.addLayout(row)

        prog = QHBoxLayout()
        prog.setSpacing(14)
        prog.addWidget(label("Scores in", "scoresLabel"))
        self.scores_bar = QProgressBar()
        self.scores_bar.setObjectName("scoresBar")
        self.scores_bar.setTextVisible(False)
        self.scores_bar.setFixedHeight(12)
        self.scores_bar.setRange(0, 1)
        self.scores_bar.setValue(0)
        prog.addWidget(self.scores_bar, 1)
        self.progress_detail = label("", "progressDetail")
        self.progress_detail.setTextFormat(Qt.RichText)
        prog.addWidget(self.progress_detail)
        lay.addLayout(prog)
        return band

    def _build_ticker(self):
        strip = QFrame()
        strip.setObjectName("tickerStrip")
        strip.setFixedHeight(113)
        lay = QHBoxLayout(strip)
        lay.setContentsMargins(0, 0, 0, 1)
        lay.setSpacing(0)

        live = QFrame()
        live.setObjectName("liveBlock")
        live.setFixedWidth(132)
        l_lay = QVBoxLayout(live)
        l_lay.setAlignment(Qt.AlignCenter)
        l_lay.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.setAlignment(Qt.AlignCenter)
        self._pulse_dot = QLabel()
        self._pulse_dot.setFixedSize(10, 10)
        self._pulse_on = True
        self._set_pulse()
        top.addWidget(self._pulse_dot)
        top.addWidget(label("LIVE", "liveText"))
        l_lay.addLayout(top)
        stats = label("STATS", "statsText")
        stats.setAlignment(Qt.AlignCenter)
        l_lay.addWidget(stats)
        lay.addWidget(live)

        self._pulse_timer = QTimer(self)
        self._pulse_timer.timeout.connect(self._toggle_pulse)
        self._pulse_timer.start(800)

        self.ticker = Ticker()
        lay.addWidget(self.ticker, 1)
        return strip

    def _set_pulse(self):
        color = "#FFFFFF" if self._pulse_on else "#F3A59F"
        self._pulse_dot.setStyleSheet(f"background: {color}; border-radius: 5px;")

    def _toggle_pulse(self):
        self._pulse_on = not self._pulse_on
        self._set_pulse()

    def _card(self, title: str):
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        head = QHBoxLayout()
        title_lbl = label(title, "cardTitle")
        head.addWidget(title_lbl)
        head.addStretch(1)
        lay.addLayout(head)
        return card, lay, head, title_lbl

    @staticmethod
    def _filler() -> QWidget:
        """Empty space that keeps a card's text at the top when its list is hidden."""
        w = QWidget()
        w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        return w

    @staticmethod
    def _plain_table(columns: int, headers=None) -> QTableWidget:
        t = QTableWidget(0, columns)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.setSelectionMode(QAbstractItemView.NoSelection)
        t.setFocusPolicy(Qt.NoFocus)
        t.setShowGrid(False)
        t.verticalHeader().setVisible(False)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        t.setWordWrap(True)
        if headers:
            t.setHorizontalHeaderLabels(headers)
            t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            t.horizontalHeader().setHighlightSections(False)
        else:
            t.horizontalHeader().setVisible(False)
        return t

    def _build_main(self):
        main = QWidget()
        lay = QVBoxLayout(main)
        lay.setContentsMargins(28, 22, 28, 18)
        lay.setSpacing(18)

        # Table assignments
        card, c_lay, head, _ = self._card("Table assignments")
        self.tables_note = label("Still playing listed first", "cardNote")
        head.addWidget(self.tables_note)
        self.tables_view = self._plain_table(4, ["TABLE", "TEAM 1", "TEAM 2", "SCORES IN"])
        hh = self.tables_view.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.Stretch)
        hh.setSectionResizeMode(3, QHeaderView.Fixed)
        self.tables_view.setColumnWidth(3, 230)
        self.tables_view.verticalHeader().setDefaultSectionSize(46)
        c_lay.addWidget(self.tables_view, 1)
        self.tables_empty = label("No tables yet. Press Next round to start the first round.", "emptyNote", wrap=True)
        self.tables_empty.hide()
        c_lay.addWidget(self.tables_empty)
        lay.addWidget(card, 1)

        # Sitting out + added/removed
        row = QHBoxLayout()
        row.setSpacing(18)

        sit_card, s_lay, _, self.sit_title = self._card("Sitting out this round")
        self.sit_view = self._plain_table(3)
        sh = self.sit_view.horizontalHeader()
        sh.setSectionResizeMode(0, QHeaderView.Stretch)
        sh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        sh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.sit_view.verticalHeader().setDefaultSectionSize(38)
        s_lay.addWidget(self.sit_view, 1)
        self.sit_empty = label("Everyone is playing this round.", "emptyNote")
        s_lay.addWidget(self.sit_empty)
        self.sit_filler = self._filler()
        s_lay.addWidget(self.sit_filler, 1)
        sit_card.setMaximumHeight(260)
        row.addWidget(sit_card, 1)

        roster_card, r_lay, _, _ = self._card("Added / removed players")
        self.roster_view = self._plain_table(3)
        rh = self.roster_view.horizontalHeader()
        rh.setSectionResizeMode(0, QHeaderView.Fixed)
        rh.setSectionResizeMode(1, QHeaderView.Stretch)
        rh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.roster_view.setColumnWidth(0, 150)
        self.roster_view.verticalHeader().setDefaultSectionSize(38)
        r_lay.addWidget(self.roster_view, 1)
        self.roster_empty = label("No players added or removed yet.", "emptyNote")
        r_lay.addWidget(self.roster_empty)
        self.roster_filler = self._filler()
        r_lay.addWidget(self.roster_filler, 1)
        r_lay.addWidget(label("Pending changes take effect when the next round starts.", "cardNote", wrap=True))
        roster_card.setMaximumHeight(260)
        row.addWidget(roster_card, 1)

        lay.addLayout(row)
        return main

    def _build_footer(self):
        footer = QFrame()
        footer.setObjectName("footer")
        footer.setFixedHeight(42)
        lay = QHBoxLayout(footer)
        lay.setContentsMargins(28, 0, 28, 0)
        lay.setSpacing(16)
        self.admin_hint_label = label("", "footerText")
        self.admin_hint_label.setTextFormat(Qt.RichText)
        self.admin_hint_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.admin_hint_label)
        lay.addStretch(1)
        self.connection_label = label("", "footerText")
        self.connection_label.setTextFormat(Qt.RichText)
        lay.addWidget(self.connection_label)
        self._update_admin_hint()
        return footer

    def _build_leaderboard(self):
        aside = QFrame()
        aside.setObjectName("aside")
        aside.setFixedWidth(360)
        lay = QVBoxLayout(aside)
        lay.setContentsMargins(14, 22, 14, 14)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setContentsMargins(4, 0, 0, 0)
        head.addWidget(label("Leaderboard", "asideTitle"))
        head.addStretch(1)
        self.add_player_btn = button("+ Add player", "ghost")
        self.add_player_btn.clicked.connect(self.on_add_player)
        head.addWidget(self.add_player_btn)
        lay.addLayout(head)

        self.podium_host = QWidget()
        self.podium = QVBoxLayout(self.podium_host)
        self.podium.setContentsMargins(0, 0, 0, 0)
        self.podium.setSpacing(8)
        lay.addWidget(self.podium_host)

        div = QFrame()
        div.setObjectName("divider")
        div.setFixedHeight(1)
        lay.addWidget(div)

        self.lb_scroll = QScrollArea()
        self.lb_scroll.setWidgetResizable(True)
        self.lb_scroll.setFrameShape(QFrame.NoFrame)
        self.lb_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lb_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.lb_list_host = QWidget()
        self.lb_list = QVBoxLayout(self.lb_list_host)
        self.lb_list.setContentsMargins(0, 0, 4, 0)
        self.lb_list.setSpacing(2)
        self.lb_scroll.setWidget(self.lb_list_host)
        lay.addWidget(self.lb_scroll, 1)

        div2 = QFrame()
        div2.setObjectName("divider")
        div2.setFixedHeight(1)
        lay.addWidget(div2)

        self.sel_hint = label("Select a player to adjust or remove", "selHint", wrap=True)
        lay.addWidget(self.sel_hint)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.manual_score_btn = button("Adjust score", "ghost")
        self.manual_score_btn.clicked.connect(self.on_manual_score)
        self.remove_player_btn = button("Remove", "danger")
        self.remove_player_btn.clicked.connect(self.on_remove_player)
        actions.addWidget(self.manual_score_btn, 1)
        actions.addWidget(self.remove_player_btn, 1)
        lay.addLayout(actions)
        self._update_selection_controls()
        return aside

    # ======= Notifications =======
    def notify(self, text: str, error: bool = False):
        self.toast.show_message(text, error=error)

    def show_table_message(self, text):
        """Kept for compatibility: older code paths reported status here."""
        self.notify(text)

    def _place_toast(self):
        if not self.toast.isVisible():
            return
        self.toast.adjustSize()
        area = self.center_col.geometry()
        x = area.right() - self.toast.width() - 24
        y = area.bottom() - 42 - self.toast.height() - 16
        self.toast.move(max(area.left() + 16, x), max(16, y))

    def showEvent(self, event):
        super().showEvent(event)
        style_title_bar(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_toast()

    # ======= Pages =======
    def show_page(self, key):
        widget = self._page_widgets.get(key)
        if widget is None:
            return
        for page, (btn, svg) in self._rail.items():
            active = page == key
            btn.setProperty("active", active)
            btn.setIcon(svg_icon(svg, "#FFFFFF" if active else "#D6CFCB"))
            repolish(btn)
        self.pages.setCurrentWidget(widget)
        self._render_page(key)

    def _render_page(self, key=None):
        widget = self._page_widgets.get(key) if key else self.pages.currentWidget()
        if widget is None or not hasattr(widget, "update_page"):
            return
        try:
            widget.update_page(self._last_state or {}, self._last_current or {})
        except Exception as exc:
            print("[HostGUI] page render failed:", repr(exc))

    # ======= Selection =======
    def _select(self, name):
        self.set_selected(None if (name is None or name == self.selected_player) else name)

    def set_selected(self, name):
        self.selected_player = name if name in self.latest_scores else None
        self._render_leaderboard(self._last_state)
        self._update_selection_controls()
        self.players_page.sync_selection()

    def _update_selection_controls(self):
        has = bool(self.selected_player)
        self.manual_score_btn.setEnabled(has)
        self.remove_player_btn.setEnabled(has)
        self.sel_hint.setText(f"Selected: {self.selected_player}" if has else "Select a player to adjust or remove")

    # ======= Host actions =======
    def _pause_refresh(self):
        was_active = self.timer.isActive()
        self.timer.stop()
        return was_active

    def _resume_refresh(self, was_active):
        if was_active:
            self.timer.start(REFRESH_MS)

    def _refresh_now(self):
        self._last_sig = None
        self.update_scores()

    @staticmethod
    def _error_text(resp):
        try:
            return resp.json().get("error", resp.text)
        except Exception:
            return resp.text or f"HTTP {resp.status_code}"

    def on_add_player(self):
        """Ask for a name and queue the player to join at the next round (POST /host/mark_add)."""
        was_active = self._pause_refresh()
        try:
            text, ok = dialogs.ask_text(
                self, "Add player", "Who's joining?", placeholder="Player name", ok_text="Add player",
                note="They join when the next round starts, at the room's average score.")
            if not ok or not text or not text.strip():
                return
            name = text.strip()
            try:
                r = requests.post(f"{SERVER}/host/mark_add", json={"player": name}, timeout=5)
                if not r.ok:
                    self.notify(f"Couldn't add {name}: {self._error_text(r)}", error=True)
                    return
                js = r.json() if r.text else {}
                if js.get("success"):
                    self.notify(f"{name} will join when the next round starts.")
                    self._refresh_now()
                else:
                    self.notify(f"Couldn't add {name}: {js.get('error', 'unknown error')}", error=True)
            except Exception:
                self.notify("Network error while adding the player.", error=True)
        finally:
            self._resume_refresh(was_active)

    def on_manual_score(self):
        """Apply a signed point change to the selected player (POST /host/adjust_score)."""
        player = self.selected_player
        if not player:
            self.notify("Select a player in the leaderboard to change their score.")
            return
        old_score = int(self.latest_scores.get(player, 0) or 0)

        was_active = self._pause_refresh()
        try:
            delta, ok = dialogs.ask_score_change(self, player, old_score)
            if not ok or delta == 0:
                return

            try:
                r = requests.post(f"{SERVER}/host/adjust_score",
                                  json={"player": player, "delta": int(delta)}, timeout=5)
                if not r.ok:
                    self.notify(f"Couldn't update {player}: {self._error_text(r)}", error=True)
                    return
                js = r.json() if r.text else {}
                if js.get("success"):
                    self.notify(f"{player}: {old_score} → {js.get('score')} points.")
                    self._refresh_now()
                else:
                    self.notify(f"Couldn't update {player}: {js.get('error', 'unknown error')}", error=True)
            except Exception:
                self.notify("Network error while updating the score.", error=True)
        finally:
            self._resume_refresh(was_active)

    def on_remove_player(self):
        """Mark the selected player for removal after this round (POST /host/mark_remove)."""
        player = self.selected_player
        if not player:
            self.notify("Select a player in the leaderboard to remove them.")
            return

        was_active = self._pause_refresh()
        try:
            if not dialogs.confirm(
                    self, f"Remove {player}?",
                    f"{player} finishes this round and leaves when the next round starts.",
                    note="Their score is kept in the Added / removed list.",
                    confirm_text=f"Remove {player}", cancel_text="Keep playing",
                    icon_svg=ICON_USER_MINUS):
                return
            try:
                r = requests.post(f"{SERVER}/host/mark_remove", json={"player": player}, timeout=5)
                if not r.ok:
                    self.notify(f"Couldn't remove {player}: {self._error_text(r)}", error=True)
                    return
                js = r.json() if r.text else {}
                if js.get("success"):
                    self.notify(f"{player} will be removed when the next round starts.")
                    self._refresh_now()
                else:
                    self.notify(f"Couldn't remove {player}: {js.get('error', 'unknown error')}", error=True)
            except Exception:
                self.notify("Network error while removing the player.", error=True)
        finally:
            self._resume_refresh(was_active)

    def on_next_round(self):
        """Finalize this round and start the next, warning first if scores are missing."""
        was_active = self._pause_refresh()
        try:
            try:
                r = requests.post(f"{SERVER}/host/next_round", json={}, timeout=5)
            except Exception:
                self.notify("Couldn't reach the server to start the next round.", error=True)
                return
            if not r.ok:
                self.notify(f"Failed to start the next round: {self._error_text(r)}", error=True)
                return
            data = r.json()
            if not data.get("success"):
                missing = data.get("missing", [])
                if not missing:
                    self.notify("The server rejected the next-round request.", error=True)
                    return
                count = len(missing)
                who = "player hasn't" if count == 1 else "players haven't"
                if not dialogs.confirm(
                        self, "Some scores are missing",
                        (f"{count} {who} submitted a score for round {self._shown_round}."
                         if self._shown_round else f"{count} {who} submitted a score yet."),
                        names=missing, note="Anyone missing gets no points this round.",
                        confirm_text="Start round anyway", cancel_text="Keep waiting",
                        tone="amber", icon_svg=ICON_ALERT):
                    return
                try:
                    r = requests.post(f"{SERVER}/host/next_round", json={"force": True}, timeout=5)
                    data = r.json() if r.ok else {}
                except Exception:
                    data = {}
                if not data.get("success"):
                    self.notify("Failed to force the next round.", error=True)
                    return
            self.notify(f"Round {data.get('round', '')} started.")
            self._refresh_now()
        finally:
            self._resume_refresh(was_active)

    # ======= Refresh from server =======
    def update_scores(self):
        self._ip_refresh_counter += 1
        if self._ip_refresh_counter >= 15:
            self._ip_refresh_counter = 0
            ip = self._get_local_ip()
            if ip != self._local_ip:
                self._local_ip = ip
                self._update_admin_hint()

        try:
            sresp = requests.get(f"{SERVER}/state", timeout=2)
            sresp.raise_for_status()
            state = sresp.json() or {}
            cresp = requests.get(f"{SERVER}/host/current_round", timeout=2)
            cresp.raise_for_status()
            current = cresp.json() or {}
        except Exception:
            self._set_connection(False)
            return
        self._set_connection(True)

        sig = json.dumps([state, current], sort_keys=True, default=str)
        if sig == self._last_sig:
            return
        self._last_sig = sig
        try:
            self._render(state, current)
        except Exception as exc:  # keep the window alive if one bad payload slips through
            print("[HostGUI] render failed:", repr(exc))

    def _set_connection(self, ok: bool):
        if ok == self._connected:
            return
        previous = self._connected
        self._connected = ok
        if ok:
            self.connection_label.setText('<span style="color:#15803D">●</span> Live · updates every 2 s')
            if previous is False:
                self.notify("Reconnected to the score server.")
        else:
            self.connection_label.setText('<span style="color:#C62D25">●</span> Score server unreachable, retrying')
            self.notify("Can't reach the score server. Retrying every 2 seconds.", error=True)

    def _update_admin_hint(self):
        ip = self._local_ip
        if ip and not ip.startswith("127."):
            base = f"http://{ip}:{PORT}"
            self.admin_hint_label.setText(
                f"Admin page: <b style='color:{INK}'>{base}/admin</b> &nbsp;·&nbsp; Players join at <b style='color:{INK}'>{base}</b>")
        else:
            self.admin_hint_label.setText(
                f"Admin page: add <b style='color:{INK}'>/admin</b> to the join address "
                f"(no network address found, so phones can't connect yet)")

    def _render(self, state: dict, current: dict):
        self._last_state = state
        self._last_current = current
        players_map = state.get("players", {}) or {}
        latest, sit_outs = {}, {}
        for name, pdata in players_map.items():
            try:
                latest[name] = int(pdata.get("score", 0)) if isinstance(pdata, dict) else int(pdata)
            except Exception:
                latest[name] = 0
            sit_outs[name] = int(pdata.get("sit_outs", 0)) if isinstance(pdata, dict) else 0
        self.latest_scores = latest
        if self.selected_player and self.selected_player not in latest:
            self.selected_player = None

        round_num = int(current.get("round", state.get("round", 0)) or 0)
        tables = current.get("tables", []) or []
        submissions = current.get("current_round_submissions", {}) or {}
        submitted = {norm(k) for k in submissions.keys()}

        game_name = state.get("game_name") or getattr(self.game_state, "game_name", "") or "Euchre"
        self.game_name_label.setText(game_name)
        self.setWindowTitle(f"{game_name} · Euchre Host Console")
        self._render_round(round_num)

        # per-table progress
        rows, on_table = [], set()
        for idx, table in enumerate(tables, start=1):
            teams = [t for t in table if isinstance(t, (list, tuple))]
            seats = [p for team in teams for p in team if isinstance(p, str)]
            on_table.update(seats)
            done = sum(1 for p in seats if norm(p) in submitted)
            rows.append({
                "num": idx,
                "team1": " & ".join(teams[0]) if len(teams) > 0 else "—",
                "team2": " & ".join(teams[1]) if len(teams) > 1 else "—",
                "done": done, "total": len(seats),
            })
        expected = sum(r["total"] for r in rows)
        submitted_count = sum(r["done"] for r in rows)
        tables_done = sum(1 for r in rows if r["total"] and r["done"] == r["total"])

        self.scores_bar.setRange(0, max(1, expected))
        self.scores_bar.setValue(submitted_count)
        self.progress_detail.setText(
            f"{submitted_count} / {expected} players · <span style='color:#15803D'>{tables_done}</span> done"
            f" · <span style='color:{RED_TEXT}'>{len(rows) - tables_done}</span> still playing")

        self._announce(game_name, round_num, state.get("loners") or [])
        self.ticker.set_facts(compute_facts(state))
        self._render_tables(rows)
        sitting = sorted((n for n in latest if n not in on_table), key=lambda n: n.lower())
        self._render_sitting(sitting, latest, sit_outs)
        self._render_roster(state, latest)
        self._render_leaderboard(state)
        self._update_selection_controls()
        if self.pages.currentWidget() is not self._page_widgets["live"]:
            self._render_page()

    def _announce(self, game_name: str, round_num: int, loners: list):
        """Chime on the host computer when a new round starts or a loner is reported."""
        ids = {l.get("id") for l in loners if isinstance(l, dict)}
        if game_name != self._heard_game:
            # first state, or a different game was opened: remember it without chiming
            self._heard_game, self._heard_round, self._heard_loners = game_name, round_num, ids
            return
        new_loners = [l for l in loners if isinstance(l, dict) and l.get("id") not in self._heard_loners]
        self._heard_loners |= ids
        if new_loners:
            sounds.play("loner")
            for l in new_loners:
                self.notify(f"LONER! {l.get('player', 'Someone')} snags 4 points at Table {l.get('table', '?')}!")
        elif round_num > (self._heard_round or 0):
            sounds.play("round")
        self._heard_round = max(round_num, self._heard_round or 0)

    def _render_round(self, round_num: int):
        self.round_number_label.setText(str(round_num))
        if round_num == self._shown_round:
            return
        self._shown_round = round_num
        clear_layout(self.round_boxes)
        for r in range(1, round_num + 1):
            box = label(str(r), "roundBox")
            box.setAlignment(Qt.AlignCenter)
            box.setFixedSize(26, 26)
            box.setProperty("current", r == round_num)
            self.round_boxes.addWidget(box)
        self.round_boxes_host.setVisible(round_num > 0)

    def _render_tables(self, rows):
        view = self.tables_view
        scroll = view.verticalScrollBar().value()
        view.setRowCount(0)
        ordered = [r for r in rows if r["done"] < r["total"]] + [r for r in rows if r["done"] >= r["total"]]
        for r in ordered:
            complete = r["total"] > 0 and r["done"] >= r["total"]
            bg = QColor("#FFFFFF" if complete else WAITING_ROW)
            i = view.rowCount()
            view.insertRow(i)
            for col, text in enumerate([str(r["num"]), r["team1"], r["team2"], ""]):
                item = QTableWidgetItem(text)
                item.setBackground(bg)
                f = item.font()
                f.setPixelSize(14)
                f.setWeight(QFont.Bold if col == 0 else QFont.Medium)
                item.setFont(f)
                view.setItem(i, col, item)

            cell = QWidget()
            cell.setObjectName("barCell")
            cell.setStyleSheet("#barCell { background: transparent; }")
            c_lay = QHBoxLayout(cell)
            c_lay.setContentsMargins(8, 0, 12, 0)
            c_lay.setSpacing(10)
            bar = QProgressBar()
            bar.setObjectName("barGreen" if complete else "barRed")
            bar.setTextVisible(False)
            bar.setFixedHeight(8)
            bar.setRange(0, max(1, r["total"]))
            bar.setValue(r["done"])
            status = label("Complete" if complete else f"{r['done']} of {r['total']}")
            status.setFixedWidth(72)
            status.setStyleSheet(f"color: {'#15803D' if complete else MUTED}; font-size: 13px; font-weight: 600;")
            c_lay.addWidget(bar, 1)
            c_lay.addWidget(status)
            view.setCellWidget(i, 3, cell)
        view.verticalScrollBar().setValue(scroll)
        view.setVisible(bool(rows))
        self.tables_note.setVisible(bool(rows))
        self.tables_empty.setVisible(not rows)

    def _render_sitting(self, sitting, latest, sit_outs):
        self.sit_title.setText(f"Sitting out this round · {len(sitting)}")
        view = self.sit_view
        view.setRowCount(0)
        for name in sitting:
            i = view.rowCount()
            view.insertRow(i)
            name_item = QTableWidgetItem(name)
            f = name_item.font()
            f.setWeight(QFont.DemiBold)
            name_item.setFont(f)
            count_item = QTableWidgetItem(f"sat out {sit_outs.get(name, 0)}×")
            count_item.setForeground(QColor(MUTED))
            pts_item = QTableWidgetItem(f"{latest.get(name, 0)} pts")
            pts_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            pf = pts_item.font()
            pf.setWeight(QFont.Bold)
            pts_item.setFont(pf)
            view.setItem(i, 0, name_item)
            view.setItem(i, 1, count_item)
            view.setItem(i, 2, pts_item)
        view.setVisible(bool(sitting))
        self.sit_empty.setVisible(not sitting)
        self.sit_filler.setVisible(not sitting)

    def _render_roster(self, state, latest):
        entries = []
        for name in state.get("pending_additions", []) or []:
            entries.append(("Pending add", name, None))
        for name in state.get("pending_removals", []) or []:
            entries.append(("Pending removal", name, latest.get(name, 0)))
        added = state.get("added_players", {}) or {}
        if isinstance(added, dict):
            entries += [("Added", n, s) for n, s in added.items()]
        removed = state.get("removed_players", {}) or {}
        if isinstance(removed, dict):
            entries += [("Removed", n, s) for n, s in removed.items()]

        view = self.roster_view
        view.setRowCount(0)
        for status, name, score in entries:
            i = view.rowCount()
            view.insertRow(i)
            bg, fg = ROSTER_STYLES[status]
            pill_host = QWidget()
            pill_host.setObjectName("pillCell")
            pill_host.setStyleSheet("#pillCell { background: transparent; }")
            p_lay = QHBoxLayout(pill_host)
            p_lay.setContentsMargins(6, 0, 0, 0)
            pill = label(status, "pill")
            pill.setStyleSheet(f"background: {bg}; color: {fg};")
            pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            p_lay.addWidget(pill, 0, Qt.AlignVCenter)
            p_lay.addStretch(1)
            view.setItem(i, 0, QTableWidgetItem(""))
            view.setCellWidget(i, 0, pill_host)
            name_item = QTableWidgetItem(name)
            f = name_item.font()
            f.setWeight(QFont.DemiBold)
            name_item.setFont(f)
            view.setItem(i, 1, name_item)
            pts = QTableWidgetItem("joins at the room average" if score is None else f"{score} pts")
            pts.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if score is None:
                pts.setForeground(QColor(MUTED))
            view.setItem(i, 2, pts)
        view.setVisible(bool(entries))
        self.roster_empty.setVisible(not entries)
        self.roster_filler.setVisible(not entries)

    def _render_leaderboard(self, state):
        scores = self.latest_scores
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        ranks = {name: 1 + sum(1 for _, s in ranked if s > score) for name, score in ranked}

        clear_layout(self.podium)
        if ranked:
            leader, lead_score = ranked[0]
            card = ClickableFrame(lambda n=leader: self._select(n))
            card.setObjectName("leaderCard")
            card.setProperty("selected", leader == self.selected_player)
            c_lay = QHBoxLayout(card)
            c_lay.setContentsMargins(14, 12, 16, 12)
            c_lay.setSpacing(12)
            crown = QLabel()
            crown.setPixmap(svg_pixmap(ICON_CROWN, "#FFFFFF", 22))
            c_lay.addWidget(crown, 0, Qt.AlignVCenter)
            text_col = QVBoxLayout()
            text_col.setSpacing(2)
            text_col.addWidget(label(leader, "leaderName", wrap=True))
            if len(ranked) > 1:
                gap = lead_score - ranked[1][1]
                sub = "Tied for the lead" if gap == 0 else f"Leading by {gap}"
            else:
                sub = "Current leader"
            text_col.addWidget(label(sub, "leaderSub"))
            c_lay.addLayout(text_col, 1)
            c_lay.addWidget(label(str(lead_score), "leaderScore"), 0, Qt.AlignVCenter)
            self.podium.addWidget(card)

            runners = ranked[1:3]
            if runners:
                grid = QGridLayout()
                grid.setSpacing(8)
                for col, (name, score) in enumerate(runners):
                    rc = ClickableFrame(lambda n=name: self._select(n))
                    rc.setObjectName("runnerCard")
                    rc.setProperty("selected", name == self.selected_player)
                    r_lay = QVBoxLayout(rc)
                    r_lay.setContentsMargins(12, 10, 12, 10)
                    r_lay.setSpacing(2)
                    r_lay.addWidget(label(f"#{ranks[name]}", "runnerRank"))
                    r_lay.addWidget(label(name, "runnerName", wrap=True))
                    r_lay.addWidget(label(f"{score} pts", "runnerScore"))
                    grid.addWidget(rc, 0, col)
                    grid.setColumnStretch(col, 1)
                self.podium.addLayout(grid)

        scroll = self.lb_scroll.verticalScrollBar().value()
        clear_layout(self.lb_list)
        for name, score in ranked[3:]:
            row = ClickableFrame(lambda n=name: self._select(n))
            row.setObjectName("playerRow")
            row.setProperty("selected", name == self.selected_player)
            row.setMinimumHeight(46)
            r_lay = QHBoxLayout(row)
            r_lay.setContentsMargins(10, 8, 10, 8)
            r_lay.setSpacing(12)
            badge = label(str(ranks[name]), "rankBadge")
            badge.setAlignment(Qt.AlignCenter)
            badge.setFixedSize(28, 28)
            r_lay.addWidget(badge, 0, Qt.AlignVCenter)
            r_lay.addWidget(label(name, "rowName", wrap=True), 1)
            score_lbl = label(str(score), "rowScore")
            score_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            r_lay.addWidget(score_lbl, 0, Qt.AlignVCenter)
            self.lb_list.addWidget(row)
        self.lb_list.addStretch(1)
        QTimer.singleShot(0, lambda v=scroll: self.lb_scroll.verticalScrollBar().setValue(v))

    # ======= Join QR =======
    def _get_local_ip(self) -> str:
        """Best-effort LAN address (opens a UDP socket; no traffic is sent). Falls back to 127.0.0.1."""
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        except Exception:
            ip = "127.0.0.1"
        finally:
            s.close()
        return ip

    def show_connection_qr(self, port: int = PORT, path: str = "/"):
        """Show a non-blocking window with a QR code for http://<local_ip>:<port><path>."""
        url = f"http://{self._get_local_ip()}:{int(port)}{path}"
        try:
            qr_img = qrcode.make(url)
            buf = io.BytesIO()
            qr_img.save(buf, format="PNG")
            pix = QPixmap()
            pix.loadFromData(buf.getvalue())

            dlg = dialogs.BrandDialog(self, "Scan to join", ICON_QR, tone="red", width=420)
            dlg.setModal(False)
            dlg.add_message("Players scan this with their phone camera to submit scores.", "dlgNote")
            img = QLabel()
            img.setPixmap(pix.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            img.setAlignment(Qt.AlignCenter)
            dlg.body.addWidget(img)
            url_lbl = QLabel(url)
            url_lbl.setObjectName("qrUrl")
            url_lbl.setWordWrap(True)
            url_lbl.setAlignment(Qt.AlignCenter)
            url_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            dlg.body.addWidget(url_lbl)
            copy_btn = dlg.add_button("Copy link", "ghost", accept=False)
            copy_btn.clicked.disconnect()

            def copy_link():
                QApplication.clipboard().setText(url)
                copy_btn.setText("Copied ✓")
                QTimer.singleShot(1500, lambda: copy_btn.setText("Copy link"))

            copy_btn.clicked.connect(copy_link)
            dlg.add_button("Done", "primary", accept=True, default=True)

            if getattr(self, "_qr_dialog", None) is not None and self._qr_dialog.isVisible():
                self._qr_dialog.close()
            self._qr_dialog = dlg
            dlg.show()
        except Exception as e:
            print("[HostGUI] QR generation failed:", repr(e))
            try:
                QApplication.clipboard().setText(url)
            except Exception:
                pass
            self.notify(f"Couldn't draw the QR code. The join address was copied instead: {url}", error=True)

    def on_show_qr(self):
        ip = self._get_local_ip()
        if ip.startswith("127.") or ip == "0.0.0.0":
            dialogs.inform(
                self, "No network address found",
                "This computer doesn't seem to be on a network, so phones won't be able to reach it.",
                note="Check the Wi-Fi connection or firewall. The QR code only works on this computer.",
                icon_svg=ICON_WIFI_OFF)
        self.show_connection_qr(port=PORT, path="/")


if __name__ == "__main__":
    app = QApplication([])
    gui = HostGUI()
    gui.show()
    app.exec()
