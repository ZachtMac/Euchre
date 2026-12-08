"""
Single entrypoint to build with PyInstaller.

Behavior:
- Starts the Flask app (attempts to import `create_app` or `app` from server.app).
- Uses waitress if installed; otherwise falls back to flask.run (use_reloader=False).
- Refuses to start (with a pop-up saying why) if another copy is running or the port is taken.
- Starts the start screen / Host GUI (run_host) in the main thread with Qt.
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
_flask_import_error = None  # shown to the host if the server can't be loaded
try:
    # common pattern: server.app.create_app()
    from server.app import create_app
    try:
        # prefer factory if present
        flask_app = create_app()
    except TypeError:
        # in case create_app expects args or behaves differently; fall back to attribute
        flask_app = create_app()
except Exception as _exc:
    _flask_import_error = _exc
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

def start_server(sock):
    """
    Serve the Flask app in a background thread on an already-bound socket (see
    host/startup_checks.py), so no other program can share the port.
    Uses waitress; falls back to Flask's built-in server if waitress is missing.
    """
    try:
        from waitress import serve as waitress_serve  # type: ignore
    except Exception:
        waitress_serve = None

    if waitress_serve is not None:
        def _run_waitress():
            try:
                waitress_serve(flask_app, sockets=[sock])
            except Exception:
                logging.exception("waitress stopped unexpectedly")
        threading.Thread(target=_run_waitress, daemon=True, name="waitress-thread").start()
    else:
        host, port = sock.getsockname()[:2]
        sock.close()  # Flask's server binds by itself

        def _run_flask():
            try:
                flask_app.run(host=host, port=port, debug=False, use_reloader=False)
            except Exception:
                logging.exception("flask.run stopped unexpectedly")
        threading.Thread(target=_run_flask, daemon=True, name="flask-thread").start()


def main():
    from host import startup_checks as checks

    try:
        # 1. only one copy of the app at a time
        checks.acquire_instance_lock()

        # 2. the score server code must have loaded
        if flask_app is None:
            raise checks.StartupError(
                "The score server couldn't load",
                "Part of the app that receives scores from phones failed to load, so the game can't run.",
                note="Try opening the app again. If it keeps happening, the app may need to be rebuilt.",
                details=(f"{type(_flask_import_error).__name__}: {_flask_import_error}"
                         if _flask_import_error else "server.app could not be imported"))

        # 3. claim the port for ourselves
        sock = checks.bind_server_socket(SERVER_HOST, SERVER_PORT)
    except checks.StartupError as err:
        checks.show_startup_error(err)
        sys.exit(1)
    except Exception as exc:
        logging.exception("Startup checks failed")
        checks.show_startup_error(checks.unexpected_error("checking that the app could start", exc))
        sys.exit(1)

    start_server(sock)
    logging.info("Score server listening on %s:%s", SERVER_HOST, SERVER_PORT)

    # Start screen -> new/load game -> host console (run_host runs the Qt event loop)
    try:
        import run_host  # noqa: F401
    except SystemExit:
        raise
    except Exception as exc:
        logging.exception("The host window failed to start")
        checks.show_startup_error(checks.unexpected_error("opening the host window", exc))
        sys.exit(1)


if __name__ == "__main__":
    main()