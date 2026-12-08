from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QHeaderView, QGroupBox, QSpacerItem, QSizePolicy, QAbstractItemView, QMessageBox,
    QScrollArea, QFrame, QInputDialog, QDialog
)
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtCore import Qt, QTimer

import requests
import socket
import io
import qrcode


class HostGUI(QWidget):
    def __init__(self, game_state=None):
        super().__init__()

        self.game_state = game_state

        self.setWindowTitle("Euchre Host Console")
        self.setMinimumSize(900, 600)

        self.setStyleSheet("""
            QWidget {
                font-family: "Rubik", "Poppins", "Quicksand", -apple-system, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
                font-size: 15px;                         /* slightly larger base */
                color: #2b2b2b;
                background-color: #fff7f3; /* warm cream */
            }

            /* Buttons: chunky, strong accent */
            QPushButton {
                padding: 12px 16px;
                min-width: 140px;
                border-radius: 10px;
                background: #e53935;
                color: #ffffff;
                border: 1px solid rgba(0,0,0,0.08);
                font-weight: 800;                        /* heavier weight */
                font-size: 15px;
            }
            QPushButton:hover {
                background: #d32f2f;
            }

            /* Group boxes: thicker, darker borders so regions feel connected */
            QGroupBox {
                font-weight: 800;
                margin-top: 10px;
                padding: 10px;
                color: #2b2b2b;
                border: 2px solid rgba(43,43,43,0.10);   /* stronger border */
                border-radius: 10px;
                background: transparent;
            }

            /* Table: larger, bolder rows and clearer gridlines */
            QTableWidget {
                background: transparent;
                color: #2b2b2b;
                gridline-color: rgba(43,43,43,0.10);    /* stronger gridlines */
            }
            QTableWidget::item {
                color: #2b2b2b;
                font-weight: 700;                        /* bold rows */
                font-size: 15px;
            }
            QHeaderView::section {
                background: transparent;
                color: #2b2b2b;
                padding: 8px;
                font-weight: 800;                        /* bold headers */
                font-size: 15px;
            }
            QTableWidget::item:selected {
                background-color: #ffd6cc;   /* warm, obvious highlight */
                color: #2b2b2b;
                font-weight: 900;
            }
            QTableWidget::item:selected:!active {
                /* slightly different tint when the window is unfocused */
                background-color: #ffece8;
            }

            QLabel.leader {
                font-size: 18px;                         /* larger leader label */
                font-weight: 800;
                color: #2b2b2b;
            }

            /* Card (table) style: white rounded cards with darker, thicker warm border */
            QFrame[tableIndex] {
                background-color: #ffffff;
                border-radius: 14px;
                padding: 16px;                           /* increased breathing room */
                border: 2px solid #e0a899;               /* darker, stronger warm border */
            }

            /* Card inner label (teams) and counters: larger and heavier for cohesion */
            .cardLabel {
                background: transparent;
                color: #2b2b2b;
                font-size: 22px;                         /* increased size for table labels */
                font-weight: 900;
            }
            .cardCounter {
                background: transparent;
                color: #2b2b2b;
                font-size: 16px;                         /* larger counter text */
                font-weight: 900;
            }
        """)

        # latest_scores snapshot from last /scores fetch
        self.latest_scores = {}

        main_layout = QVBoxLayout(self)

        # Header
        header_layout = QHBoxLayout()
        title_label = QLabel("Euchre Host Console")
        # Bigger, bolder title
        title_font = QFont("Rubik", 28)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #2b2b2b; letter-spacing: 0.2px;")
        header_layout.addWidget(title_label)

        # keep the header flexible: title on left, leader expands to the right
        header_layout.addStretch()

        # Leader widget: horizontal layout (no vertical stacking)
        self.leader_widget = QWidget()
        lw_layout = QHBoxLayout(self.leader_widget)
        lw_layout.setContentsMargins(10, 6, 10, 6)
        lw_layout.setSpacing(12)

        # Small title ("Current Leader")
        self.leader_title_label = QLabel("Current Leader")
        title_font_small = QFont("Rubik", 11)
        title_font_small.setBold(True)
        self.leader_title_label.setFont(title_font_small)
        self.leader_title_label.setStyleSheet("color: #6b6b6b;")

        # Name label (crown + name)
        self.leader_name_label = QLabel("—")
        name_font = QFont("Rubik", 20)
        name_font.setBold(True)
        self.leader_name_label.setFont(name_font)
        self.leader_name_label.setStyleSheet("color: #e53935;")

        # Points label (smaller)
        self.leader_points_label = QLabel("— pts")
        pts_font = QFont("Rubik", 11)
        pts_font.setBold(True)
        self.leader_points_label.setFont(pts_font)
        self.leader_points_label.setStyleSheet("color: #2b2b2b;")

        # Add widgets to horizontal layout (left->right). Align the whole widget to right in header.
        lw_layout.addWidget(self.leader_title_label, 0, Qt.AlignVCenter)
        lw_layout.addWidget(self.leader_name_label, 0, Qt.AlignVCenter)
        lw_layout.addWidget(self.leader_points_label, 0, Qt.AlignVCenter)

        # Card-like background for the whole leader widget
        self.leader_widget.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #fff2ef, stop:1 #fff7f3);
                border-radius: 12px;
            }
        """)
        # Make it expand and align to the right
        self.leader_widget.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        header_layout.addWidget(self.leader_widget, 1, Qt.AlignRight)

        main_layout.addLayout(header_layout)

        # Body split: top area with columns
        body_layout = QHBoxLayout()
        main_layout.addLayout(body_layout, stretch=1)

        # Left column (leaderboard + game info + removed players)
        left_col = QVBoxLayout()

        # Leaderboard group
        leaderboard_group = QGroupBox("Leaderboard")
        leaderboard_layout = QVBoxLayout()
        leaderboard_group.setLayout(leaderboard_layout)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Player", "Score"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)   # new: single-selection
        # make leaderboard a little longer
        self.table.setMinimumHeight(300)
        leaderboard_layout.addWidget(self.table)
        left_col.addWidget(leaderboard_group)

        # Game info
        info_group = QGroupBox("Game Info")
        info_layout = QVBoxLayout()
        info_group.setLayout(info_layout)
        self.round_label = QLabel("Round: 0")
        self.table_counter_label = QLabel("Tables: 0")
        # Slightly larger, clearer info labels with chunky weight
        info_font = QFont("Rubik", 15)
        info_font.setBold(True)
        self.round_label.setFont(info_font)
        self.table_counter_label.setFont(info_font)
        self.round_label.setStyleSheet("color: #2b2b2b;")
        self.table_counter_label.setStyleSheet("color: #2b2b2b;")
        info_layout.addWidget(self.round_label)
        info_layout.addWidget(self.table_counter_label)
        self.admin_hint_label = QLabel("")
        admin_font = QFont("Rubik", 10)
        admin_font.setItalic(True)
        self.admin_hint_label.setFont(admin_font)
        self.admin_hint_label.setStyleSheet("color: #6b6b6b;")
        info_layout.addWidget(self.admin_hint_label)
        left_col.addWidget(info_group)

        # Removed players group (shows pending removals and archive)
        removed_group = QGroupBox("Added/Removed Players (pending additions or removals apply next round)")
        removed_layout = QVBoxLayout()
        removed_group.setLayout(removed_layout)

        # 3 columns: Player, Score, Status (Pending / Removed)
        self.removed_table = QTableWidget(0, 3)
        self.removed_table.setHorizontalHeaderLabels(["Player", "Score", "Status"])
        self.removed_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.removed_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.removed_table.setMinimumHeight(150)
        removed_layout.addWidget(self.removed_table)

        # small helper label
        helper = QLabel("Added/Removed players will remain visible here. Pending additions/removals take effect when you advance to the next round.")
        helper.setStyleSheet("color: #2b2b2b; font-size:12px;")
        removed_layout.addWidget(helper)

        left_col.addWidget(removed_group)

        body_layout.addLayout(left_col, stretch=1)

        # Right column (table layout) — use a scroll area + container to host table "cards"
        right_col = QVBoxLayout()
        table_group = QGroupBox("Current Table Layout")
        table_layout = QVBoxLayout()
        table_group.setLayout(table_layout)

        # Scroll area to host cards (so many tables still fits)
        self.table_scroll = QScrollArea()
        self.table_scroll.setWidgetResizable(True)
        self.table_container = QWidget()
        # slightly tighter margins/spacing but more card padding
        self.table_container_layout = QVBoxLayout(self.table_container)
        self.table_container_layout.setContentsMargins(8, 8, 8, 8)
        self.table_container_layout.setSpacing(12)
        self.table_scroll.setWidget(self.table_container)

        table_layout.addWidget(self.table_scroll)
        right_col.addWidget(table_group, stretch=1)

        # Sitting-out group (shows players not on any table this round)
        sitout_group = QGroupBox("Sitting Out This Round")
        sitout_layout = QVBoxLayout()
        sitout_group.setLayout(sitout_layout)

        # Use a simple 2-column table: Player | Score (keeps visual parity with leaderboard)
        self.sitout_table = QTableWidget(0, 2)
        self.sitout_table.setHorizontalHeaderLabels(["Player", "Score"])
        self.sitout_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.sitout_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.sitout_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.sitout_table.setMinimumHeight(100)
        sitout_layout.addWidget(self.sitout_table)

        # Add the sit-out group just under the table layout so it's visually colocated
        right_col.addWidget(sitout_group, stretch=0)

        body_layout.addLayout(right_col, stretch=2)

        # --- Controls moved to a full-width box below the body ---
        bottom_controls_group = QGroupBox("Controls")
        bottom_controls_layout = QHBoxLayout()
        bottom_controls_group.setLayout(bottom_controls_layout)

        # inner container to hold horizontal buttons
        inner_controls = QWidget()
        inner_layout = QHBoxLayout()                 # <-- horizontal layout
        inner_layout.setContentsMargins(0, 0, 0, 0)
        inner_layout.setSpacing(12)
        inner_controls.setLayout(inner_layout)
        inner_controls.setMaximumWidth(1100)         # allow wide horizontal layout

        # Controls (same buttons, now laid out horizontally)
        self.add_player_btn = QPushButton("Add Player")
        self.remove_player_btn = QPushButton("Remove Player")
        self.manual_score_btn = QPushButton("Manual Score Input")
        self.next_round_btn = QPushButton("Next Round")
        self.show_qr_btn = QPushButton("Show QR")   # new button

        for btn in (self.add_player_btn, self.remove_player_btn, self.manual_score_btn, self.next_round_btn, self.show_qr_btn):
            btn.setMinimumHeight(48)
            btn.setStyleSheet("font-weight:800; border-radius:10px; font-size:15px;")
            btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            inner_layout.addWidget(btn)

        # center the inner_controls widget inside the bottom_controls_layout
        bottom_controls_layout.addStretch(1)
        bottom_controls_layout.addWidget(inner_controls)
        bottom_controls_layout.addStretch(1)

        # add the bottom controls group to the main layout under the body
        main_layout.addWidget(bottom_controls_group)

        # Wire buttons
        self.add_player_btn.clicked.connect(self.on_add_player)
        self.remove_player_btn.clicked.connect(self.on_remove_player)
        self.manual_score_btn.clicked.connect(self.on_manual_score)
        self.next_round_btn.clicked.connect(self.on_next_round)
        self.show_qr_btn.clicked.connect(self.on_show_qr)   # connect new button

        # Auto update timer
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_scores)
        self.timer.start(2000)

        # Run an initial refresh immediately
        self.update_scores()
        # Show the connection QR automatically so phones can scan (port 5000 assumed)

    # ======= Placeholder button handlers =======
    def on_add_player(self):
        """
        Prompt for a new player's name, POST to /host/mark_add to queue the addition,
        and refresh UI to show pending additions from server state.
        """
        text, ok = QInputDialog.getText(self, "Add Player", "Enter new player's name:")
        if not ok or not text or not text.strip():
            return
        name = text.strip()
        try:
            r = requests.post("http://127.0.0.1:5000/host/mark_add", json={"player": name}, timeout=5)
            if not r.ok:
                try:
                    err = r.json().get("error", r.text)
                except Exception:
                    err = r.text or f"HTTP {r.status_code}"
                self.show_table_message(f"Failed to queue add {name}: {err}")
                return
            js = r.json() if r.text else {}
            if js.get("success"):
                self.show_table_message(f"Queued {name} to be added next round.")
                self.update_scores()
            else:
                self.show_table_message(f"Could not add {name}: {js.get('error', 'unknown')}")
        except Exception:
            self.show_table_message("Network error while requesting add.")

    def on_manual_score(self):
        """
        Let the host apply an integer delta (positive or negative) to the selected player's total.
        - Requires a selected player in the leaderboard.
        - Prompts for a signed integer delta (can be negative).
        - Confirms the change showing old -> new (clamped to >= 0).
        - Calls POST /host/adjust_score {player, delta}.
        """
        player = None
        sel = self.table.selectedItems()
        if sel:
            player = sel[0].text()
        if not player:
            self.show_table_message("Select a player in the leaderboard to change their score.")
            return

        # strip annotation if present
        if " (removed pending)" in player:
            player = player.replace(" (removed pending)", "")

        try:
            old_score = int(self.latest_scores.get(player, 0))
        except Exception:
            old_score = 0

        # Pause periodic refresh while dialogs are shown
        timer_was_active = False
        try:
            if hasattr(self, "timer") and self.timer.isActive():
                timer_was_active = True
                self.timer.stop()
        except Exception:
            timer_was_active = False

        try:
            # Ask for signed integer input (allow large range)
            delta, ok = QInputDialog.getInt(
                self,
                "Manual Score Adjustment",
                f"Enter points to ADD or SUBTRACT for '{player}' (use negative to subtract):",
                0,              # default
                -1000000,       # min
                1000000,        # max
                1
            )
            if not ok:
                return

            new_score = max(0, old_score + int(delta))

            # Confirm
            dlg = QMessageBox(self)
            dlg.setIcon(QMessageBox.Question)
            dlg.setWindowTitle("Confirm score adjustment")
            dlg.setText(f"Are you sure you want to change '{player}' from {old_score} to {new_score} (delta {delta})?")
            dlg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            dlg.setDefaultButton(QMessageBox.No)
            res = dlg.exec()

            if res != QMessageBox.Yes:
                return

            # Call server endpoint to apply delta
            try:
                r = requests.post(
                    "http://127.0.0.1:5000/host/adjust_score",
                    json={"player": player, "delta": int(delta)},
                    timeout=5
                )
                if not r.ok:
                    try:
                        err = r.json().get("error", r.text)
                    except Exception:
                        err = r.text or f"HTTP {r.status_code}"
                    self.show_table_message(f"Failed to adjust {player}: {err}")
                    return

                js = r.json() if r.text else {}
                if js.get("success"):
                    self.show_table_message(f"Updated {player}: {old_score} -> {js.get('score')}.")
                    self.update_scores()
                else:
                    self.show_table_message(f"Could not update {player}: {js.get('error', 'unknown')}")
            except Exception:
                self.show_table_message("Network error while updating score.")
        finally:
            # Restart timer
            try:
                if timer_was_active and hasattr(self, "timer"):
                    self.timer.start(2000)
            except Exception:
                pass


    def on_remove_player(self):
        player = None
        sel = self.table.selectedItems()
        if sel:
            player = sel[0].text()
        if not player:
            self.show_table_message("Select a player in the leaderboard to mark for removal.")
            return

        # strip annotation if present
        if " (removed pending)" in player:
            player = player.replace(" (removed pending)", "")

        # Pause periodic refresh while user confirms
        timer_was_active = False
        try:
            if hasattr(self, "timer") and self.timer.isActive():
                timer_was_active = True
                self.timer.stop()
        except Exception:
            timer_was_active = False

        try:
            # Confirmation dialog
            dlg = QMessageBox(self)
            dlg.setIcon(QMessageBox.Question)
            dlg.setWindowTitle("Confirm removal")
            dlg.setText(f"Mark '{player}' for removal? This will take effect after the current round.")
            dlg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
            dlg.setDefaultButton(QMessageBox.No)
            res = dlg.exec()

            if res != QMessageBox.Yes:
                # cancelled by user
                return

            # Proceed with server call
            try:
                r = requests.post("http://127.0.0.1:5000/host/mark_remove", json={"player": player}, timeout=5)
                if not r.ok:
                    try:
                        err = r.json().get("error", r.text)
                    except Exception:
                        err = r.text or f"HTTP {r.status_code}"
                    self.show_table_message(f"Failed to mark {player}: {err}")
                    return
                js = r.json() if r.text else {}
                if js.get("success"):
                    self.show_table_message(f"Marked {player} for removal (will apply next round).")
                    # refresh UI to pick up pending_removals from server state
                    self.update_scores()
                else:
                    self.show_table_message(f"Could not mark {player}: {js.get('error', 'unknown')}")
            except Exception:
                self.show_table_message("Network error while requesting removal.")
        finally:
            # Always restart timer if it was running before
            try:
                if timer_was_active and hasattr(self, "timer"):
                    self.timer.start(2000)
            except Exception:
                pass


    # ======= Next round action =======
    def on_next_round(self):
        """Ask the server to finalize the round and create the next round, with a missing-submissions guard.
        After successful advancement, apply pending removals locally (move them into the removed archive)."""
        try:
            r = requests.post("http://127.0.0.1:5000/host/next_round", json={}, timeout=5)
            if not r.ok:
                self.show_table_message("Failed to start next round")
                return
            data = r.json()
            if not data.get("success"):
                missing = data.get("missing", [])
                if missing:
                    # Ask host whether to force advance
                    msg = QMessageBox(self)
                    msg.setIcon(QMessageBox.Warning)
                    msg.setWindowTitle("Missing Submissions")
                    msg.setText("Not all players submitted scores for the current round.")
                    msg.setInformativeText("Missing: " + ", ".join(missing))
                    msg.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
                    msg.setDefaultButton(QMessageBox.No)
                    res = msg.exec()
                    if res == QMessageBox.Yes:
                        # Force advance
                        try:
                            r2 = requests.post("http://127.0.0.1:5000/host/next_round", json={"force": True}, timeout=5)
                            if r2.ok and r2.json().get("success"):
                                # apply pending removals now that round advanced
                                self._apply_pending_removals_after_round()
                                self.update_scores()
                                return
                            else:
                                self.show_table_message("Failed to force next round")
                                return
                        except Exception:
                            self.show_table_message("Waiting for server to start next round")
                            return
                    else:
                        # do nothing; host cancelled
                        return
                else:
                    # generic server-side error
                    self.show_table_message("Server rejected next round request")
                    return

            # success path: apply pending removals (they take effect now)
            self._apply_pending_removals_after_round()
            self.update_scores()
        except Exception:
            self.show_table_message("Waiting for server to start next round")

    def _apply_pending_removals_after_round(self):
        """
        Move pending_removals into removed_archive (effect applied).
        NOTE: this is a UI-side application: if you want these removals
        to be reflected in the server-side GameState, you should extend
        the server with a remove-player endpoint and call it here before/after advancing.
        """
        if not self.pending_removals:
            return
        for name, score in list(self.pending_removals.items()):
            self.removed_archive[name] = score
            # remove from pending set
            del self.pending_removals[name]
        self.update_removed_table()
        self.show_table_message("Pending removals applied (moved to archive).")

    # ======= Helpers for table cards =======
    def clear_table_cards(self):
        # remove all widgets from container layout
        while self.table_container_layout.count():
            item = self.table_container_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

    def show_table_message(self, text):
        self.clear_table_cards()
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet("color:#2b2b2b; font-weight:800; font-size:15px;")
        self.table_container_layout.addWidget(lbl)

    # ======= Removed table UI update =======
    def update_removed_table(self):
        """Populate the removed_table with pending and archived removals."""
        self.removed_table.setRowCount(0)
        # Build a combined list: pending items first, then archived
        rows = []
        for name, score in self.pending_removals.items():
            rows.append((name, score, "Pending"))
        for name, score in self.removed_archive.items():
            rows.append((name, score, "Removed"))

        for name, score, status in rows:
            row = self.removed_table.rowCount()
            self.removed_table.insertRow(row)
            self.removed_table.setItem(row, 0, QTableWidgetItem(name))
            self.removed_table.setItem(row, 1, QTableWidgetItem(str(score)))
            self.removed_table.setItem(row, 2, QTableWidgetItem(status))

    # ======= Update UI from server =======
    def update_scores(self):
        try:
            # preserve current selection (if any) so we can restore it after rebuilding table
            sel = self.table.selectedItems()
            selected_name = None
            if sel:
                selected_name = sel[0].text()
                # strip annotation if present
                if " (removed pending)" in selected_name:
                    selected_name = selected_name.replace(" (removed pending)", "")

            # Fetch full state so we can read pending/removed lists
            sresp = requests.get("http://127.0.0.1:5000/state", timeout=2)
            if not sresp.ok:
                self.leader_title_label.setText("Current Leader")
                self.leader_name_label.setText("Server Error")
                self.leader_points_label.setText("—")
                return
            state = sresp.json() or {}

            # players mapping: name -> {score: X, sit_outs: Y}
            players_map = state.get("players", {}) or {}
            # snapshot latest scores as simple mapping name -> numeric score
            latest = {}
            for name, pdata in players_map.items():
                try:
                    latest[name] = int(pdata.get("score", 0)) if isinstance(pdata, dict) else int(pdata)
                except Exception:
                    try:
                        latest[name] = int(pdata)
                    except Exception:
                        latest[name] = 0
            self.latest_scores = latest

            # list/dict of removals from server
            pending = state.get("pending_removals", []) or []
            removed_players = state.get("removed_players", {}) or {}

            # Populate the leaderboard table (sorted by score desc)
            self.table.setRowCount(0)
            leader = None
            high_score = -999999

            # sort items by numeric score descending
            try:
                items = sorted(self.latest_scores.items(), key=lambda kv: kv[1], reverse=True)
            except Exception:
                items = list(self.latest_scores.items())

            # track row index to re-select if needed
            restore_row = None
            for player, score in items:
                row = self.table.rowCount()
                self.table.insertRow(row)
                player_display = player
                if player in pending:
                    player_display = f"{player} (removed pending)"
                player_item = QTableWidgetItem(player_display)
                score_item = QTableWidgetItem(str(score))
                self.table.setItem(row, 0, player_item)
                self.table.setItem(row, 1, score_item)
                if isinstance(score, (int, float)) and score > high_score:
                    leader = player
                    high_score = score

                # check whether this row matches previously-selected name (match case-insensitive)
                if selected_name and player.strip().lower() == selected_name.strip().lower():
                    restore_row = row

            # restore selection if we found it
            try:
                self.table.clearSelection()
                if restore_row is not None:
                    self.table.selectRow(restore_row)
            except Exception:
                pass

            # Build a richer leader display: "Current Leader" (small), crown + name, and points
            if leader:
                # Show crown + name and points horizontally
                try:
                    self.leader_title_label.setText("Current Leader")
                    self.leader_name_label.setText(f"👑 {leader}")
                    self.leader_points_label.setText(f"{int(high_score)} pts")
                except Exception:
                    # fallback to plain text if anything fails
                    self.leader_name_label.setText(leader or "—")
                    self.leader_points_label.setText(f"{int(high_score) if leader else '—'} pts")
            else:
                # empty / neutral state
                self.leader_title_label.setText("Current Leader")
                self.leader_name_label.setText("—")
                self.leader_points_label.setText("— pts")

            # Fetch current round (tables/submission status)
            cr = requests.get("http://127.0.0.1:5000/host/current_round", timeout=2)
            if not cr.ok:
                self.show_table_message("Could not fetch round data")
                return
            j = cr.json()
            round_num = j.get("round", 0)
            tables = j.get("tables", []) or []
            tables_submitted = j.get("tables_submitted", []) or []
            submissions = j.get("current_round_submissions", {}) or {}

            self.round_label.setText(f"Round: {round_num}")
            self.table_counter_label.setText(f"Tables: {len(tables)}")

            try:
                ip = self._get_local_ip()
                if ip and not ip.startswith("127."):
                    self.admin_hint_label.setText(f"Tip: add '/admin' to the end of the local URL: http://{ip}:5000/admin")
                else:
                    # fallback message that still instructs the host
                    self.admin_hint_label.setText("Tip: add '/admin' to the end of the local URL (e.g. http://<HOST>:5000/admin)")
            except Exception:
                # non-blocking: leave the label as-is on error
                pass

            # Build native cards for each table (existing UI logic)
            self.clear_table_cards()
            if tables:
                submitted_norm = {k.strip().lower(): True for k in submissions.keys()}

                for idx, table in enumerate(tables, start=1):
                    players_on_table = []
                    for team in table:
                        if isinstance(team, (list, tuple)) and len(team) >= 2:
                            players_on_table.extend([team[0], team[1]])
                    teams_text = "  |  ".join([f"{team[0]} & {team[1]}" for team in table if len(team) >= 2])
                    submitted_flag = False
                    if idx - 1 < len(tables_submitted):
                        submitted_flag = bool(tables_submitted[idx - 1])

                    card = QFrame()
                    card.setFrameShape(QFrame.StyledPanel)
                    card.setFrameShadow(QFrame.Raised)
                    card.setProperty("tableIndex", idx)

                    c_layout = QHBoxLayout(card)
                    c_layout.setContentsMargins(18, 12, 18, 12)
                    c_layout.setSpacing(18)

                    label = QLabel(f"<b>Table {idx}:</b> {teams_text}")
                    label.setTextFormat(Qt.TextFormat.RichText)
                    label.setWordWrap(True)
                    label.setProperty("class", "cardLabel")
                    label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
                    c_layout.addWidget(label, 1)

                    submitted_count = 0
                    for p in players_on_table:
                        if isinstance(p, str) and p.strip().lower() in submitted_norm:
                            submitted_count += 1
                    total_on_table = len(players_on_table)
                    counter = QLabel(f"{submitted_count}/{total_on_table}")
                    counter.setProperty("class", "cardCounter")
                    counter.setAlignment(Qt.AlignCenter)
                    counter.setFixedWidth(72)
                    c_layout.addWidget(counter)

                    if submitted_flag:
                        tick = QLabel("✅")
                        tick.setStyleSheet("font-size:24px; color: #e53935;")
                        c_layout.addWidget(tick)

                    self.table_container_layout.addWidget(card)

                self.table_container_layout.addStretch(1)
            else:
                self.show_table_message("No tables yet for current round")

            # ----------------------------
            # Populate Sitting-Out table
            # ----------------------------
            try:
                # collect all players who appear at any table this round
                players_on_table_total = set()
                for table in tables:
                    for team in table:
                        if isinstance(team, (list, tuple)) and len(team) >= 2:
                            players_on_table_total.add(team[0])
                            players_on_table_total.add(team[1])

                # determine sitting-out players as everyone in latest_scores not on a table
                all_players_set = set(self.latest_scores.keys())
                sitting_out = sorted(list(all_players_set - players_on_table_total), key=lambda n: n.lower())

                # populate the sitout table
                if hasattr(self, "sitout_table"):
                    self.sitout_table.setRowCount(0)
                    if sitting_out:
                        for name in sitting_out:
                            row = self.sitout_table.rowCount()
                            self.sitout_table.insertRow(row)
                            self.sitout_table.setItem(row, 0, QTableWidgetItem(name))
                            self.sitout_table.setItem(row, 1, QTableWidgetItem(str(self.latest_scores.get(name, 0))))
                    else:
                        # show a single empty-friendly row
                        self.sitout_table.setRowCount(1)
                        self.sitout_table.setItem(0, 0, QTableWidgetItem("None"))
                        self.sitout_table.setItem(0, 1, QTableWidgetItem("0"))
            except Exception:
                # if anything fails, leave the sitout table as-is
                pass

            # Update removed/added players table using server-side data
            self.removed_table.setRowCount(0)
            # pending additions first
            for name in (state.get("pending_additions", []) or []):
                score = self.latest_scores.get(name, 0)
                row = self.removed_table.rowCount()
                self.removed_table.insertRow(row)
                self.removed_table.setItem(row, 0, QTableWidgetItem(name))
                self.removed_table.setItem(row, 1, QTableWidgetItem(str(score)))
                self.removed_table.setItem(row, 2, QTableWidgetItem("Pending Add"))
            # pending removals
            for name in pending:
                score = self.latest_scores.get(name, 0)
                row = self.removed_table.rowCount()
                self.removed_table.insertRow(row)
                self.removed_table.setItem(row, 0, QTableWidgetItem(name))
                self.removed_table.setItem(row, 1, QTableWidgetItem(str(score)))
                self.removed_table.setItem(row, 2, QTableWidgetItem("Pending Remove"))
            # archived added players
            if isinstance(added_players := state.get("added_players", {}), dict):
                for name, score in added_players.items():
                    row = self.removed_table.rowCount()
                    self.removed_table.insertRow(row)
                    self.removed_table.setItem(row, 0, QTableWidgetItem(name))
                    self.removed_table.setItem(row, 1, QTableWidgetItem(str(score)))
                    self.removed_table.setItem(row, 2, QTableWidgetItem("Added"))
            # archived removed players
            if isinstance(removed_players, dict):
                for name, score in removed_players.items():
                    row = self.removed_table.rowCount()
                    self.removed_table.insertRow(row)
                    self.removed_table.setItem(row, 0, QTableWidgetItem(name))
                    self.removed_table.setItem(row, 1, QTableWidgetItem(str(score)))
                    self.removed_table.setItem(row, 2, QTableWidgetItem("Removed"))

        except Exception:
            # keep prior content but show server unreachable
            self.leader_title_label.setText("Current Leader")
            self.leader_name_label.setText("Server Unreachable")
            self.leader_points_label.setText("—")

    def _get_local_ip(self) -> str:
        """
        Best-effort: determine the host's LAN IP address by opening a UDP socket
        to an external address (doesn't actually send traffic). Falls back to 127.0.0.1.
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            # this address doesn't need to be reachable; it's used to pick the right interface
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        except Exception:
            ip = "127.0.0.1"
        finally:
            s.close()
        return ip

    def show_connection_qr(self, port: int = 5000, path: str = "/"):
        """
        Generate a QR for http://<local_ip>:<port><path> and show it in a non-blocking popup.
        If image generation fails, fallback to copying the URL to clipboard and showing a message.
        The dialog is shown modelessly so the main GUI stays interactive.
        """
        local_ip = self._get_local_ip()
        url = f"http://{local_ip}:{int(port)}{path}"

        try:
            # Try to generate QR (PIL required)
            qr_img = qrcode.make(url)

            # convert PIL image to PNG bytes
            buf = io.BytesIO()
            qr_img.save(buf, format="PNG")
            png_data = buf.getvalue()

            # load into QPixmap
            pix = QPixmap()
            pix.loadFromData(png_data)

            # Build a modeless dialog so it doesn't block the main window
            dlg = QDialog(self)
            dlg.setWindowTitle("Scan to Connect")
            dlg.setMinimumSize(340, 380)
            dlg.setWindowModality(Qt.NonModal)            # non-modal
            dlg.setWindowFlag(Qt.Tool, True)              # make it a tool window (less intrusive)
            dlg.setAttribute(Qt.WA_ShowWithoutActivating) # try not to steal focus

            v = QVBoxLayout(dlg)
            lbl = QLabel()
            lbl.setPixmap(pix.scaled(300, 300, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            lbl.setAlignment(Qt.AlignCenter)
            v.addWidget(lbl)

            # show URL text under the QR so users can type if scanning fails
            url_lbl = QLabel(url)
            url_lbl.setWordWrap(True)
            url_lbl.setAlignment(Qt.AlignCenter)
            url_lbl.setStyleSheet("font-weight:700; color:#2b2b2b;")
            v.addWidget(url_lbl)

            # keep a reference to avoid GC and allow re-showing if user opens again
            try:
                # close previous dialog if still open
                if getattr(self, "_qr_dialog", None) and self._qr_dialog.isVisible():
                    self._qr_dialog.close()
            except Exception:
                pass
            self._qr_dialog = dlg

            # show modelessly (does not block) and do NOT call exec()
            dlg.show()
            return
        except Exception as e:
            # QR generation failed (likely missing Pillow). Provide a helpful fallback.
            print("[HostGUI] QR generation failed:", repr(e))
            # copy URL to clipboard for easy paste on phone
            try:
                QApplication.clipboard().setText(url)
            except Exception:
                pass

            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Information)
            msg.setWindowTitle("QR unavailable — URL copied")
            msg.setText("Could not generate a QR image (Pillow not installed).")
            msg.setInformativeText(f"The connection URL has been copied to the clipboard:\n\n{url}\n\nPaste it into your phone's browser.")
            msg.setStandardButtons(QMessageBox.Ok)
            msg.exec()
            return

    def on_show_qr(self):
        """Handler for the Show QR button — prints detected IP, warns if localhost, and opens the QR dialog."""
        try:
            ip = self._get_local_ip()
            print(f"[HostGUI] detected local IP: {ip}")   # visible in terminal where you run the GUI
            # If we only detect localhost, warn the user
            if ip.startswith("127.") or ip == "0.0.0.0":
                msg = QMessageBox(self)
                msg.setIcon(QMessageBox.Warning)
                msg.setWindowTitle("Warning: Local IP not detected")
                msg.setText("Could not determine a LAN IP (detected 127.0.0.1). Phones on the network won't be able to reach this host.")
                msg.setInformativeText("Check your network or firewall, or run the server on a machine with an active LAN IP.")
                msg.setStandardButtons(QMessageBox.Ok)
                msg.exec()
                # still show QR for local testing, but user is warned
            # show the QR; use port 5000 by default (adjust if your server uses another port)
            self.show_connection_qr(port=5000, path="/")
        except Exception as e:
            print("[HostGUI] show QR failed:", e)
            self.show_table_message("Failed to generate QR (check qrcode/Pillow installed).")


if __name__ == "__main__":
    app = QApplication([])
    gui = HostGUI()
    gui.show()
    app.exec()