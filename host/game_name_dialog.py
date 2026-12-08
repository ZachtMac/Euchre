"""New game, step 1 of 2: name the game."""
from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator

from host.dialogs import BrandDialog, _styled_line_edit
from host.theme import ICON_TAG


class GameNameDialog(BrandDialog):
    def __init__(self, parent=None):
        super().__init__(parent, "Name this game", ICON_TAG, tone="red")
        self.game_name = None

        self.add_message("Step 1 of 2", "dlgNote")
        self.add_message("This name is used for the save file and shown at the top of the host screen.")
        self.name_field = _styled_line_edit("e.g. Friday Night Euchre")
        self.name_field.setMaxLength(60)
        # The name becomes the save file's name, so leave out characters Windows can't use there.
        self.name_field.setValidator(QRegularExpressionValidator(QRegularExpression(r'[^\\/:*?"<>|]*'), self))
        self.body.addWidget(self.name_field)

        self.add_button("Cancel", "ghost", accept=False)
        self.continue_btn = self.add_button("Continue  →", "primary", accept=False)
        self.continue_btn.clicked.disconnect()
        self.continue_btn.clicked.connect(self.accept_input)
        self.continue_btn.setEnabled(False)

        self.name_field.textChanged.connect(lambda t: self.continue_btn.setEnabled(bool(t.strip())))
        self.name_field.returnPressed.connect(self.accept_input)
        self.name_field.setFocus()

    def accept_input(self):
        text = self.name_field.text().strip()
        if text:
            self.game_name = text
            self.accept()
