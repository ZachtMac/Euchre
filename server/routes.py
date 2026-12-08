# filepath: e:\EuchreApp\server\routes.py
import os
import re
import json
import tempfile
import threading
import time
from math import isfinite
from flask import request, jsonify, render_template, current_app
from server.models import GameState

# Setup data path (see server/paths.py: project data/ from source, Documents for the .exe)
from server import paths
PROJECT_ROOT = paths.PROJECT_ROOT
DATA_DIR = paths.DATA_DIR
os.makedirs(DATA_DIR, exist_ok=True)
DATA_FILE = os.path.join(DATA_DIR, "state.json")

# load or create global GameState
try:
    game_state = GameState.load(DATA_FILE)
except Exception:
    game_state = GameState()

# Lock to protect concurrent access (thread-safety)
state_lock = threading.Lock()

def atomic_save(gs: GameState, path: str):
    """Write JSON to temp file then atomically replace the target file."""
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="state-", suffix=".json", dir=DATA_DIR)
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as f:
            json.dump(gs.to_dict(), f, indent=4)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)  # atomic on modern OSes
    finally:
        # if replace failed and tmp still exists, remove it
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

def register_routes(app):
    @app.get("/status")
    def status():
        return jsonify({"status": "Server running"})

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/submit_score")
    def submit_score():
        data = request.json or {}
        player_name = (data.get("player") or "").strip()

        # Validate player name present
        if not player_name:
            return jsonify({"success": False, "error": "player required"}), 400

        # Ensure points key exists
        if "points" not in data:
            return jsonify({"success": False, "error": "points required"}), 400

        raw_points = data["points"]

        # Strict type check: accept only native Python int (JSON integer)
        # Explicitly reject bool (bool is subclass of int) and floats/strings/null
        if type(raw_points) is not int:
            return jsonify({"success": False, "error": "points must be a whole number (integer) in JSON"}), 400

        points = raw_points

        # Enforce Euchre rules: 0 <= points <= 10
        if points < 0:
            return jsonify({"success": False, "error": "points cannot be negative"}), 400
        if points > 10:
            return jsonify({"success": False, "error": "points cannot exceed 10"}), 400

        with state_lock:
            # Find existing player using case/whitespace-insensitive match
            player = game_state.find_player_by_name(player_name)
            if player is None:
                return jsonify({"success": False, "error": "unknown player"}), 400

            # Mutate game state
            player.score += points

            # Persist atomically to active file and mirror
            try:
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                app.logger.exception("Failed to save game state")
                return jsonify({"success": False, "error": "failed to save"}), 500

            return jsonify({"success": True, "player": player.name, "score": player.score})
        
    @app.post("/submit_round")
    def submit_round():
        """
        Players submit their points for the active round.
        Body: { "player": "Name", "points": <int> }
        This records the submission (overwrites any previous submission for that player).
        """
        data = request.json or {}
        player_name = (data.get("player") or "").strip()
        if not player_name:
            return jsonify({"success": False, "error": "player required"}), 400

        if "points" not in data:
            return jsonify({"success": False, "error": "points required"}), 400

        raw_points = data["points"]
        if type(raw_points) is not int:
            return jsonify({"success": False, "error": "points must be a whole number (integer) in JSON"}), 400

        points = raw_points

        with state_lock:
            # find canonical player object
            player = game_state.find_player_by_name(player_name)
            if player is None:
                return jsonify({"success": False, "error": "unknown player"}), 400

            # ensure this player is expected to submit this round (not a sit-out)
            expected = getattr(game_state, "current_round_expected", []) or []
            # match by normalized names to avoid case mismatch
            expected_norm = [n.strip().lower() for n in expected]
            if player.name.strip().lower() not in expected_norm:
                return jsonify({"success": False, "error": "player not expected to submit this round (sit-out?)"}), 400

            # record/overwrite submission using the canonical stored name
            # find the exact expected name casing to keep keys consistent
            canonical_name = None
            for n in expected:
                if n.strip().lower() == player.name.strip().lower():
                    canonical_name = n
                    break
            if canonical_name is None:
                canonical_name = player.name

            game_state.current_round_submissions[canonical_name] = int(points)

            # persist
            try:
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                app.logger.exception("Failed to save submission")
                return jsonify({"success": False, "error": "failed to save"}), 500

            return jsonify({"success": True, "player": canonical_name, "points": int(points),
                            "submitted": dict(game_state.current_round_submissions)})   

    @app.get("/scores")
    def get_scores():
        """Return a simple mapping player -> numeric score for HostGUI compatibility."""
        with state_lock:
            players = game_state.to_dict().get("players", {})
            # players is a mapping player -> {score: X, sit_outs: Y}
            numeric = {name: pdata.get("score", 0) for name, pdata in players.items()}
            return jsonify(numeric)

    @app.get("/state")
    def get_state():
        """Return the full GameState (game_name, round, players dict, team_combos)."""
        with state_lock:
            data = game_state.to_dict()
        # The phones compare event times against the server's clock, not their own.
        data["server_time"] = time.time()
        return jsonify(data)

    @app.get("/facts")
    def get_facts():
        """The same fun facts the host ticker shows, for the phone's Stats tab."""
        with state_lock:
            data = game_state.to_dict()
        try:
            from host.stats import compute_facts
            return jsonify({"facts": compute_facts(data)})
        except Exception:
            current_app.logger.exception("Failed to compute facts")
            return jsonify({"facts": []})

    @app.post("/submit_team")
    def submit_team():
        """
        A phone submits its team's points for the active round.
        Body: { "player": "Name", "points": 0-10 }
        Records the same points for the player and their partner.
        """
        data = request.json or {}
        player_name = (data.get("player") or "").strip()
        raw_points = data.get("points")
        if not player_name:
            return jsonify({"success": False, "error": "player required"}), 400
        if type(raw_points) is not int or not 0 <= raw_points <= 10:
            return jsonify({"success": False, "error": "points must be a whole number from 0 to 10"}), 400

        with state_lock:
            seat = game_state.seat_of(player_name)
            if seat is None:
                return jsonify({"success": False, "error": "you're not playing this round"}), 400
            table, team, _ = seat
            expected = {n.strip().lower(): n for n in (game_state.current_round_expected or [])}
            recorded = []
            for name in team:
                canonical = expected.get(name.strip().lower())
                if canonical:
                    game_state.current_round_submissions[canonical] = int(raw_points)
                    recorded.append(canonical)
            if not recorded:
                return jsonify({"success": False, "error": "you're not playing this round"}), 400
            try:
                save_to_active_and_mirror(game_state)
            except Exception:
                app.logger.exception("Failed to save team submission")
                return jsonify({"success": False, "error": "failed to save"}), 500
            return jsonify({"success": True, "table": table, "players": recorded, "points": int(raw_points)})

    @app.post("/admin/clear_team")
    def admin_clear_team():
        """Remove a team's submitted points for the active round. Body: { "player": "Name" }."""
        data = request.json or {}
        player_name = (data.get("player") or "").strip()
        with state_lock:
            seat = game_state.seat_of(player_name) if player_name else None
            if seat is None:
                return jsonify({"success": False, "error": "that player isn't playing this round"}), 400
            team = {n.strip().lower() for n in seat[1]}
            for key in list(game_state.current_round_submissions):
                if key.strip().lower() in team:
                    del game_state.current_round_submissions[key]
            try:
                save_to_active_and_mirror(game_state)
            except Exception:
                app.logger.exception("Failed to save after clearing a score")
                return jsonify({"success": False, "error": "failed to save"}), 500
            return jsonify({"success": True})

    @app.post("/loner")
    def report_loner():
        """
        A phone reports a won loner.
        Body: { "reporter": "Name", "player": "Name who went alone" }
        Both must be at the same table this round. A second report of the same loner
        within a minute (two tablemates tapping at once) is ignored.
        """
        data = request.json or {}
        reporter = (data.get("reporter") or "").strip()
        who = (data.get("player") or "").strip()
        if not reporter or not who:
            return jsonify({"success": False, "error": "reporter and player required"}), 400

        with state_lock:
            seat = game_state.seat_of(reporter)
            if seat is None or not game_state.round:
                return jsonify({"success": False, "error": "you're not playing this round"}), 400
            table, team, opponents = seat
            norm = who.lower()
            if norm in (n.strip().lower() for n in team):
                player = next(n for n in team if n.strip().lower() == norm)
                vs = opponents
            elif norm in (n.strip().lower() for n in opponents):
                player = next(n for n in opponents if n.strip().lower() == norm)
                vs = team
            else:
                return jsonify({"success": False, "error": "that player isn't at your table"}), 400

            now = time.time()
            for l in game_state.loners:
                if (l.get("round") == game_state.round and l.get("player") == player
                        and now - float(l.get("at", 0) or 0) < 60):
                    return jsonify({"success": True, "duplicate": True, "loner": l})

            loner = {
                "id": max((int(l.get("id", 0)) for l in game_state.loners), default=0) + 1,
                "round": int(game_state.round), "table": table, "player": player,
                "vs": list(vs), "at": now,
            }
            game_state.loners.append(loner)
            try:
                save_to_active_and_mirror(game_state)
            except Exception:
                app.logger.exception("Failed to save loner")
                return jsonify({"success": False, "error": "failed to save"}), 500
            return jsonify({"success": True, "loner": loner})
        
    @app.post("/host/new_game")
    def host_new_game():
        """
        Accept only a full serialized state payload:
          { "state": <GameState.to_dict()> }

        This replaces the in-memory GameState with the posted one (copying all
        persisted fields) so there is no leftover data from any prior game.
        On a fresh posted state (round == 0 and no round_history) this will
        auto-start the first round.
        Returns a JSON object containing success, game_name, players, round and the last round's tables.
        """
        payload = request.json or {}

        # Defensive: ensure a 'state' object is present
        if "state" not in payload or not isinstance(payload["state"], dict):
            return jsonify({"success": False, "error": "expected JSON with top-level 'state' object"}), 400

        try:
            new_gs = GameState.from_dict(payload["state"])
        except Exception:
            return jsonify({"success": False, "error": "invalid state payload"}), 400

        with state_lock:
            # Mutate the existing global so references remain valid
            # Copy all persistent fields from the posted GameState to avoid leftover data.
            try:
                game_state.game_name = new_gs.game_name
                game_state.round = new_gs.round

                # players: this is a list[Player] on GameState
                game_state.players = new_gs.players

                # pairing + history fields
                game_state.team_combo_history = getattr(new_gs, "team_combo_history", [])[:]
                game_state.team_combo_counts = getattr(new_gs, "team_combo_counts", {}).copy()
                game_state.team_combos_unique = getattr(new_gs, "team_combos_unique", [])[:]
                game_state.round_history = getattr(new_gs, "round_history", [])[:]

                # current round expected/submissions
                game_state.current_round_expected = list(getattr(new_gs, "current_round_expected", []) or [])
                game_state.current_round_submissions = dict(getattr(new_gs, "current_round_submissions", {}) or {})

                # pending / archived removals & additions
                game_state.pending_removals = list(getattr(new_gs, "pending_removals", []) or [])
                game_state.removed_players = dict(getattr(new_gs, "removed_players", {}) or {})

                game_state.pending_additions = list(getattr(new_gs, "pending_additions", []) or [])
                game_state.added_players = dict(getattr(new_gs, "added_players", {}) or {})

                game_state.score_history = list(getattr(new_gs, "score_history", []) or [])
                game_state.loners = list(getattr(new_gs, "loners", []) or [])
                game_state.round_started_at = float(getattr(new_gs, "round_started_at", 0) or 0)

                # ensure any missing attributes exist for future code paths
                if not hasattr(game_state, "team_combo_counts"):
                    game_state.team_combo_counts = {}
                if not hasattr(game_state, "team_combo_history"):
                    game_state.team_combo_history = []
                if not hasattr(game_state, "team_combos_unique"):
                    game_state.team_combos_unique = []
            except Exception:
                current_app.logger.exception("Failed to copy posted state into global GameState")
                return jsonify({"success": False, "error": "failed to apply state"}), 500

            # Auto-start only for truly fresh posted games (incoming round == 0)
            try:
                if (not game_state.round_history) and len(game_state.players) >= 4 and game_state.round == 0:
                    game_state.start_next_round()
            except Exception:
                current_app.logger.exception("Failed to auto-start round for new game")

        # compute per-game active path (fall back to DATA_FILE if game_name empty)
        active_path = game_file_for(game_state.game_name) if 'game_file_for' in globals() else DATA_FILE

        # Make that the active file for future saves in this process
        global ACTIVE_DATA_FILE
        ACTIVE_DATA_FILE = active_path

        # Persist to per-game (active) file and mirror DATA_FILE
        try:
            if 'save_to_active_and_mirror' in globals():
                # pass the active_path so save_to_active_and_mirror writes both files
                save_to_active_and_mirror(game_state, active_path)
            else:
                atomic_save(game_state, DATA_FILE)
        except Exception:
            app.logger.exception("Failed to save game state")
            return jsonify({"success": False, "error": "failed to save"}), 500

        # Build last-round tables for the response (group teams into tables)
        with state_lock:
            last_round_teams = game_state.round_history[-1] if getattr(game_state, "round_history", None) else []
            tables = []
            for i in range(0, len(last_round_teams), 2):
                if i + 1 < len(last_round_teams):
                    tables.append([last_round_teams[i], last_round_teams[i + 1]])
                else:
                    tables.append([last_round_teams[i]])

        return jsonify({
            "success": True,
            "game_name": game_state.game_name,
            "players": [p.name for p in game_state.players],
            "round": game_state.round,
            "tables": tables,
            "teams": last_round_teams
        })
        
    @app.get("/host/current_round")
    def host_current_round():
        """
        Return the current round number and the last round's tablings (tables) and a flat teams list.
        Response includes:
          - "round": int
          - "tables": [ [ [p1,p2], [p3,p4] ], ... ]
          - "teams": [ [p1,p2], ... ]
          - "tables_submitted": [bool, ...]   # True when all players at that table have submitted
          - "current_round_submissions": { player_name: points, ... }  # raw mapping for the UI
        """
        with state_lock:
            current_round = game_state.round
            # last_round is stored as a flat list of teams (each team is [p1,p2])
            last_round_teams = game_state.round_history[-1] if getattr(game_state, "round_history", None) else []

            # Group teams into tables (pair two teams per table)
            tables = []
            for i in range(0, len(last_round_teams), 2):
                if i + 1 < len(last_round_teams):
                    tables.append([last_round_teams[i], last_round_teams[i + 1]])
                else:
                    # odd leftover team => single-team table (rare)
                    tables.append([last_round_teams[i]])

            # also expose the flat teams list for convenience
            teams_flat = [t for t in last_round_teams]

            # Compute per-table submission status:
            submissions = getattr(game_state, "current_round_submissions", {}) or {}
            submitted_norm = {k.strip().lower() for k in submissions.keys()}

            tables_submitted = []
            for table in tables:
                players_on_table = []
                for team in table:
                    if isinstance(team, (list, tuple)):
                        for pname in team:
                            if isinstance(pname, str) and pname.strip():
                                players_on_table.append(pname.strip())
                if not players_on_table:
                    tables_submitted.append(False)
                    continue
                all_submitted = all(p.strip().lower() in submitted_norm for p in players_on_table)
                tables_submitted.append(bool(all_submitted))

            # Return current submissions too so the GUI can compute accurate X/Y counters
            return jsonify({
                "round": current_round,
                "tables": tables,
                "teams": teams_flat,
                "tables_submitted": tables_submitted,
                "current_round_submissions": dict(submissions)
            })
        
    @app.post("/host/next_round")
    def host_next_round():
        """
        Finalize the current round:
        - If some expected players haven't submitted, return {"success": False, "missing": [...]}
          unless the caller passes {"force": true} in the request body.
        - Compute the average of submitted points (rounded to nearest int) and add that average
          to every player who sat out this round (i.e., wasn't in current_round_expected).
        - Commit submitted points to submitting players.
        - Apply pending removals (move to removed_players with score snapshot).
        - Apply pending additions (new players start with current average score).
        - Start the next round, persist, and return success with the new round number and archives.
        """
        try:
            body = request.get_json(silent=True) or {}
            force = bool(body.get("force"))
        except Exception:
            force = False

        with state_lock:
            # current submissions and expected list (for the active round)
            submissions = getattr(game_state, "current_round_submissions", {}) or {}
            expected = getattr(game_state, "current_round_expected", []) or []

            # Build normalized sets for comparison
            submitted_norm = {str(k).strip().lower() for k in submissions.keys()}
            expected_norm = [str(n).strip() for n in expected]
            expected_norm_set = {n.strip().lower() for n in expected_norm}

            # Determine missing submitters (preserve the canonical expected casing in response)
            missing = [n for n in expected_norm if n.strip().lower() not in submitted_norm]
            if missing and not force:
                # Return success=False with missing list (GUI expects a JSON body to inspect)
                return jsonify({"success": False, "missing": missing})

            # Collect numeric submitted values (defensive)
            vals = []
            for v in submissions.values():
                try:
                    if isinstance(v, (int, float)):
                        num = float(v)
                    elif isinstance(v, str) and v.strip() != "":
                        num = float(v)
                    else:
                        continue
                    if isfinite(num):
                        vals.append(num)
                except Exception:
                    continue

            # Average (rounded to nearest int) to add to sit-outs; if no submissions -> 0
            avg_to_add = 0
            if vals:
                avg = sum(vals) / len(vals)
                avg_to_add = int(round(avg))

            # Build list of all player names (GameState.players is list[Player])
            all_player_names = [p.name for p in getattr(game_state, "players", []) or []]

            # Sit-outs are those not in expected list (case-insensitive)
            sit_outs = [name for name in all_player_names
                        if name.strip().lower() not in expected_norm_set]

            # Apply average to sit-outs (only meaningful if there were submissions)
            if vals and sit_outs:
                for sname in sit_outs:
                    p = game_state.find_player_by_name(sname)
                    if p:
                        try:
                            p.score = int(getattr(p, "score", 0) or 0) + int(avg_to_add)
                        except Exception:
                            # best-effort: skip on error
                            continue

                # Persist the change immediately (durability before continuing)
                try:
                    if 'save_to_active_and_mirror' in globals():
                        save_to_active_and_mirror(game_state)
                    else:
                        atomic_save(game_state, DATA_FILE)
                except Exception:
                    app.logger.exception("Failed to save after applying sit-out averages")

            # --- Commit submitted points to submitting players ---
            for cname, pts in list(submissions.items()):
                try:
                    # submissions keys are canonical names (the expected list entries)
                    p = game_state.find_player_by_name(cname)
                    if p is None:
                        # try case-insensitive fallback search among expected names
                        for ex in expected:
                            if ex.strip().lower() == str(cname).strip().lower():
                                p = game_state.find_player_by_name(ex)
                                break
                    if p:
                        # pts should already be integer (submit_round validated), but coerce defensively
                        p.score = int(getattr(p, "score", 0) or 0) + int(pts)
                except Exception:
                    app.logger.exception("Failed committing submission for %s", cname)
                    continue

            # Keep this round's raw points for host stats (10-point rounds, goose eggs, streaks)
            try:
                if not hasattr(game_state, "score_history"):
                    game_state.score_history = []
                game_state.score_history.append({
                    "round": int(getattr(game_state, "round", 0) or 0),
                    "scores": {str(k): int(v) for k, v in submissions.items()},
                })
            except Exception:
                app.logger.exception("Failed recording score history")

            # --- Apply pending removals: archive score snapshot then remove player ---
            pending_removals = list(getattr(game_state, "pending_removals", []) or [])
            if pending_removals:
                try:
                    if not hasattr(game_state, "removed_players"):
                        game_state.removed_players = {}
                    for name in pending_removals:
                        p = game_state.find_player_by_name(name)
                        if p:
                            try:
                                game_state.removed_players[name] = int(getattr(p, "score", 0) or 0)
                            except Exception:
                                game_state.removed_players[name] = int(getattr(p, "score", 0) or 0)
                            # actually remove from active players
                            game_state.remove_player(name)
                    # clear pending list
                    game_state.pending_removals = []
                except Exception:
                    app.logger.exception("Failed applying pending removals")

            # --- Apply pending additions: add players with average current score snapshot ---
            pending_additions = list(getattr(game_state, "pending_additions", []) or [])
            if pending_additions:
                try:
                    # compute current average score across active players (after above commits)
                    active_scores = [int(getattr(p, "score", 0) or 0) for p in game_state.players]
                    if active_scores:
                        join_score = int(round(sum(active_scores) / len(active_scores)))
                    else:
                        join_score = 0
                    if not hasattr(game_state, "added_players"):
                        game_state.added_players = {}
                    for name in pending_additions:
                        # add player (GameState.add_player ensures no duplicate)
                        game_state.add_player(name)
                        p = game_state.find_player_by_name(name)
                        if p:
                            p.score = int(join_score)
                            game_state.added_players[name] = int(p.score)
                    # clear pending additions
                    game_state.pending_additions = []
                except Exception:
                    app.logger.exception("Failed applying pending additions")

            # Persist the post-commit state before starting the next round
            try:
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                app.logger.exception("Failed to save state after commits")
            # Keep a copy of every finished round, so nothing played can be lost
            try:
                save_round_backup(game_state)
            except Exception:
                app.logger.exception("Failed to write round backup")

            # Start the next round (this will set up current_round_expected and reset current_round_submissions)
            try:
                sol = game_state.start_next_round()
                # persist the new round state
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                app.logger.exception("Failed to start next round")
                return jsonify({"success": False, "error": "failed to start next round"}), 500

            # Return details for host UI: success and round number and archived players
            return jsonify({
                "success": True,
                "round": getattr(game_state, "round", 0),
                "removed_players": dict(getattr(game_state, "removed_players", {})),
                "added_players": dict(getattr(game_state, "added_players", {}))
            })
        
    @app.post("/host/mark_remove")
    def host_mark_remove():
        """
        Mark a player for removal at the next round.
        Body: { "player": "Name" }
        Adds canonical player name to game_state.pending_removals and persists.
        """
        data = request.json or {}
        name = (data.get("player") or "").strip()
        if not name:
            return jsonify({"success": False, "error": "player required"}), 400

        with state_lock:
            p = game_state.find_player_by_name(name)
            if p is None:
                return jsonify({"success": False, "error": "unknown player"}), 404
            canonical = p.name

            # Already removed?
            if canonical in getattr(game_state, "removed_players", {}):
                return jsonify({"success": False, "error": "player already removed"}), 400

            # Already pending?
            if canonical in getattr(game_state, "pending_removals", []):
                return jsonify({"success": False, "error": "player already pending removal"}), 400

            # Append to pending_removals
            try:
                if not hasattr(game_state, "pending_removals"):
                    game_state.pending_removals = []
                game_state.pending_removals.append(canonical)

                # persist
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                current_app.logger.exception("Failed to mark player for removal")
                return jsonify({"success": False, "error": "failed to save"}), 500

            return jsonify({"success": True, "player": canonical, "pending_removals": list(game_state.pending_removals)})

    @app.post("/host/mark_add")
    def host_mark_add():
        """
        Mark a player to be added at the next round.
        Body: { "player": "Name" }
        Adds canonical player name to game_state.pending_additions and persists.
        """
        data = request.json or {}
        name = (data.get("player") or "").strip()
        if not name:
            return jsonify({"success": False, "error": "player required"}), 400

        with state_lock:
            # reject if player already exists in active players
            if game_state.find_player_by_name(name) is not None:
                return jsonify({"success": False, "error": "player already exists"}), 400

            canonical = name  # keep the provided casing; we can also canonicalize via Player

            # Already pending?
            if canonical in getattr(game_state, "pending_additions", []):
                return jsonify({"success": False, "error": "player already pending addition"}), 400

            try:
                if not hasattr(game_state, "pending_additions"):
                    game_state.pending_additions = []
                game_state.pending_additions.append(canonical)

                # persist
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                current_app.logger.exception("Failed to mark player for addition")
                return jsonify({"success": False, "error": "failed to save"}), 500

            return jsonify({"success": True, "player": canonical, "pending_additions": list(game_state.pending_additions)})

    @app.post("/host/adjust_score")
    def host_adjust_score():
        """
        Adjust a player's cumulative score by an integer delta (positive or negative).
        Body: { "player": "Name", "delta": <int> }
        The server will clamp the resulting score to be >= 0.
        """
        data = request.json or {}
        name = (data.get("player") or "").strip()
        if not name:
            return jsonify({"success": False, "error": "player required"}), 400

        if "delta" not in data:
            return jsonify({"success": False, "error": "delta required"}), 400

        raw_delta = data["delta"]
        if type(raw_delta) is not int:
            return jsonify({"success": False, "error": "delta must be an integer"}), 400

        delta = int(raw_delta)

        with state_lock:
            p = game_state.find_player_by_name(name)
            if p is None:
                return jsonify({"success": False, "error": "unknown player"}), 404

            try:
                new_score = max(0, int(getattr(p, "score", 0)) + delta)
                p.score = new_score

                # persist
                if 'save_to_active_and_mirror' in globals():
                    save_to_active_and_mirror(game_state)
                else:
                    atomic_save(game_state, DATA_FILE)
            except Exception:
                current_app.logger.exception("Failed to adjust player score")
                return jsonify({"success": False, "error": "failed to save"}), 500

            return jsonify({"success": True, "player": p.name, "score": p.score})

