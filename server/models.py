import json
import itertools
import random
import time
from typing import List, Tuple, Dict


class Player:
    def __init__(self, name):
        self.name = name
        self.score = 0
        self.sit_outs = 0

    def to_dict(self):
        return {
            "score": self.score,
            "sit_outs": self.sit_outs
        }

    @staticmethod
    def from_dict(name, data):
        """Reconstruct a Player from serialized data.

        Args:
            name: player name (string)
            data: mapping with keys 'score' and optionally 'sit_outs'
        """
        p = Player(name)
        if isinstance(data, dict):
            p.score = int(data.get("score", 0))
            p.sit_outs = int(data.get("sit_outs", 0))
        return p


class GameState:
    def __init__(self, game_name=""):
        self.game_name = game_name
        self.players: List[Player] = []
        # existing history fields...
        self.team_combo_history: List[List[str]] = []
        self.team_combo_counts: Dict[Tuple[str, str], int] = {}
        self.team_combos_unique: List[List[str]] = []
        # new: per-round recorded teams so we can show the exact tables for a round
        self.round_history: List[List[List[str]]] = []  # each entry = list of teams for that round
        self.round = 0

        # players expected to submit for the active round (exclude sit-outs)
        self.current_round_expected: List[str] = []
        # per-round submissions not yet committed: { player_name: points }
        self.current_round_submissions: Dict[str, int] = {}

        # players that have been marked for removal but will be removed after the current round finishes
        self.pending_removals: List[str] = []
        # players already removed (archived) -> store score at removal for audit
        self.removed_players: Dict[str, int] = {}

        # players that have been marked for addition (take effect next round)
        self.pending_additions: List[str] = []
        # players that were added (archived) -> store score at addition for audit
        self.added_players: Dict[str, int] = {}

        # per-round submitted points, one entry per finished round:
        # {"round": <int>, "scores": {player_name: points}}. Used for host stats
        # (10-point rounds, goose eggs, streaks). Older saves don't have it.
        self.score_history: List[Dict] = []

        # loners reported from the phones: {"id", "round", "table", "player", "vs": [..], "at": epoch secs}
        self.loners: List[Dict] = []
        # when the active round started (epoch seconds); phones only make noise for fresh events
        self.round_started_at: float = 0.0

    # ---------------------------------------------------------
    # Helper: normalize names for comparisons
    # ---------------------------------------------------------
    @staticmethod
    def _normalize_name(name: str) -> str:
        if name is None:
            return ""
        return name.strip().lower()

    def find_player_by_name(self, name: str):
        """Return Player instance matching name (case- and whitespace-insensitive), or None."""
        target = self._normalize_name(name)
        for p in self.players:
            if self._normalize_name(p.name) == target:
                return p
        return None

    # ---------------------------------------------------------
    # TEAM COMBO / HISTORY TRACKING
    # ---------------------------------------------------------
    def _combo_key(self, team: List[str]) -> Tuple[str, str]:
        """Return canonical tuple key for a team (sorted)."""
        a, b = sorted([team[0], team[1]])
        return (a, b)

    def record_team_combo(self, team: List[str]):
        """
        Record a team pairing into history and update counts/unique set.

        team = ["Alice", "Bob"]
        """
        key = self._combo_key(team)
        # append to history (persisted)
        self.team_combo_history.append([key[0], key[1]])
        # increment counts
        self.team_combo_counts[key] = self.team_combo_counts.get(key, 0) + 1
        # ensure unique list contains it
        if [key[0], key[1]] not in self.team_combos_unique:
            self.team_combos_unique.append([key[0], key[1]])

    # ...update record_round_teams to also append the teams for this round...
    def record_round_teams(self, teams: List[List[str]]):
        """
        teams = [
            ["Alice", "Bob"],
            ["Chris", "Dana"]
        ]
        """
        # store combos in history/counts (existing behavior)
        for t in teams:
            self.record_team_combo(t)
        # record teams as one round entry so we can display exact tables later
        self.round_history.append([ [p for p in t] for t in teams ])
        self.round += 1

    # ---------------------------------------------------------
    # PLAYER MANAGEMENT
    # ---------------------------------------------------------
    def add_player(self, name):
        """Add a player only if a name-normalized duplicate does not already exist."""
        if not self.find_player_by_name(name):
            self.players.append(Player(name))

    def remove_player(self, name):
        norm = self._normalize_name(name)
        self.players = [p for p in self.players if self._normalize_name(p.name) != norm]

    def get_player(self, name):
        # Keep get_player for compatibility (exact name). Prefer find_player_by_name.
        for p in self.players:
            if p.name == name:
                return p
        return None

    # ---------------------------------------------------------
    # JSON SERIALIZATION HELPERS
    # ---------------------------------------------------------
    def to_dict(self):
        """Convert the entire game state to a dict."""
        return {
            "game_name": self.game_name,
            "round": self.round,
            "players": {p.name: p.to_dict() for p in self.players},
            "team_combos": [list(t) for t in self.team_combo_history],
            "round_history": [ [list(team) for team in round_teams] for round_teams in self.round_history ],
            "current_round_expected": list(self.current_round_expected),
            "current_round_submissions": {name: int(v) for name, v in self.current_round_submissions.items()},
            # persist removals
            "pending_removals": list(self.pending_removals),
            "removed_players": {name: int(score) for name, score in self.removed_players.items()},
            # persist additions
            "pending_additions": list(self.pending_additions),
            "added_players": {name: int(score) for name, score in self.added_players.items()},
            "score_history": [
                {"round": int(e.get("round", 0)), "scores": {n: int(v) for n, v in (e.get("scores") or {}).items()}}
                for e in self.score_history
            ],
            "loners": [dict(l) for l in self.loners],
            "round_started_at": float(self.round_started_at or 0.0),
        }

    @classmethod
    def from_dict(cls, data):
        gs = cls(game_name=data.get("game_name", ""))
        gs.round = int(data.get("round", 0))

        raw_players = data.get("players", {})
        gs.players = [Player.from_dict(name, pdata) for name, pdata in raw_players.items()]

        gs.team_combo_history = [list(t) for t in data.get("team_combos", [])]
        # Rebuild the partner counts from the history. Without this, partners could repeat
        # after a game was loaded or the app restarted.
        for t in gs.team_combo_history:
            if len(t) >= 2:
                key = gs._combo_key(t)
                gs.team_combo_counts[key] = gs.team_combo_counts.get(key, 0) + 1
                if [key[0], key[1]] not in gs.team_combos_unique:
                    gs.team_combos_unique.append([key[0], key[1]])

        gs.round_history = [ [list(team) for team in round_teams] for round_teams in data.get("round_history", []) ]

        gs.current_round_expected = list(data.get("current_round_expected", []))
        gs.current_round_submissions = {str(k): int(v) for k, v in (data.get("current_round_submissions") or {}).items()}

        gs.pending_removals = list(data.get("pending_removals", []))
        gs.removed_players = {str(k): int(v) for k, v in (data.get("removed_players") or {}).items()}

        gs.pending_additions = list(data.get("pending_additions", []))
        gs.added_players = {str(k): int(v) for k, v in (data.get("added_players") or {}).items()}

        gs.score_history = []
        for e in data.get("score_history") or []:
            if isinstance(e, dict):
                gs.score_history.append({
                    "round": int(e.get("round", 0)),
                    "scores": {str(k): int(v) for k, v in (e.get("scores") or {}).items()},
                })

        gs.loners = []
        for l in data.get("loners") or []:
            if isinstance(l, dict) and l.get("player"):
                gs.loners.append({
                    "id": int(l.get("id", len(gs.loners) + 1)),
                    "round": int(l.get("round", 0)),
                    "table": int(l.get("table", 0)),
                    "player": str(l["player"]),
                    "vs": [str(n) for n in (l.get("vs") or [])],
                    "at": float(l.get("at", 0) or 0),
                })
        try:
            gs.round_started_at = float(data.get("round_started_at", 0) or 0)
        except (TypeError, ValueError):
            gs.round_started_at = 0.0

        return gs

    # ---------------------------------------------------------
    # CURRENT ROUND HELPERS (used by the phone page)
    # ---------------------------------------------------------
    def current_tables(self) -> List[List[List[str]]]:
        """Tables of the active round: [[teamA, teamB], ...]; table k+1 holds teams 2k and 2k+1."""
        teams = self.round_history[-1] if self.round_history else []
        return [teams[i:i + 2] for i in range(0, len(teams), 2)]

    def seat_of(self, name: str):
        """Return (table_number, team, opponents) for a player in the active round, or None."""
        target = self._normalize_name(name)
        for idx, table in enumerate(self.current_tables(), start=1):
            for ti, team in enumerate(table):
                if any(self._normalize_name(p) == target for p in team):
                    other = table[1 - ti] if len(table) == 2 else []
                    return idx, list(team), list(other)
        return None

    # ---------------------------------------------------------
    # FILE SAVE / LOAD
    # ---------------------------------------------------------
    def save(self, path):
        """Save game state to a .json file."""
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=4)

    @classmethod
    def load(cls, path):
        """Load a saved game state from disk."""
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)

    # ---------------------------------------------------------
    # ROUND / PAIRING LOGIC (partner-first approach)
    # ---------------------------------------------------------
    def _choose_sitouts(self, count: int, rnd: random.Random):
        """
        Select `count` players to sit out this round.
        Policy: prefer players who have the fewest sit_outs (most fair).
        Tie-breaker: randomized order from rnd.
        Returns list of player names.
        """
        if count <= 0:
            return []

        players_copy = self.players[:]
        rnd.shuffle(players_copy)
        players_copy.sort(key=lambda p: p.sit_outs)
        return [p.name for p in players_copy[:count]]

    def _is_combo_used(self, team: List[str]) -> bool:
        """Return True if the combo has been used before (based on unique set)."""
        key = self._combo_key(team)
        return key in self.team_combo_counts and self.team_combo_counts[key] > 0

    def _all_possible_pairs_greedy(self, pool: List[str], rnd: random.Random):
        """
        Produce a pairing (list of partner pairs) for the given pool of player names.
        Greedy: shuffle order, then repeatedly pick a partner that minimizes usage.
        Returns (pairs_list, repeats_count, total_penalty) where:
          - repeats_count is number of pairs that are repeats (used at least once before)
          - total_penalty is sum of historical usage counts for the chosen pairs
        """
        remaining = pool[:]
        rnd.shuffle(remaining)
        pairs = []
        repeats = 0
        total_penalty = 0

        while remaining:
            a = remaining.pop(0)
            # Choose partner among remaining that minimizes whether pair used and penalty
            best_partner = None
            best_used = None
            best_penalty = None
            candidates = remaining[:]
            rnd.shuffle(candidates)
            for b in candidates:
                key = tuple(sorted([a, b]))
                count = self.team_combo_counts.get(key, 0)
                used = 1 if count > 0 else 0
                if best_partner is None:
                    best_partner = b
                    best_used = used
                    best_penalty = count
                else:
                    # prefer fewer repeats; tie-break by smaller penalty
                    if used < best_used or (used == best_used and count < best_penalty):
                        best_partner = b
                        best_used = used
                        best_penalty = count
                        if best_used == 0 and best_penalty == 0:
                            break
            if best_partner is None:
                # no partner left (shouldn't occur if pool length even)
                break
            remaining.remove(best_partner)
            pairs.append([a, best_partner])
            repeats += best_used
            total_penalty += best_penalty

        return pairs, repeats, total_penalty

    def generate_partner_pairs(self, table_size=4, max_attempts=2000, penalty_start: int = 1000000, seed=None):
        """
        Partner-first pairing with a two-phase search:
          - Phase 1 (attempts < penalty_start): prefer solutions with fewest 'repeats' (pairs that have been used before).
            Early exit if a solution with repeats==0 and total_penalty==0 is found.
          - Phase 2 (attempts >= penalty_start): switch objective to minimize total historical penalty (sum of counts).
            This allows sacrificing a small number of repeats if it reduces the total penalty across pairs.

        Parameters:
          - table_size: expected to be 4 for Euchre; algorithm computes sit-outs so total players fit tables of 4.
          - max_attempts: total number of candidate pairings to try.
          - penalty_start: iteration number to flip to penalty-minimization mode (e.g., 1_000_000).
          - seed: optional RNG seed for reproducible runs.

        Returns:
          { "teams": [pair,...], "tables": [ [pair,pair], ... ], "sit_out": [...] }
        """
        names = [p.name for p in self.players]
        n = len(names)
        if n == 0:
            return {"teams": [], "tables": [], "sit_out": []}

        rnd = random.Random(seed)

        # compute number of tables and sit_out_count
        tables_count = n // 4
        sit_out_count = n - (tables_count * 4)

        # pick sit-outs fairly
        sit_out = self._choose_sitouts(sit_out_count, rnd) if sit_out_count else []
        pool = [nm for nm in names if nm not in sit_out]

        # safety: ensure even pool
        if len(pool) % 2 != 0:
            extra = pool.pop()
            sit_out.append(extra)

        best_solution = None
        # score for best_solution: tuple(primary, secondary)
        # - before penalty_start: primary = repeats_count (lower better), secondary = total_penalty
        # - after penalty_start: primary = total_penalty (lower better), secondary = repeats_count
        best_score = None

        attempts = 0
        while attempts < max_attempts:
            attempts += 1
            pairs, repeats, total_penalty = self._all_possible_pairs_greedy(pool, rnd)

            # determine score depending on phase
            if attempts < penalty_start:
                score = (repeats, total_penalty)
            else:
                score = (total_penalty, repeats)

            # update best
            if best_score is None or score < best_score:
                best_score = score
                best_solution = {"teams": pairs[:], "tables": [], "sit_out": sit_out[:]}

                # build tables from pairs sequentially
                tables = []
                for i in range(0, len(pairs), 2):
                    if i + 1 < len(pairs):
                        tables.append([pairs[i], pairs[i+1]])
                    else:
                        tables.append([pairs[i]])
                best_solution["tables"] = tables

            # early exit if perfect (no repeats and no historical penalty)
            if repeats == 0 and total_penalty == 0:
                break

        return best_solution or {"teams": [], "tables": [], "sit_out": sit_out}

    def start_next_round(self, table_size=4, max_attempts=2000, penalty_start: int = 1000000, seed=None):
        """
        Generate partner pairs, apply them to the GameState, increment sit_out counts,
        record the teams for the round (append a flat list of teams to round_history),
        and set up expected/submissions for the new active round.

        Returns the solution dict (same as generate_partner_pairs).
        """
        sol = self.generate_partner_pairs(table_size=table_size, max_attempts=max_attempts,
                                          penalty_start=penalty_start, seed=seed)
        teams = sol.get("teams", []) or []       # flat list: [[p1,p2], [p3,p4], ...]
        sit_out = sol.get("sit_out", []) or []

        # update sit_out counts
        for name in sit_out:
            p = self.find_player_by_name(name)
            if p:
                p.sit_outs = getattr(p, "sit_outs", 0) + 1

        # record teams for this round (this updates team history/counts and increments round)
        if teams:
            # record_round_teams expects a list of teams (flat) and will append one round entry
            self.record_round_teams(teams)

        # --- set expected players for this newly-started round and reset submissions ---
        expected = []
        for team in teams:
            if isinstance(team, (list, tuple)) and len(team) == 2:
                expected.extend([team[0], team[1]])

        # Deduplicate while preserving order
        seen = set()
        expected_ordered = []
        for n in expected:
            if n not in seen:
                seen.add(n)
                expected_ordered.append(n)
        self.current_round_expected = expected_ordered
        # Reset submissions for the new round
        self.current_round_submissions = {}
        self.round_started_at = time.time()

        return sol


# Global instance used by the Flask server & GUI
game_state = GameState()