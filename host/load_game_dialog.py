import os
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QListWidget, QPushButton, QHBoxLayout, QListWidgetItem
from PySide6.QtCore import Qt

class LoadGameDialog(QDialog):
    """
    Dialog that lists JSON save files in a directory (default 'data/') and
    returns the selected filename (basename, including extension) in .selected_file.
    Double-click an item to accept. 'Continue' accepts the selection. 'Back' rejects.
    """
    def __init__(self, data_dir="data", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Load Existing Game")
        self.setMinimumSize(420, 360)

        self.data_dir = os.path.abspath(data_dir)
        self.selected_file = None

        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Select a saved game:"))

        self.list = QListWidget()
        self.list.setSelectionMode(QListWidget.SingleSelection)
        layout.addWidget(self.list, stretch=1)

        # Buttons: Back (cancel) and Continue (accept)
        btn_row = QHBoxLayout()
        self.back_btn = QPushButton("Back")
        self.continue_btn = QPushButton("Continue")
        btn_row.addWidget(self.back_btn)
        btn_row.addStretch()
        btn_row.addWidget(self.continue_btn)
        layout.addLayout(btn_row)

        self.back_btn.clicked.connect(self.reject)
        self.continue_btn.clicked.connect(self.on_continue)
        self.list.itemDoubleClicked.connect(self.on_double_click)

        self.populate_file_list()

    def populate_file_list(self):
        self.list.clear()
        if not os.path.isdir(self.data_dir):
            return

        # Files to hide from the UI (lowercase)
        EXCLUDE = {"state.json"}

        # show files with .json extension, excluding internal files like state.json
        files = sorted(
            f for f in os.listdir(self.data_dir)
            if f.lower().endswith(".json") and f.lower() not in EXCLUDE
        )

        for fn in files:
            # show the base filename (we keep extension so it's clear)
            item = QListWidgetItem(fn)
            item.setData(Qt.UserRole, fn)
            self.list.addItem(item)

    def on_double_click(self, item: QListWidgetItem):
        fn = item.data(Qt.UserRole)
        if fn:
            self.selected_file = fn
            self.accept()

    def on_continue(self):
        items = self.list.selectedItems()
        if not items:
            # no selection: do nothing (user can press Back or select)
            return
        fn = items[0].data(Qt.UserRole)
        if fn:
            self.selected_file = fn
            self.accept()