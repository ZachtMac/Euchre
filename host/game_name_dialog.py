from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QPushButton

class GameNameDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("New Euchre Game")
        self.game_name = None

        layout = QVBoxLayout()
        self.setLayout(layout)

        layout.addWidget(QLabel("Enter a name for this game:"))

        self.name_field = QLineEdit()
        layout.addWidget(self.name_field)

        ok_button = QPushButton("Continue")
        ok_button.clicked.connect(self.accept_input)
        layout.addWidget(ok_button)

    def accept_input(self):
        text = self.name_field.text().strip()
        if text != "":
            self.game_name = text
            self.accept()
        else:
            self.name_field.setPlaceholderText("Please enter a valid name!")
