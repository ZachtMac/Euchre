"""
Single entrypoint to build with PyInstaller.

Behavior:
- Starts the Flask app (attempts to import `create_app` or `app` from server.app).
- Uses waitress if installed; otherwise falls back to flask.run (use_reloader=False).
- Starts the Host GUI (`host.host_gui.HostGUI`) in the main thread with Qt.
- Optional: set SERVER_HOST and SERVER_PORT env vars before launching to override bind.
"""

import os
import threading
import time
import sys
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import traceback

# allow override from env
SERVER_HOST = os.environ.get("EUCHRE_SERVER_HOST", "127.0.0.1")
SERVER_PORT = int(os.environ.get("EUCHRE_SERVER_PORT", "5000"))

# choose bind address and display IP
def _discover_local_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # doesn't send traffic; used to choose the appropriate interface
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip

# Allow override via env var; otherwise bind to all interfaces so LAN devices can connect.
SERVER_PORT = int(os.environ.get("EUCHRE_SERVER_PORT", "5000"))
_env_host = os.environ.get("EUCHRE_SERVER_HOST")
if _env_host:
    SERVER_HOST = _env_host
else:
    SERVER_HOST = "0.0.0.0"

# Use a stable display IP for QR text (so phones see a reachable IP)
DISPLAY_IP = os.environ.get("EUCHRE_DISPLAY_IP") or _discover_local_ip()

# Import the Flask WSGI app (try common names)
flask_app = None
try:
    # common pattern: server.app.create_app()
    from server.app import create_app
    try:
        # prefer factory if present
        flask_app = create_app()
    except TypeError:
        # in case create_app expects args or behaves differently; fall back to attribute
        flask_app = create_app()
except Exception:
    try:
        # common alternate: server.app.app
        from server.app import app as flask_app
    except Exception:
        flask_app = None

if flask_app is None:
    # last resort: try legacy module name
    try:
        from server import app as flask_app
    except Exception:
        flask_app = None

# ------------------------
# Logging / crash capture
# ------------------------
def _setup_logging():
    try:
        appdata = os.getenv("APPDATA") or str(Path.home())
        log_dir = Path(appdata) / "EuchreHost" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / "app.log"

        handler = RotatingFileHandler(str(log_file), maxBytes=2_000_000, backupCount=5, encoding="utf-8")
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        handler.setFormatter(fmt)

        root = logging.getLogger()
        root.setLevel(logging.DEBUG)
        # avoid adding duplicate handlers during repeated imports
        if not any(isinstance(h, RotatingFileHandler) and h.baseFilename == handler.baseFilename for h in root.handlers):
            root.addHandler(handler)

        # also mirror ERROR-level messages to stderr (so console runs still show them)
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.ERROR)
        console.setFormatter(fmt)
        if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
            root.addHandler(console)

        logging.info("Logging initialized; log file: %s", str(log_file))

        # Uncaught exception handler -> write traceback to log
        def _ex_hook(exc_type, exc_value, exc_tb):
            logging.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))
            # also write a short friendly trace to a separate file for quick inspection
            try:
                with open(log_dir / "crash.txt", "a", encoding="utf-8") as f:
                    f.write("---- Uncaught exception ----\n")
                    traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
                    f.write("\n")
            except Exception:
                pass
            # fall back to default handler (prints to stderr)
            sys.__excepthook__(exc_type, exc_value, exc_tb)

        sys.excepthook = _ex_hook

    except Exception:
        # best-effort only; don't crash the app due to logging setup
        try:
            traceback.print_exc()
        except Exception:
            pass

# call setup early (before imports that may fail)
_setup_logging()

def start_server(host: str = SERVER_HOST, port: int = SERVER_PORT):
    """
    Start the Flask app in a background thread.
    If waitress is available, use it (recommended). Otherwise use Flask's built-in server.
    """
    # prefer waitress in production builds
    try:
        from waitress import serve as waitress_serve  # type: ignore
        _have_waitress = True
    except Exception:
        _have_waitress = False

    if flask_app is None:
        print("[bundle_entry] Warning: Flask app could not be imported. Server will not start.", file=sys.stderr)
        return

    if _have_waitress:
        def _run_waitress():
            try:
                # waitress.serve will block this thread; that's okay because it's daemon=True
                waitress_serve(flask_app, host=host, port=port)
            except Exception as e:
                print("[bundle_entry] waitress failed:", e, file=sys.stderr)
        t = threading.Thread(target=_run_waitress, daemon=True, name="waitress-thread")
        t.start()
    else:
        def _run_flask():
            try:
                # disable reloader, bind to given host/port
                flask_app.run(host=host, port=port, debug=False, use_reloader=False)
            except Exception as e:
                print("[bundle_entry] flask.run failed:", e, file=sys.stderr)
        t = threading.Thread(target=_run_flask, daemon=True, name="flask-thread")
        t.start()


def main():
    # Start server background thread
    start_server()

    # Small sleep to allow server sockets to bind (not strictly necessary)
    time.sleep(0.25)

    # Prefer to run the original host startup flow if available (shows StartScreen)
    try:
        # Importing run_host will execute its top-level code which creates the
        # QApplication, shows the start/load dialogs, and starts the Qt event loop.
        import run_host  # noqa: F401
        return  # run_host will take over (app.exec())
    except Exception:
        # If run_host can't be imported for any reason, fall back to launching
        # the Host GUI directly (preserves previous behavior).
        pass

    # Fallback: Launch the Host GUI in the main thread (used when run_host is not present)
    try:
        from host.host_gui import HostGUI
    except Exception as e:
        print("[bundle_entry] Failed to import HostGUI:", e, file=sys.stderr)
        raise

    # Import Qt and start the application
    try:
        from PySide6.QtWidgets import QApplication
    except Exception as e:
        print("[bundle_entry] Failed to import PySide6 (Qt). Is PySide6 installed?", e, file=sys.stderr)
        raise

    app = QApplication(sys.argv)
    gui = HostGUI()
    gui.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()