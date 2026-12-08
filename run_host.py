import os
import requests
import logging
import sys
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtGui import QIcon
from host.start_screen import StartScreen
from host.player_setup import PlayerSetupDialog
from host.host_gui import HostGUI
from host.game_name_dialog import GameNameDialog
from host.load_game_dialog import LoadGameDialog
from host.pages import sanitize_game_name
from server.paths import DATA_DIR
from server.models import GameState

# Keep references to open GUIs so they are not garbage-collected
_open_guis = []


def open_new_game():
    # ---------------------------
    # 1. Ask for Game Name
    # ---------------------------
    dlg_name = GameNameDialog(start)
    if dlg_name.exec() != QDialog.Accepted:
        logging.info("New game cancelled at name dialog")
        return

    game_name = dlg_name.game_name.strip()
    if not game_name:
        logging.info("Empty game name provided")
        return  # safety guard

    # ---------------------------
    # 2. Ask for Players
    # ---------------------------
    dlg_players = PlayerSetupDialog(start)
    if dlg_players.exec() != QDialog.Accepted:
        logging.info("New game cancelled at player dialog")
        return

    # defensive: ensure user added at least 4 players
    if len(dlg_players.players) < 4:
        logging.info("Not enough players added (%d). Start button should be disabled.", len(dlg_players.players))
        return

    logging.info("Player list accepted: %s", dlg_players.players)

    # ---------------------------
    # 3. Create fresh GameState
    # ---------------------------
    gs = GameState(game_name=game_name)

    for name in dlg_players.players:
        gs.add_player(name)

    # Start at round 1 or 0 based on your preference
    gs.round = 0

    # ---------------------------
    # 4. Save Immediately
    # ---------------------------
    # same file name the server keeps updating (see server/routes.py game_file_for)
    save_path = os.path.join(DATA_DIR, f"{sanitize_game_name(game_name)}.json")

    # Make sure the folder exists (the frozen EXE may run from a temp working dir)
    save_dir = os.path.dirname(save_path)
    if save_dir:
        try:
            os.makedirs(save_dir, exist_ok=True)
            logging.debug("Ensured save directory exists: %s", save_dir)
        except Exception:
            logging.exception("Failed to ensure save directory: %s", save_dir)

    try:
        gs.save(save_path)
        logging.info("Saved game to %s", save_path)
    except Exception as e:
        logging.exception("Failed to save game to %s", save_path)
        return

    # Visual confirmation (log only)
    exists = os.path.exists(save_path)
    logging.info("Save file exists: %s -> %s", save_path, exists)

    # ---------------------------
    # 4b. Tell the server (if running) to load this game immediately
    # ---------------------------
    try:
        server_url = "http://127.0.0.1:5000/host/new_game"
        payload = {"state": gs.to_dict()}
        logging.info("Posting new game to server at %s", server_url)
        # short timeout so GUI doesn't hang if server not running
        requests.post(server_url, json=payload, timeout=1)
        logging.info("Posted new game to server (no exception raised).")
    except Exception as e:
        logging.exception("Posting to server failed (continuing): %s", e)

    # ---------------------------
    # 5. Launch Host GUI
    # ---------------------------
    try:
        logging.info("About to create HostGUI for %s", game_name)
        gui = HostGUI(gs)
        logging.info("HostGUI constructed, calling show()")
        gui.show()
        _open_guis.append(gui)
        logging.info("HostGUI shown and kept in _open_guis (len=%d)", len(_open_guis))
        return gui
    except Exception as e:
        logging.exception("Failed to create/show HostGUI: %s", e)
        return None


def open_load_game():
    """
    Show a dialog that lists save files under data/. On accept, load the GameState
    from the chosen file, notify the server, and open the Host GUI with that state.
    """
    dlg = LoadGameDialog(data_dir=DATA_DIR, parent=start)
    if dlg.exec() != QDialog.Accepted:
        return

    if not dlg.selected_file:
        return

    chosen = dlg.selected_file  # basename with extension
    path = os.path.join(DATA_DIR, chosen)

    # Attempt to load the GameState from that file
    try:
        gs = GameState.load(path)
    except Exception as e:
        logging.exception("Failed to load game file %s: %s", path, e)
        return

    # Notify the running server (if present) so the server's in-memory state matches
    try:
        server_url = "http://127.0.0.1:5000/host/new_game"
        payload = {"state": gs.to_dict()}
        requests.post(server_url, json=payload, timeout=1)
    except Exception:
        # If server isn't running, ignore; the loaded file is available on disk
        pass

    # Launch the Host GUI with the loaded GameState
    try:
        gui = HostGUI(gs)
        gui.show()
        _open_guis.append(gui)
        return gui
    except Exception as e:
        logging.exception("Failed to create/show HostGUI for loaded game: %s", e)
        return None


# ---------------------------------------------------
# APPLICATION ENTRY POINT
# ---------------------------------------------------

app = QApplication.instance() or QApplication([])

# Only one host app at a time (bundle_entry has usually taken this lock already; that's fine)
from host import startup_checks
try:
    startup_checks.acquire_instance_lock()
except startup_checks.StartupError as _err:
    startup_checks.show_startup_error(_err)
    sys.exit(1)

# Set the application icon so the taskbar shows the correct image.
# When bundled by PyInstaller the assets folder will be available under sys._MEIPASS
try:
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    else:
        base = os.path.dirname(os.path.abspath(__file__))

    ico_path = os.path.join(base, "assets", "EuchreThumbnail.ico")

    # If the ICO file wasn't added to the bundle, fall back to the exe itself;
    # QIcon can often read the embedded icon from the exe when frozen.
    if not os.path.exists(ico_path) and getattr(sys, "frozen", False):
        ico_path = sys.executable

    app.setWindowIcon(QIcon(ico_path))
except Exception:
    logging.exception("Failed to set application icon")

start = StartScreen()
start.new_game_btn.clicked.connect(open_new_game)
start.load_game_btn.clicked.connect(open_load_game)  # wire the new handler
start.show()

app.exec()
