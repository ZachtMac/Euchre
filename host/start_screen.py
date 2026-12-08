from PySide6.QtWidgets import QWidget, QPushButton, QVBoxLayout, QLabel

class StartScreen(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Euchre App")
        layout = QVBoxLayout()
        self.setLayout(layout)

        title = QLabel("Euchre Game Manager")
        title.setStyleSheet("font-size: 26px; font-weight: bold;")
        layout.addWidget(title)

        self.new_game_btn = QPushButton("Start New Game")
        self.load_game_btn = QPushButton("Load Existing Game")

        layout.addWidget(self.new_game_btn)
        layout.addWidget(self.load_game_btn)
        layout.addStretch()
