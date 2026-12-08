"""Pick a saved game from the data folder."""
import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QAbstractItemView, QLabel, QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout, QWidget

from host.dialogs import BrandDialog
from host.pages import describe_save
from server.paths import DATA_DIR
from host.theme import ICON_FOLDER_OPEN

# Files in data/ that are not saved games (lowercase)
EXCLUDE = {"state.json"}


class LoadGameDialog(BrandDialog):
    """
    Lists JSON save files in the saves folder (server/paths.py), newest first, and puts the
    chosen filename (basename, including extension) in .selected_file.
    Double-click a game or press Continue to open it; Back cancels.
    """

    def __init__(self, data_dir=DATA_DIR, parent=None):
        super().__init__(parent, "Load a saved game", ICON_FOLDER_OPEN, tone="red", width=520)
        self.data_dir = os.path.abspath(data_dir)
        self.selected_file = None

        self.add_message("Pick up where you left off. Newest games are at the top.")

        self.list = QListWidget()
        self.list.setObjectName("dlgList")
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.empty_label = QLabel("No saved games yet.\nStart a new game and it will show up here.")
        self.empty_label.setObjectName("emptyText")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.stack = QStackedWidget()
        self.stack.setFixedHeight(300)
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.empty_label)
        self.body.addWidget(self.stack)

        self.back_btn = self.add_button("Back", "ghost", accept=False)
        self.continue_btn = self.add_button("Open game", "primary", accept=False)
        self.continue_btn.clicked.disconnect()
        self.continue_btn.clicked.connect(self.on_continue)
        self.continue_btn.setEnabled(False)

        self.list.itemSelectionChanged.connect(
            lambda: self.continue_btn.setEnabled(bool(self.list.selectedItems())))
        self.list.itemDoubleClicked.connect(self.on_double_click)

        self.populate_file_list()

    def populate_file_list(self):
        self.list.clear()
        files = []
        if os.path.isdir(self.data_dir):
            for fn in os.listdir(self.data_dir):
                if fn.lower().endswith(".json") and fn.lower() not in EXCLUDE:
                    full = os.path.join(self.data_dir, fn)
                    try:
                        mtime = os.path.getmtime(full)
                    except OSError:
                        mtime = 0
                    files.append((mtime, fn))
        files.sort(reverse=True)

        for _, fn in files:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, fn)
            item.setSizeHint(QSize(0, 58))
            item.setToolTip(fn)
            self.list.addItem(item)
            self.list.setItemWidget(item, self._row(fn))

        self.stack.setCurrentWidget(self.list if files else self.empty_label)
        if files:
            self.list.setCurrentRow(0)
            self.list.setFocus()

    def _row(self, fn):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(2)
        game, details = describe_save(os.path.join(self.data_dir, fn))
        name = QLabel(game)
        name.setObjectName("rowName")
        meta = QLabel(details)
        meta.setObjectName("rowMeta")
        lay.addWidget(name)
        lay.addWidget(meta)
        return w

    def on_double_click(self, item: QListWidgetItem):
        fn = item.data(Qt.UserRole)
        if fn:
            self.selected_file = fn
            self.accept()

    def on_continue(self):
        items = self.list.selectedItems()
        if not items:
            return
        fn = items[0].data(Qt.UserRole)
        if fn:
            self.selected_file = fn
            self.accept()
