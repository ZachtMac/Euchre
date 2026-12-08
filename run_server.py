"""Run only the score server (the host window can be started separately with run_host.py)."""
import sys

from server.app import create_app

app = create_app()

if __name__ == "__main__":
    from host.startup_checks import StartupError, bind_server_socket
    try:
        sock = bind_server_socket("0.0.0.0", 5000)
    except StartupError as err:
        print(f"
{err.title}
{err.message}
{err.note}
{err.details}
", file=sys.stderr)
        sys.exit(1)
    from waitress import serve
    print("Score server running on port 5000 (Ctrl+C to stop)")
    serve(app, sockets=[sock])
