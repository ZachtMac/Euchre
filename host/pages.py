"""
Players, History and Saves pages for the host console, opened from the left rail.
Each page gets the latest /state and /host/current_round payloads through render().
"""
import json
import os
import re
from datetime import datetime

import requests
from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from host import dialogs
from host.theme import ICON_ALERT, ICON_FOLDER_OPEN, ICON_SAVES, FlowLayout, svg_pixmap

SERVER = "http://127.0.0.1:5000"
from server.paths import DATA_DIR      # same folder the server saves to
NOT_SAVES = {"state.json"}              # files in data/ that are not saved games

PAGES_QSS = """
#pageBand { background: #FFFFFF; border-bottom: 1px solid #EFE7E3; }
#pageTitle { color: #1C1917; font-size: 26px; font-weight: 700; }
#pageSub { color: #57534E; font-size: 14px; }
#searchBox { background: #FFFFFF; color: #1C1917; border: 1px solid #E7DEDA; border-radius: 10px;
             padding: 0 12px; min-height: 40px; font-size: 14px; }
#searchBox:focus { border: 2px solid #D7372F; padding: 0 11px; }
#roundChip { background: #EFE7E3; color: #57534E; border: 0; border-radius: 8px; min-width: 34px;
             min-height: 30px; padding: 0 8px; font-size: 13px; font-weight: 700; }
#roundChip:hover { background: #E7DEDA; }
#roundChip:checked { background: #D7372F; color: #FFFFFF; }
#roundChip[live="true"] { border: 2px solid #D7372F; }
#card QTableWidget::item:selected { background: #FDE8E6; color: #1C1917; }
#saveList { background: transparent; border: 0; outline: 0; }
#saveList::item { border-radius: 10px; margin: 2px 0; }
#saveList::item:hover { background: #FBF3F1; }
#saveList::item:selected { background: #FDE8E6; }
#saveName { color: #1C1917; font-size: 15px; font-weight: 700; background: transparent; }
#saveMeta { color: #57534E; font-size: 13px; background: transparent; }
#openPill { background: #DCFCE7; color: #166534; border-radius: 6px; padding: 3px 8px; font-size: 12px; font-weight: 600; }
"""

STATUS_COLOURS = {
    "Playing": "#15803D",
    "Sitting out": "#B45309",
    "Pending add": "#92400E",
    "Pending removal": "#C62D25",
    "Removed": "#A8A29E",
}


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _label(text="", name="", wrap=False):
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    lbl.setWordWrap(wrap)
    return lbl


def _button(text, variant):
    b = QPushButton(text)
    b.setProperty("variant", variant)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()


def _norm(name):
    return str(name or "").strip().lower()


def sanitize_game_name(name):
    """Same rule the server uses for its save file names (server/routes.py)."""
    base = re.sub(r"\s+", "-", (name or "").strip().lower())
    base = re.sub(r"[^a-z0-9\-_]", "", base)
    base = re.sub(r"-{2,}", "-", base).strip("-")
    return base or "unnamed"


class SortItem(QTableWidgetItem):
    """Table item that sorts by a hidden key (numbers sort as numbers)."""

    def __init__(self, text, key=None):
        super().__init__(text)
        self.setData(Qt.UserRole, text.lower() if key is None else key)

    def __lt__(self, other):
        a, b = self.data(Qt.UserRole), other.data(Qt.UserRole)
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


def _page_band(title, subtitle_name="pageSub"):
    band = QFrame()
    band.setObjectName("pageBand")
    lay = QVBoxLayout(band)
    lay.setContentsMargins(28, 22, 28, 20)
    lay.setSpacing(12)
    row = QHBoxLayout()
    row.setSpacing(12)
    col = QVBoxLayout()
    col.setSpacing(4)
    col.addWidget(_label(title, "pageTitle"))
    sub = _label("", subtitle_name, wrap=True)
    col.addWidget(sub)
    row.addLayout(col, 1)
    lay.addLayout(row)
    return band, lay, row, sub


