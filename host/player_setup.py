"""New game, step 2 of 2: enter the players."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QStackedWidget, QToolButton, QWidget)

from host.dialogs import BrandDialog, _styled_line_edit
from host.theme import ICON_PLAYERS

MIN_PLAYERS = 4


class PlayerSetupDialog(BrandDialog):
    def __init__(self, parent=None):
        super().__init__(parent, "Who's playing?", ICON_PLAYERS, tone="red", width=520)
        self.players = []

        self.add_message("Step 2 of 2", "dlgNote")
        self.add_message(f"Add everyone who's playing tonight (at least {MIN_PLAYERS}). "
                         "You can paste several names separated by commas.")

        row = QHBoxLayout()
        row.setSpacing(10)
        self.name_input = _styled_line_edit("Player name")
        row.addWidget(self.name_input, 1)
        self.add_btn = QPushButton("Add")
        self.add_btn.setProperty("variant", "ghost")
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setAutoDefault(False)
        self.add_btn.setMinimumHeight(44)
        self.add_btn.setEnabled(False)
        row.addWidget(self.add_btn)
        self.body.addLayout(row)

        self.list_widget = QListWidget()
        self.list_widget.setObjectName("dlgList")
        self.list_widget.setSelectionMode(QAbstractItemView.NoSelection)
        self.list_widget.setFocusPolicy(Qt.NoFocus)
        self.list_widget.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.empty_label = QLabel("No players yet")
        self.empty_label.setObjectName("emptyText")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.stack = QStackedWidget()
        self.stack.setFixedHeight(260)
        self.stack.addWidget(self.list_widget)
        self.stack.addWidget(self.empty_label)
        self.body.addWidget(self.stack)

        self.dup_note = self.add_message("", "dlgNote")
        self.dup_note.hide()

        # footer: player count on the left, buttons on the right
        self.count_label = QLabel()
        self.count_label.setObjectName("countText")
        self.buttons.insertWidget(0, self.count_label)
        self.back_btn = self.add_button("Back", "ghost", accept=False)
        self.start_btn = self.add_button("Start game", "primary", accept=True)
        self.start_btn.setEnabled(False)

        self.add_btn.clicked.connect(self.add_player)
        self.name_input.returnPressed.connect(self.add_player)
        self.name_input.textChanged.connect(lambda t: self.add_btn.setEnabled(bool(t.strip())))
        self.name_input.setFocus()
        self._refresh()

    def add_player(self):
        raw = self.name_input.text()
        names = [n.strip()[:40] for n in raw.split(",") if n.strip()]
        if not names:
            return
        skipped = []
        for name in names:
            if name.lower() in {p.lower() for p in self.players}:
                skipped.append(name)
                continue
            self.players.append(name)
        self.name_input.clear()
        if skipped:
            self.dup_note.setText("Already on the list: " + ", ".join(skipped))
            self.dup_note.show()
        else:
            self.dup_note.hide()
        self._rebuild_list()
        self.list_widget.scrollToBottom()

    def remove_player(self, name):
        if name in self.players:
            self.players.remove(name)
        self.dup_note.hide()
        self._rebuild_list()
        self.name_input.setFocus()

    def remove_selected(self):
        """Old API: remove the current row."""
        row = self.list_widget.currentRow()
        if 0 <= row < len(self.players):
            self.remove_player(self.players[row])

    def _rebuild_list(self):
        self.list_widget.clear()
        for i, name in enumerate(self.players, 1):
            item = QListWidgetItem()
            item.setSizeHint(QSize(0, 40))
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, self._row(i, name))
        self._refresh()

    def _row(self, number, name):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 0, 6, 0)
        lay.setSpacing(10)
        num = QLabel(str(number))
        num.setObjectName("rowNum")
        num.setFixedWidth(22)
        lay.addWidget(num)
        lbl = QLabel(name)
        lbl.setObjectName("rowName")
        lay.addWidget(lbl, 1)
        rm = QToolButton()
        rm.setObjectName("rowRemove")
        rm.setText("✕")
        rm.setFixedSize(28, 28)
        rm.setCursor(Qt.PointingHandCursor)
        rm.setToolTip(f"Remove {name}")
        rm.setAccessibleName(f"Remove {name}")
        rm.clicked.connect(lambda _=False, n=name: self.remove_player(n))
        lay.addWidget(rm)
        return w

    def _refresh(self):
        n = len(self.players)
        enough = n >= MIN_PLAYERS
        self.start_btn.setEnabled(enough)
        if n == 0:
            text = f"Need at least {MIN_PLAYERS} players"
        elif enough:
            text = f"{n} players ✓"
        else:
            text = f"{n} of {MIN_PLAYERS} players"
        self.count_label.setText(text)
        self.count_label.setProperty("ok", "true" if enough else "false")
        self.count_label.style().unpolish(self.count_label)
        self.count_label.style().polish(self.count_label)
        self.stack.setCurrentWidget(self.empty_label if n == 0 else self.list_widget)
