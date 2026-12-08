from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton,
    QLineEdit, QListWidget, QListWidgetItem, QLabel
)

class PlayerSetupDialog(QDialog):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Enter Players")
        self.players = []

        layout = QVBoxLayout()
        self.setLayout(layout)

        label = QLabel("Add all players before starting the game:")
        layout.addWidget(label)

        # Input row
        input_row = QHBoxLayout()
        self.name_input = QLineEdit()
        add_btn = QPushButton("Add")

        input_row.addWidget(self.name_input)
        input_row.addWidget(add_btn)
        layout.addLayout(input_row)

        # Player list
        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget)

        # Buttons
        btn_row = QHBoxLayout()
        self.remove_btn = QPushButton("Remove Selected")
        self.start_btn = QPushButton("Start Game")
        self.start_btn.setEnabled(False)

        btn_row.addWidget(self.remove_btn)
        btn_row.addWidget(self.start_btn)
        layout.addLayout(btn_row)

        # Connections
        add_btn.clicked.connect(self.add_player)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.start_btn.clicked.connect(self.accept)

    def add_player(self):
        name = self.name_input.text().strip()
        if not name:
            return

        # Normalize for duplicate checking (case/whitespace-insensitive)
        norm = name.lower()
        existing_norms = [p.lower().strip() for p in self.players]
        if norm in existing_norms:
            # Optionally show a small message to the user
            # For now we silently ignore duplicates; you could add a QMessageBox if desired
            self.name_input.clear()
            return

        self.players.append(name)
        self.list_widget.addItem(QListWidgetItem(name))
        self.name_input.clear()

        if len(self.players) >= 4:
            self.start_btn.setEnabled(True)

    def remove_selected(self):
        row = self.list_widget.currentRow()
        if row >= 0:
            self.players.pop(row)
            self.list_widget.takeItem(row)

        if len(self.players) < 4:
            self.start_btn.setEnabled(False)