# Active data file: initially the canonical state.json
ACTIVE_DATA_FILE = DATA_FILE

def sanitize_game_name(name: str) -> str:
    """Return a safe filename base from the game name (letters, numbers, -, _)."""
    if not name:
        return "unnamed"
    # replace whitespace with -, remove disallowed chars, collapse multiples
    base = name.strip().lower()
    base = re.sub(r"\s+", "-", base)
    base = re.sub(r"[^a-z0-9\-_]", "", base)
    base = re.sub(r"-{2,}", "-", base).strip("-")
    return base or "unnamed"

def game_file_for(name: str) -> str:
    """Return the path for a per-game save file under DATA_DIR."""
    base = sanitize_game_name(name)
    return os.path.join(DATA_DIR, f"{base}.json")

def save_to_active_and_mirror(gs, active_path=None):
    """
    Save game state to the active path and also update canonical DATA_FILE (mirror).
    Uses atomic_save for both to keep file integrity.
    """
    global ACTIVE_DATA_FILE
    target = active_path or ACTIVE_DATA_FILE
    # After a restart the active file falls back to state.json; the game's own file
    # (named after the game) must still be kept up to date.
    if os.path.abspath(target) == os.path.abspath(DATA_FILE) and getattr(gs, "game_name", ""):
        target = game_file_for(gs.game_name)
        ACTIVE_DATA_FILE = target
    # save to per-game (active) file
    atomic_save(gs, target)
    # also keep DATA_FILE up-to-date as a mirror for compatibility
    if os.path.abspath(target) != os.path.abspath(DATA_FILE):
        atomic_save(gs, DATA_FILE)


def save_round_backup(gs):
    """Write backups/<game>/round-NN.json for the round that just finished (rounds are never overwritten)."""
    folder = os.path.join(DATA_DIR, "backups", sanitize_game_name(getattr(gs, "game_name", "")))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"round-{int(getattr(gs, 'round', 0) or 0):02d}.json")
    if os.path.exists(path):  # the same round finished twice (e.g. a copy was restored): keep both
        base, n = path[:-5], 2
        while os.path.exists(f"{base}-{n}.json"):
            n += 1
        path = f"{base}-{n}.json"
    atomic_save(gs, path)
