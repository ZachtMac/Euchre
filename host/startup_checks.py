"""
Startup safety checks, run before the app opens its windows:

  1. Only one copy of the app may run at a time (a Windows named mutex, released
     automatically when the app closes or crashes).
  2. The score server must get port 5000 to itself. The socket is bound with
     SO_EXCLUSIVEADDRUSE, because plain Windows sockets let two programs "share" a
     port, which would send some phones to the wrong copy.

Any failure is shown to the host in a branded pop-up that says what went wrong and
what to do about it, then the app exits.
"""
import logging
import os
import re
import socket
import subprocess
import sys

APP_NAME = "Euchre Tournament"
_MUTEX_NAME = "Local\\EuchreTournament.SingleInstance"
_lock_handle = None  # kept for the life of the process; Windows releases it on exit


class StartupError(Exception):
    """A problem that stops the app from starting, with a host-friendly explanation."""

    def __init__(self, title, message, note="", details=""):
        super().__init__(f"{title}: {message}")
        self.title, self.message, self.note, self.details = title, message, note, details


# ---------------------------------------------------------------------------
# 1. one copy at a time
# ---------------------------------------------------------------------------
def acquire_instance_lock():
    """Take the single-instance lock. Raises StartupError if another copy holds it.
    Safe to call more than once in the same process."""
    global _lock_handle
    if _lock_handle is not None:
        return
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        err = ctypes.get_last_error()
        if not handle:
            logging.warning("Couldn't create the single-instance lock (error %s); continuing", err)
            return
        if err == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            raise already_running_error()
        _lock_handle = handle
    else:
        from PySide6.QtCore import QDir, QLockFile
        lock = QLockFile(os.path.join(QDir.tempPath(), "euchre-tournament.lock"))
        if not lock.tryLock(100):
            raise already_running_error()
        _lock_handle = lock


def already_running_error():
    return StartupError(
        f"{APP_NAME} is already open",
        "Another copy of the app is already running on this computer. Only one can run at a "
        "time, because every phone has to send its scores to the same place.",
        note="Look for it in the taskbar and use that window. If you can't find it, open Task "
             "Manager, end EuchreTournament.exe (or python.exe if it was started from VS Code), "
             "then open the app again.",
    )


# ---------------------------------------------------------------------------
# 2. the server port
# ---------------------------------------------------------------------------
def bind_server_socket(host, port):
    """Bind and return a listening socket for the score server, or raise StartupError."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if sys.platform == "win32" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((host, port))
        sock.listen(1024)
        return sock
    except OSError as exc:
        sock.close()
        raise port_error(port, exc) from exc


def port_error(port, exc):
    details = f"{type(exc).__name__}: {exc}"
    code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
    if code in (10048, 98, 48):  # address already in use (Windows, Linux, macOS)
        owner = describe_port_owner(port)
        if owner and owner[0].lower() in ("euchretournament.exe", "python.exe", "pythonw.exe"):
            hint = (f"It looks like another copy of {APP_NAME} is still running ({owner[0]}, process "
                    f"{owner[1]}). Close it, or end it in Task Manager, then open the app again.")
        elif owner:
            hint = (f"Close {owner[0]} (process {owner[1]}), or end it in Task Manager, "
                    f"then open the app again.")
        else:
            hint = "Close any other copy of the app or other server program, then open the app again."
        who = f"{owner[0]} (process {owner[1]})" if owner else "another program"
        return StartupError(
            f"Port {port} is already in use",
            f"Phones send scores to this computer on port {port}, but {who} is already using it, "
            f"so the score server can't start.",
            note=hint, details=details)
    if code in (10013, 13):  # access denied: reserved range, policy or security software
        return StartupError(
            f"Windows blocked port {port}",
            f"The score server isn't allowed to use port {port}, so phones couldn't connect.",
            note="This usually means the port is reserved by Windows (Hyper-V or WSL) or blocked by "
                 "security software. Restarting the computer often frees it.",
            details=details)
    return StartupError(
        "The score server couldn't start",
        f"Something stopped the score server from opening port {port}, so phones couldn't connect.",
        note="Try closing the app and opening it again. If it keeps happening, send the details below "
             "and the log file to whoever looks after the app.",
        details=details)


def describe_port_owner(port):
    """(process name, pid) of whatever is listening on the port, best effort (Windows only)."""
    if sys.platform != "win32":
        return None
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                             timeout=5, creationflags=no_window).stdout
        pid = None
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
                pid = parts[4]
                break
        if not pid:
            return None
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=5, creationflags=no_window).stdout
        m = re.match(r'"([^"]+)"', out.strip())
        return (m.group(1) if m else "an unknown program", pid)
    except Exception:
        return None


# ---------------------------------------------------------------------------
# showing the problem
# ---------------------------------------------------------------------------
def log_file_hint():
    appdata = os.getenv("APPDATA") or os.path.expanduser("~")
    return os.path.join(appdata, "EuchreHost", "logs", "app.log")


def show_startup_error(err):
    """Show the problem in the app's own pop-up (falls back to the console). Never raises."""
    logging.error("Startup stopped: %s | %s | %s", err.title, err.message, err.details)
    try:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(sys.argv)
        from host import dialogs
        from host.theme import ICON_ALERT
        note = err.note
        if err.details:
            note = (note + "\n\n" if note else "") + f"Details: {err.details}\nLog: {log_file_hint()}"
        dialogs.inform(None, err.title, err.message, note=note, tone="amber", icon_svg=ICON_ALERT,
                       ok_text="Close")
        del app
    except Exception:
        print(f"{err.title}\n{err.message}\n{err.note}\n{err.details}", file=sys.stderr)


def unexpected_error(stage, exc):
    """Wrap any other startup crash so the host still sees what happened."""
    return StartupError(
        f"{APP_NAME} couldn't start",
        f"Something went wrong while {stage}.",
        note="Try opening the app again. If it keeps happening, send the details below and the log "
             "file to whoever looks after the app.",
        details=f"{type(exc).__name__}: {exc}")
