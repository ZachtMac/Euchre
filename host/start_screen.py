"""First window: start a new game or load a saved one (styled to match the host console)."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

from host.theme import (BG, BUTTON_QSS, ICON_CARDS, ICON_FOLDER_OPEN, ICON_USER_PLUS, RED,
                        base_font, style_title_bar, svg_pixmap)

STYLE = f"""
#startRoot {{ background: {BG}; }}
#startCard {{ background: #FFFFFF; border: 1px solid #E7DEDA; border-radius: 20px; }}
#startBadge {{ background: {RED}; border-radius: 18px; }}
#startTitle {{ color: #1C1917; font-size: 28px; font-weight: 800; }}
#startSub {{ color: #57534E; font-size: 14px; }}
#startFoot {{ color: #A8A29E; font-size: 12px; }}
""" + BUTTON_QSS


class StartScreen(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("startRoot")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setWindowTitle("Euchre Tournament")
        self.setFont(base_font(14))
        self.setStyleSheet(STYLE)
        self.setFixedSize(520, 460)
        self.setFocusPolicy(Qt.StrongFocus)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 28, 28, 20)
        outer.setSpacing(14)

        card = QFrame()
        card.setObjectName("startCard")
        outer.addWidget(card, 1)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(40, 36, 40, 36)
        lay.setSpacing(0)

        badge = QLabel()
        badge.setObjectName("startBadge")
        badge.setFixedSize(68, 68)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(svg_pixmap(ICON_CARDS, "#FFFFFF", 36))
        lay.addWidget(badge, 0, Qt.AlignHCenter)
        lay.addSpacing(18)

        title = QLabel("Euchre Tournament")
        title.setObjectName("startTitle")
        title.setAlignment(Qt.AlignCenter)
        lay.addWidget(title)
        lay.addSpacing(6)

        sub = QLabel("New partners every round. Players send their scores from their phones.")
        sub.setObjectName("startSub")
        sub.setAlignment(Qt.AlignCenter)
        sub.setWordWrap(True)
        lay.addWidget(sub)
        lay.addStretch(1)

        self.new_game_btn = self._button("Start a new game", "primary", ICON_USER_PLUS, "#FFFFFF")
        self.load_game_btn = self._button("Load a saved game", "ghost", ICON_FOLDER_OPEN, "#1C1917")
        lay.addWidget(self.new_game_btn)
        lay.addSpacing(10)
        lay.addWidget(self.load_game_btn)

        foot = QLabel("Games save automatically after every round.")
        foot.setObjectName("startFoot")
        foot.setAlignment(Qt.AlignCenter)
        outer.addWidget(foot)

    @staticmethod
    def _button(text, variant, icon_svg, colour):
        btn = QPushButton(text)
        btn.setProperty("variant", variant)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setMinimumHeight(52)
        btn.setIcon(QIcon(svg_pixmap(icon_svg, colour, 20)))
        btn.setIconSize(QSize(20, 20))
        return btn

    def showEvent(self, event):
        super().showEvent(event)
        style_title_bar(self)
        self.setFocus()  # no focus ring on a button until the user presses Tab