def _card(title):
    card = QFrame()
    card.setObjectName("card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(18, 14, 18, 14)
    lay.setSpacing(8)
    head = QHBoxLayout()
    title_lbl = _label(title, "cardTitle")
    head.addWidget(title_lbl)
    head.addStretch(1)
    lay.addLayout(head)
    return card, lay, head, title_lbl


def _table(headers):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setShowGrid(False)
    t.verticalHeader().setVisible(False)
    t.verticalHeader().setDefaultSectionSize(44)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    t.horizontalHeader().setHighlightSections(False)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    return t


def _scores_by_round(state):
    out = {}
    for entry in state.get("score_history") or []:
        try:
            out[int(entry.get("round", 0))] = {k: int(v) for k, v in (entry.get("scores") or {}).items()}
        except Exception:
            continue
    return out


# ---------------------------------------------------------------------------
# Players
# ---------------------------------------------------------------------------
class PlayersPage(QWidget):
    HEADERS = ["RANK", "PLAYER", "STATUS", "SCORE", "ROUNDS", "AVG", "BEST", "10s", "0s", "SAT OUT"]

    def __init__(self, gui):
        super().__init__()
        self.gui = gui
        self._syncing = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        band, _, row, self.sub = _page_band("Players")
        self.search = QLineEdit()
        self.search.setObjectName("searchBox")
        self.search.setPlaceholderText("Search players")
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(240)
        self.search.textChanged.connect(self._apply_filter)
        row.addWidget(self.search, 0, Qt.AlignVCenter)
        add = _button("+ Add player", "ghost")
        add.clicked.connect(gui.on_add_player)
        row.addWidget(add, 0, Qt.AlignVCenter)
        outer.addWidget(band)

        body = QVBoxLayout()
        body.setContentsMargins(28, 22, 28, 18)
        card, c_lay, head, _ = _card("Everyone in this game")
        head.addWidget(_label("Click a column to sort · select a player to adjust or remove them", "cardNote"))
        self.table = _table(self.HEADERS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setSortingEnabled(True)
        self.table.sortByColumn(3, Qt.DescendingOrder)
        self.table.itemSelectionChanged.connect(self._on_selection)
        c_lay.addWidget(self.table, 1)
        self.empty = _label("No players yet.", "emptyNote")
        self.empty.hide()
        c_lay.addWidget(self.empty)
        body.addWidget(card, 1)
        outer.addLayout(body, 1)

    def update_page(self, state, current):
        players = state.get("players", {}) or {}
        scores = {n: int((p or {}).get("score", 0)) if isinstance(p, dict) else int(p or 0) for n, p in players.items()}
        sat = {n: int((p or {}).get("sit_outs", 0)) if isinstance(p, dict) else 0 for n, p in players.items()}
        tables = current.get("tables", []) or []
        table_of = {}
        for i, table in enumerate(tables, 1):
            for team in table:
                for p in team if isinstance(team, (list, tuple)) else []:
                    table_of[_norm(p)] = i
        pending_rm = {_norm(n) for n in state.get("pending_removals", []) or []}

        history = {}
        for rnd_scores in _scores_by_round(state).values():
            for n, v in rnd_scores.items():
                history.setdefault(n, []).append(v)

        ordered = sorted(scores.values(), reverse=True)
        rows = []
        for name, score in scores.items():
            if _norm(name) in pending_rm:
                status = "Pending removal"
            elif _norm(name) in table_of:
                status = "Playing"
            else:
                status = "Sitting out"
            detail = f" · Table {table_of[_norm(name)]}" if status == "Playing" else ""
            rows.append((1 + ordered.index(score), name, status, detail, score, history.get(name, []), sat.get(name, 0)))
        for name in state.get("pending_additions", []) or []:
            if name not in scores:
                rows.append((None, name, "Pending add", "", None, [], 0))
        removed = state.get("removed_players", {}) or {}
        for name, score in (removed.items() if isinstance(removed, dict) else []):
            rows.append((None, name, "Removed", "", int(score), history.get(name, []), 0))

        counts = {s: sum(1 for r in rows if r[2] == s) for s in STATUS_COLOURS}
        bits = [f"{counts['Playing']} playing", f"{counts['Sitting out']} sitting out"]
        pend = counts["Pending add"] + counts["Pending removal"]
        if pend:
            bits.append(f"{pend} pending")
        if counts["Removed"]:
            bits.append(f"{counts['Removed']} removed")
        self.sub.setText(" · ".join(bits))

        t = self.table
        self._syncing = True
        scroll = t.verticalScrollBar().value()
        t.setSortingEnabled(False)
        t.setRowCount(0)
        for rank, name, status, detail, score, pts, sat_outs in rows:
            i = t.rowCount()
            t.insertRow(i)
            inactive = status in ("Removed", "Pending add")
            avg = sum(pts) / len(pts) if pts else None
            cells = [
                SortItem("—" if rank is None else str(rank), 10 ** 6 if rank is None else rank),
                SortItem(name),
                SortItem(status + detail, list(STATUS_COLOURS).index(status)),
                SortItem("—" if score is None else str(score), -1 if score is None else score),
                SortItem(str(len(pts)), len(pts)),
                SortItem("—" if avg is None else f"{avg:.1f}", -1 if avg is None else avg),
                SortItem(str(max(pts)) if pts else "—", max(pts) if pts else -1),
                SortItem(str(sum(1 for v in pts if v >= 10)), sum(1 for v in pts if v >= 10)),
                SortItem(str(sum(1 for v in pts if v == 0)), sum(1 for v in pts if v == 0)),
                SortItem(str(sat_outs), sat_outs),
            ]
            for col, item in enumerate(cells):
                f = item.font()
                f.setPixelSize(14)
                f.setWeight(QFont.Bold if col in (1, 3) else QFont.Medium)
                item.setFont(f)
                if col == 2:
                    item.setForeground(QColor(STATUS_COLOURS[status]))
                elif inactive:
                    item.setForeground(QColor("#A8A29E"))
                if col >= 3:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                item.setData(Qt.UserRole + 1, name if not inactive else None)
                t.setItem(i, col, item)
        t.setSortingEnabled(True)
        self._apply_filter()
        self.sync_selection()
        t.verticalScrollBar().setValue(scroll)
        self._syncing = False
        t.setVisible(bool(rows))
        self.empty.setVisible(not rows)

    def _apply_filter(self):
        q = _norm(self.search.text())
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 1)
            self.table.setRowHidden(r, bool(q) and (item is None or q not in item.text().lower()))

    def sync_selection(self):
        """Highlight the player selected in the leaderboard."""
        was = self._syncing
        self._syncing = True
        self.table.clearSelection()
        target = self.gui.selected_player
        if target:
            for r in range(self.table.rowCount()):
                item = self.table.item(r, 1)
                if item is not None and item.data(Qt.UserRole + 1) == target:
                    self.table.selectRow(r)
                    break
        self._syncing = was

    def _on_selection(self):
        if self._syncing:
            return
        items = self.table.selectedItems()
        name = items[0].data(Qt.UserRole + 1) if items else None
        if name is None and items:
            self.gui.notify("Only players still in the game can be adjusted or removed.")
        self.gui.set_selected(name)


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------
class HistoryPage(QWidget):
    def __init__(self, gui):
        super().__init__()
        self.gui = gui
        self.chosen = None          # round the host picked; None = follow the latest round
        self._chip_sig = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        band, b_lay, _, self.sub = _page_band("Round history")
        self.chips_host = QWidget()
        self.chips = FlowLayout(self.chips_host, spacing=6)
        b_lay.addWidget(self.chips_host)
        outer.addWidget(band)

        body = QVBoxLayout()
        body.setContentsMargins(28, 22, 28, 18)
        card, c_lay, head, self.card_title = _card("Round")
        self.card_note = _label("", "cardNote")
        head.addWidget(self.card_note)
        self.table = _table(["TABLE", "TEAM 1", "POINTS", "TEAM 2", "POINTS"])
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setFocusPolicy(Qt.NoFocus)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(1, QHeaderView.Stretch)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.Stretch)
        hh.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        c_lay.addWidget(self.table, 1)
        self.highlights = _label("", "cardNote", wrap=True)
        self.highlights.setTextFormat(Qt.RichText)
        c_lay.addWidget(self.highlights)
        self.empty = _label("No rounds played yet. Rounds show up here once the game starts.", "emptyNote", wrap=True)
        c_lay.addWidget(self.empty)
        body.addWidget(card, 1)
        outer.addLayout(body, 1)
        self._state, self._current = {}, {}

    def update_page(self, state, current):
        self._state, self._current = state, current
        rounds = state.get("round_history") or []
        live_round = int(current.get("round", state.get("round", 0)) or 0)
        scored = _scores_by_round(state)
        n = len(rounds)
        # every round before the live one is finished, whether or not its points were recorded
        live = live_round if live_round and live_round not in scored and live_round <= n else None
        done = n - (1 if live else 0)
        unrecorded = sum(1 for r in range(1, n + 1) if r != live and r not in scored)
        sub = "No rounds yet" if not n else f"{done} round{'s' if done != 1 else ''} finished"
        if live:
            sub += f" · round {live} in progress"
        if unrecorded:
            sub += (f" · points weren't saved for {unrecorded} older round{'s' if unrecorded != 1 else ''}"
                    " (only the teams were)")
        self.sub.setText(sub)
        if self.chosen is not None and self.chosen > n:
            self.chosen = None
        shown = self.chosen or n

        sig = (n, shown, live_round)
        if sig != self._chip_sig:
            self._chip_sig = sig
            _clear(self.chips)
            for r in range(1, n + 1):
                chip = QPushButton(str(r))
                chip.setObjectName("roundChip")
                chip.setCheckable(True)
                chip.setChecked(r == shown)
                chip.setProperty("live", r == live)
                chip.setCursor(Qt.PointingHandCursor)
                chip.setToolTip(f"Round {r}" + (" (in progress)" if r == live else
                                                 " (teams only, points weren't saved)" if r not in scored else ""))
                chip.clicked.connect(lambda _=False, rr=r: self._choose(rr))
                self.chips.addWidget(chip)
        self.chips_host.setVisible(n > 0)

        self.table.setVisible(n > 0)
        self.highlights.setVisible(n > 0)
        self.empty.setVisible(n == 0)
        if not n:
            self.card_title.setText("Rounds")
            self.card_note.setText("")
            return

        teams = rounds[shown - 1] or []
        in_progress = shown == live
        pts = scored.get(shown) or ({k: int(v) for k, v in (current.get("current_round_submissions") or {}).items()}
                                    if in_progress else {})
        pts_norm = {_norm(k): v for k, v in pts.items()}
        self.card_title.setText(f"Round {shown}")
        self.card_note.setText("In progress · points so far" if in_progress else
                               "Finished" if shown in scored else "Finished · teams only")

        t = self.table
        t.setRowCount(0)
        for i in range(0, len(teams), 2):
            pair = teams[i:i + 2]
            row = t.rowCount()
            t.insertRow(row)
            values = []
            for team in pair:
                got = [pts_norm.get(_norm(p)) for p in team]
                got = [g for g in got if g is not None]
                values.append(max(got) if got else None)
            best = max((v for v in values if v is not None), default=None)
            winner_known = len([v for v in values if v is not None]) == 2 and values[0] != values[1]
            cells = [str(i // 2 + 1)]
            for k in range(2):
                team = pair[k] if k < len(pair) else []
                cells += [" & ".join(team) if team else "—",
                          "—" if k >= len(values) or values[k] is None else str(values[k])]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                f = item.font()
                f.setPixelSize(14)
                f.setWeight(QFont.Bold if col in (0, 2, 4) else QFont.Medium)
                item.setFont(f)
                if col in (2, 4):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    k = (col - 2) // 2
                    if winner_known and k < len(values) and values[k] == best:
                        item.setForeground(QColor("#15803D"))
                t.setItem(row, col, item)

        if pts:
            top = max(pts.values())
            leaders = sorted((n for n, v in pts.items() if v == top), key=str.lower)
            eggs = sorted((n for n, v in pts.items() if v == 0), key=str.lower)
            seated = {_norm(p) for team in teams for p in team}
            text = f"<b style='color:#1C1917'>Top score:</b> {', '.join(leaders)} ({top})"
            if eggs:
                text += f" &nbsp;·&nbsp; <b style='color:#1C1917'>Goose eggs:</b> {', '.join(eggs)}"
            missing = len(seated) - len([n for n in pts if _norm(n) in seated])
            if in_progress and missing > 0:
                text += f" &nbsp;·&nbsp; {missing} still to report"
            self.highlights.setText(text)
        else:
            self.highlights.setText(
                "No points reported for this round yet." if in_progress else
                "This round was played before the app started saving each round's points, so only the "
                "teams were kept. Every round from now on is saved with its points.")

    def _choose(self, r):
        n = len(self._state.get("round_history") or [])
        self.chosen = None if r == n else r
        self._chip_sig = None
        self.update_page(self._state, self._current)


# ---------------------------------------------------------------------------
# Saves
# ---------------------------------------------------------------------------
def describe_save(path):
    """(game name, 'Round 8 · 22 players · Dec 6, 9:41 PM') for a save file, best effort."""
    name, parts = os.path.splitext(os.path.basename(path))[0], []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "(copy " not in name:  # copies keep their file name so they stand apart from the original
            name = data.get("game_name") or name
        rnd = int(data.get("round", 0) or 0)
        parts.append(f"Round {rnd}" if rnd else "Not started")
        if data.get("players"):
            parts.append(f"{len(data['players'])} players")
    except Exception:
        parts.append("Couldn't read this file")
    try:
        parts.append(datetime.fromtimestamp(os.path.getmtime(path)).strftime("%b %d, %I:%M %p").replace(" 0", " "))
    except Exception:
        pass
    return name, " · ".join(parts)


class SavesPage(QWidget):
    def __init__(self, gui, data_dir=DATA_DIR):
        super().__init__()
        self.gui = gui
        self.data_dir = data_dir
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        band, _, row, self.sub = _page_band("Saved games")
        folder = _button("Open folder", "ghost")
        folder.setIcon(QIcon(svg_pixmap(ICON_FOLDER_OPEN, "#1C1917", 18)))
        folder.setIconSize(QSize(18, 18))
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.data_dir)))
        row.addWidget(folder, 0, Qt.AlignVCenter)
        copy = _button("Save a copy", "ghost")
        copy.setIcon(QIcon(svg_pixmap(ICON_SAVES, "#1C1917", 18)))
        copy.setIconSize(QSize(18, 18))
        copy.setToolTip("Keep a snapshot of the game as it is right now")
        copy.clicked.connect(self.save_copy)
        row.addWidget(copy, 0, Qt.AlignVCenter)
        self.load_btn = _button("Switch to this game", "primary")
        self.load_btn.setMinimumHeight(40)
        self.load_btn.clicked.connect(self.load_selected)
        row.addWidget(self.load_btn, 0, Qt.AlignVCenter)
        outer.addWidget(band)

        body = QVBoxLayout()
        body.setContentsMargins(28, 22, 28, 18)
        card, c_lay, head, _ = _card("Games on this computer")
        head.addWidget(_label("Select a game, then Switch · the open game saves itself after every change", "cardNote"))
        self.list = QListWidget()
        self.list.setObjectName("saveList")
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.list.itemDoubleClicked.connect(lambda _: self.load_selected())
        self.empty = _label("No saved games yet.", "emptyNote")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.empty)
        c_lay.addWidget(self.stack, 1)
        body.addWidget(card, 1)
        outer.addLayout(body, 1)

    # current game = the server's own save file for this game name
    def _current_file(self):
        name = (self.gui._last_state or {}).get("game_name") or ""
        return f"{sanitize_game_name(name)}.json" if name else None

    def update_page(self, state=None, current=None):
        self.sub.setText(f"Saved in {self.data_dir}")
        chosen = self._selected_file()
        files = []
        if os.path.isdir(self.data_dir):
            for fn in os.listdir(self.data_dir):
                if fn.lower().endswith(".json") and fn.lower() not in NOT_SAVES:
                    try:
                        files.append((os.path.getmtime(os.path.join(self.data_dir, fn)), fn))
                    except OSError:
                        continue
        files.sort(reverse=True)
        open_now = self._current_file()

        self.list.clear()
        for _, fn in files:
            name, meta = describe_save(os.path.join(self.data_dir, fn))
            item = QListWidgetItem()
            item.setData(Qt.UserRole, fn)
            item.setData(Qt.UserRole + 1, fn == open_now)
            item.setSizeHint(QSize(0, 64))
            item.setToolTip(fn)
            self.list.addItem(item)
            self.list.setItemWidget(item, self._row(name, meta, fn == open_now))
            if fn == chosen:
                item.setSelected(True)
        self.stack.setCurrentWidget(self.list if files else self.empty)
        self._update_buttons()

    @staticmethod
    def _row(name, meta, is_open):
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(12)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(_label(name, "saveName"))
        col.addWidget(_label(meta, "saveMeta"))
        lay.addLayout(col, 1)
        if is_open:
            lay.addWidget(_label("Open now", "openPill"), 0, Qt.AlignVCenter)
        return w

    def _selected_file(self):
        items = self.list.selectedItems()
        return items[0].data(Qt.UserRole) if items else None

    def _update_buttons(self):
        items = self.list.selectedItems()
        is_open = bool(items and items[0].data(Qt.UserRole + 1))
        self.load_btn.setEnabled(bool(items) and not is_open)
        self.load_btn.setText("This game is open" if is_open else "Switch to this game")

    def load_selected(self):
        fn = self._selected_file()
        items = self.list.selectedItems()
        if not fn or (items and items[0].data(Qt.UserRole + 1)):
            return
        path = os.path.join(self.data_dir, fn)
        name, meta = describe_save(path)
        current = (self.gui._last_state or {}).get("game_name") or "the current game"
        if _norm(name) == _norm(current):
            # same game name: the server keeps one file per name, so this rewinds the open game
            title, confirm_text = f"Go back to this copy of {name}?", "Replace with copy"
            note = f"The game that's open now will be replaced by this copy ({meta}). Any rounds played since are lost."
        else:
            title, confirm_text = f"Switch to {name}?", "Switch game"
            note = f"{current} is already saved, so you can switch back to it here any time."
        if not dialogs.confirm(
                self.gui, title, f"The host screen and players' phones will move to {name} ({meta}).",
                note=note, confirm_text=confirm_text, cancel_text="Stay here", tone="amber",
                icon_svg=ICON_FOLDER_OPEN):
            return
        try:
            from server.models import GameState
            gs = GameState.load(path)
            r = requests.post(f"{SERVER}/host/new_game", json={"state": gs.to_dict()}, timeout=5)
            ok = r.ok and (r.json() or {}).get("success", True)
        except Exception as exc:
            print("[SavesPage] load failed:", repr(exc))
            ok = False
        if not ok:
            self.gui.notify(f"Couldn't open {name}. Is the score server running?", error=True)
            return
        self.gui.set_selected(None)
        self.gui.notify(f"Switched to {name}.")
        self.gui._refresh_now()
        self.gui.show_page("live")

    def save_copy(self):
        state = self.gui._last_state or {}
        if not state.get("game_name") and not state.get("players"):
            self.gui.notify("There's no game open to copy yet.", error=True)
            return
        base = re.sub(r'[\\/:*?"<>|]', "", state.get("game_name") or "Euchre game").strip() or "Euchre game"
        stamp = datetime.now().strftime("%Y-%m-%d %H%M")
        fn = f"{base} (copy {stamp}).json"
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            with open(os.path.join(self.data_dir, fn), "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception as exc:
            dialogs.inform(self.gui, "Couldn't save a copy", str(exc), icon_svg=ICON_ALERT)
            return
        self.gui.notify(f"Saved a copy: {fn}")
        self.update_page()
