# Euchre Tournament Host

A Windows desktop app for running a rotating-partner Euchre tournament.

- **Host app** (`host/`, PySide6): the host's window for managing players, tables and rounds.
- **Score server** (`server/`, Flask on port 5000): players scan a QR code and submit their scores from their phones.

## Setup

Requires **Python 3.12** (the pinned Pillow 10.1.0 has no wheels for newer versions).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt   # only needed to build the .exe
```

## Run

```powershell
python bundle_entry.py   # server + host window together
```

`run_server.py` and `run_host.py` start each part on its own. Allow Python through Windows Firewall on private networks so phones can reach port 5000.

## Build the .exe

```powershell
pyinstaller EuchreTournament.spec --noconfirm   # output: dist\EuchreTournament.exe
```

The `.spec` files contain absolute paths to this project folder; update them if you clone it somewhere else.

## Data

Saved games are JSON files and are not committed to the repo. Where they go (set in `server/paths.py`):

- Running from source: `data/` in this project folder.
- The built `.exe`: `Documents\Euchre Tournament\Saves`. A one-file `.exe` runs from a temporary folder that Windows deletes on exit, so saves never go there. Saves an older build left in a `data` folder next to the `.exe` are copied over on first launch.
- Set the `EUCHRE_DATA_DIR` environment variable to use another folder.

Each game saves after every change. Every finished round is also kept in `backups/<game>/round-NN.json` inside the saves folder.
