"""
Branded pop-up dialogs for the host app (white card, red accent), replacing the
plain QInputDialog / QMessageBox windows, which follow Windows' dark mode.

Public helpers (all modal, all return plain values):
  ask_text(parent, title, message, ...)        -> (text, ok)
  ask_score_change(parent, player, current)    -> (delta, ok)
  confirm(parent, title, message, ...)         -> bool
  inform(parent, title, message, ...)          -> None
"""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QPalette
from PySide6.QtWidgets import (
    QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from host.theme import (
    BUTTON_QSS, FlowLayout, ICON_ALERT, ICON_PENCIL, ICON_USER_MINUS, ICON_USER_PLUS,
    base_font, svg_pixmap,
)

TONES = {
    # badge background, icon colour
    "red": ("#FDE8E6", "#C62D25"),
    "amber": ("#FEF3C7", "#B45309"),
    "neutral": ("#F5EFEC", "#57534E"),
}

DIALOG_QSS = """
#dlgCard { background: #FFFFFF; border: 1px solid #E7DEDA; border-radius: 18px; }
#dlgTitle { color: #1C1917; font-size: 19px; font-weight: 700; }
#dlgMessage { color: #1C1917; font-size: 15px; }
#dlgNote { color: #57534E; font-size: 13px; }
#dlgClose { color: #57534E; background: transparent; border: 0; border-radius: 8px; font-size: 15px; font-weight: 700; }
#dlgClose:hover { background: #F5EFEC; color: #1C1917; }
#dlgInput { background: #FFFFFF; color: #1C1917; border: 1px solid #E7DEDA; border-radius: 10px;
            padding: 0 12px; min-height: 44px; font-size: 16px;
            selection-background-color: #FDE8E6; selection-color: #1C1917; }
#dlgInput:focus { border: 2px solid #D7372F; padding: 0 11px; }
#chip { background: #F5EFEC; color: #1C1917; border-radius: 13px; padding: 4px 12px; font-size: 13px; font-weight: 600; }
#chipBtn { background: #FFFFFF; color: #1C1917; border: 1px solid #E7DEDA; border-radius: 10px;
           min-height: 36px; min-width: 52px; font-size: 14px; font-weight: 600; }
#chipBtn:hover { background: #FBF7F5; }
#chipBtn:focus { border: 2px solid #1C1917; }
#previewBox { background: #FBF7F5; border-radius: 12px; }
#previewLabel { color: #57534E; font-size: 13px; font-weight: 600; }
#previewOld { color: #57534E; font-size: 22px; font-weight: 600; }
#previewArrow { color: #A8A29E; font-size: 20px; }
#previewNew { color: #1C1917; font-size: 30px; font-weight: 700; }
#previewDelta { font-size: 14px; font-weight: 700; }
#chipScroll, #chipScroll > QWidget > QWidget { background: transparent; border: 0; }
#dlgList { background: #FBF7F5; border: 1px solid #E7DEDA; border-radius: 12px; padding: 6px; outline: 0; color: #1C1917; }
#dlgList::item { border-radius: 8px; padding: 0; margin: 1px 0; }
#dlgList::item:hover { background: #F5EFEC; }
#dlgList::item:selected { background: #FDE8E6; color: #1C1917; }
#rowName { color: #1C1917; font-size: 15px; font-weight: 600; background: transparent; }
#rowMeta { color: #57534E; font-size: 12px; background: transparent; }
#rowNum { color: #A8A29E; font-size: 13px; font-weight: 600; background: transparent; }
#rowRemove { color: #A8A29E; background: transparent; border: 0; border-radius: 6px; font-size: 13px; font-weight: 700; }
#rowRemove:hover { color: #B4231C; background: #FDE8E6; }
#emptyText { color: #A8A29E; font-size: 14px; background: #FBF7F5; border: 1px solid #E7DEDA; border-radius: 12px; }
#countText { color: #57534E; font-size: 13px; font-weight: 600; }
#countText[ok="true"] { color: #15803D; }
#qrUrl { color: #1C1917; font-size: 15px; font-weight: 600; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 4px 2px; }
QScrollBar::handle:vertical { background: #DDD3CF; border-radius: 3px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #C9BDB8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
""" + BUTTON_QSS


class BrandDialog(QDialog):
    """Frameless, draggable white card with an icon badge, title, close button and a button row."""

    def __init__(self, parent, title: str, icon_svg: str, tone: str = "red", width: int = 460):
        super().__init__(parent)
        # With no parent (e.g. a startup error) it must be a real window: taskbar entry, in front
        kind = Qt.Dialog if parent is not None else (Qt.Window | Qt.WindowStaysOnTopHint)
        self.setWindowFlags(kind | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setWindowTitle(title)
        self.setFont(base_font(14))
        self.setStyleSheet(DIALOG_QSS)
        self._drag_from = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 24)

        self.card = QFrame()
        self.card.setObjectName("dlgCard")
        self.card.setFixedWidth(width)
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(28, 25, 23, 70))
        self.card.setGraphicsEffect(shadow)
        outer.addWidget(self.card)

        lay = QVBoxLayout(self.card)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(16)

        self.header = QWidget()
        head = QHBoxLayout(self.header)
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(14)
        bg, fg = TONES.get(tone, TONES["red"])
        badge = QLabel()
        badge.setFixedSize(44, 44)
        badge.setAlignment(Qt.AlignCenter)
        badge.setStyleSheet(f"background: {bg}; border-radius: 12px;")
        badge.setPixmap(svg_pixmap(icon_svg, fg, 22))
        head.addWidget(badge, 0, Qt.AlignTop)
        title_lbl = QLabel(title)
        title_lbl.setObjectName("dlgTitle")
        title_lbl.setWordWrap(True)
        head.addWidget(title_lbl, 1, Qt.AlignVCenter)
        close = QToolButton()
        close.setObjectName("dlgClose")
        close.setText("✕")
        close.setToolTip("Close")
        close.setAccessibleName("Close")
        close.setFixedSize(32, 32)
        close.setCursor(Qt.PointingHandCursor)
        close.setFocusPolicy(Qt.NoFocus)
        close.clicked.connect(self.reject)
        head.addWidget(close, 0, Qt.AlignTop)
        lay.addWidget(self.header)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(12)
        lay.addLayout(self.body)

        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(10)
        self.buttons.addStretch(1)
        lay.addLayout(self.buttons)

    # --- building blocks ---
    def add_message(self, text: str, name: str = "dlgMessage") -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName(name)
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.PlainText)
        lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)  # error details can be copied
        self.body.addWidget(lbl)
        return lbl

    def add_button(self, text: str, variant: str, accept: bool, default: bool = False) -> QPushButton:
        btn = QPushButton(text)
        btn.setProperty("variant", variant)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(44)
        # size from the styled font (bold 15 px) + padding, so a focus border never squeezes the text
        f = base_font(15)
        f.setBold(True)
        btn.setMinimumWidth(max(96, QFontMetrics(f).horizontalAdvance(text) + 56))
        btn.setAutoDefault(False)
        btn.setDefault(default)
        btn.clicked.connect(self.accept if accept else self.reject)
        self.buttons.addWidget(btn)
        if default:
            btn.setFocus()
        return btn

    # --- drag the frameless window by its header ---
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = self.header.mapFrom(self, event.position().toPoint())
            if self.header.rect().contains(pos):
                self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_from is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_from)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_from = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            centre = parent.window().frameGeometry().center()
        else:
            screen = self.screen() or QGuiApplication.primaryScreen()
            centre = screen.availableGeometry().center() if screen else None
        if centre is not None:
            self.move(centre - QPoint(self.width() // 2, self.height() // 2))
        if parent is None:
            self.raise_()
            self.activateWindow()


def _styled_line_edit(placeholder: str = "") -> QLineEdit:
    edit = QLineEdit()
    edit.setObjectName("dlgInput")
    edit.setPlaceholderText(placeholder)
    pal = edit.palette()
    pal.setColor(QPalette.PlaceholderText, QColor("#A8A29E"))
    pal.setColor(QPalette.Text, QColor("#1C1917"))
    edit.setPalette(pal)
    return edit


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------
def ask_text(parent, title: str, message: str, placeholder: str = "", ok_text: str = "OK",
             note: str = "", icon_svg: str = ICON_USER_PLUS):
    """Ask for one line of text. Returns (text, ok); OK is disabled while the box is empty."""
    dlg = BrandDialog(parent, title, icon_svg, tone="red")
    dlg.add_message(message)
    edit = _styled_line_edit(placeholder)
    dlg.body.addWidget(edit)
    if note:
        dlg.add_message(note, "dlgNote")
    dlg.add_button("Cancel", "ghost", accept=False)
    ok = dlg.add_button(ok_text, "primary", accept=True, default=True)
    ok.setEnabled(False)
    edit.textChanged.connect(lambda t: ok.setEnabled(bool(t.strip())))
    edit.returnPressed.connect(lambda: ok.isEnabled() and dlg.accept())
    edit.setFocus()
    accepted = dlg.exec() == QDialog.Accepted
    return edit.text().strip(), accepted and bool(edit.text().strip())


def ask_score_change(parent, player: str, current: int):
    """
    Ask how many points to add or take away, with quick buttons and a live
    "old → new" preview (scores can't go below 0). Returns (delta, ok).
    """
    dlg = BrandDialog(parent, f"Adjust {player}'s score", ICON_PENCIL, tone="red")
    dlg.add_message("Add or take away points. Use the buttons or type a number (negative to subtract).", "dlgNote")

    spin = QSpinBox()
    spin.setObjectName("dlgInput")
    spin.setRange(-1000, 1000)
    spin.setValue(0)
    spin.setButtonSymbols(QSpinBox.NoButtons)
    spin.setAlignment(Qt.AlignCenter)
    spin.setPrefix("")
    spin.setAccessibleName("Points to add or subtract")
    spin.setMinimumHeight(48)
    f = spin.font()
    f.setPixelSize(20)
    f.setBold(True)
    spin.setFont(f)

    def quick(step):
        b = QPushButton(f"{step:+d}")
        b.setObjectName("chipBtn")
        b.setCursor(Qt.PointingHandCursor)
        b.setAutoDefault(False)
        b.setAccessibleName(f"{'Add' if step > 0 else 'Subtract'} {abs(step)}")
        b.clicked.connect(lambda: spin.setValue(spin.value() + step))
        return b

    row = QHBoxLayout()
    row.setSpacing(8)
    for step in (-5, -1):
        row.addWidget(quick(step))
    row.addWidget(spin, 1)
    for step in (1, 5):
        row.addWidget(quick(step))
    dlg.body.addLayout(row)

    preview = QFrame()
    preview.setObjectName("previewBox")
    p_lay = QHBoxLayout(preview)
    p_lay.setContentsMargins(16, 12, 16, 12)
    p_lay.setSpacing(12)
    cap = QLabel("New score")
    cap.setObjectName("previewLabel")
    old_lbl = QLabel(str(current))
    old_lbl.setObjectName("previewOld")
    arrow = QLabel("→")
    arrow.setObjectName("previewArrow")
    new_lbl = QLabel(str(current))
    new_lbl.setObjectName("previewNew")
    delta_lbl = QLabel("")
    delta_lbl.setObjectName("previewDelta")
    p_lay.addWidget(cap)
    p_lay.addStretch(1)
    p_lay.addWidget(old_lbl, 0, Qt.AlignVCenter)
    p_lay.addWidget(arrow, 0, Qt.AlignVCenter)
    p_lay.addWidget(new_lbl, 0, Qt.AlignVCenter)
    p_lay.addWidget(delta_lbl, 0, Qt.AlignVCenter)
    dlg.body.addWidget(preview)
    floor_note = dlg.add_message("Scores can't go below 0.", "dlgNote")
    floor_note.hide()

    dlg.add_button("Cancel", "ghost", accept=False)
    apply_btn = dlg.add_button("Apply change", "primary", accept=True, default=True)

    def refresh(value):
        new = max(0, current + value)
        new_lbl.setText(str(new))
        if value == 0:
            delta_lbl.setText("")
        else:
            colour = "#15803D" if value > 0 else "#C62D25"
            delta_lbl.setText(f"({value:+d})")
            delta_lbl.setStyleSheet(f"color: {colour};")
        floor_note.setVisible(current + value < 0)
        apply_btn.setEnabled(value != 0)

    spin.valueChanged.connect(refresh)
    refresh(0)
    spin.setFocus()
    spin.selectAll()
    accepted = dlg.exec() == QDialog.Accepted
    return spin.value(), accepted and spin.value() != 0


def confirm(parent, title: str, message: str, *, note: str = "", names=None,
            confirm_text: str = "Yes", cancel_text: str = "Cancel",
            tone: str = "red", icon_svg: str = ICON_USER_MINUS, default_confirm: bool = False) -> bool:
    """
    Yes/no question. `names` (optional) are shown as wrapping chips, for example the
    players still missing a score. The safe choice (cancel) is the default unless
    default_confirm is set, so pressing Enter never does the destructive thing by accident.
    """
    dlg = BrandDialog(parent, title, icon_svg, tone=tone)
    dlg.add_message(message)
    if names:
        chips_host = QWidget()
        flow = FlowLayout(chips_host, spacing=6)
        for n in names:
            chip = QLabel(n)
            chip.setObjectName("chip")
            flow.addWidget(chip)
        scroll = QScrollArea()
        scroll.setObjectName("chipScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(chips_host)
        scroll.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        dlg.body.addWidget(scroll)
        # Measure only once the chips have their stylesheet padding, or rows get clipped.
        for chip in chips_host.findChildren(QLabel):
            chip.ensurePolished()
            chip.adjustSize()
        width = dlg.card.width() - 48 - 4
        scroll.setFixedHeight(min(168, flow.heightForWidth(width) + 4))
    if note:
        dlg.add_message(note, "dlgNote")
    dlg.add_button(cancel_text, "ghost", accept=False, default=not default_confirm)
    dlg.add_button(confirm_text, "primary", accept=True, default=default_confirm)
    return dlg.exec() == QDialog.Accepted


def inform(parent, title: str, message: str, *, note: str = "", tone: str = "amber",
           icon_svg: str = ICON_ALERT, ok_text: str = "OK"):
    """A message with a single OK button."""
    dlg = BrandDialog(parent, title, icon_svg, tone=tone)
    dlg.add_message(message)
    if note:
        dlg.add_message(note, "dlgNote")
    dlg.add_button(ok_text, "primary", accept=True, default=True)
    dlg.exec()
