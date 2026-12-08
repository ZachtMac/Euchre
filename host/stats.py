"""
Fun facts for the host console's LIVE ticker, computed from the server's /state payload.

Every function here is pure: it takes the state dict and returns plain data, so it can be
tested without Qt or a running server.

Tables are numbered the same way the server builds them: each round in round_history is a
flat list of teams, and teams 2k and 2k+1 sit at table k+1.
"""
import math
from collections import Counter
from itertools import combinations
from typing import Dict, List


def _tables_for_round(teams: List[List[str]]) -> List[List[str]]:
    """Return the four (or two) players at each table for one round, in table order."""
    tables = []
    for i in range(0, len(teams), 2):
        seats = list(teams[i])
        if i + 1 < len(teams):
            seats += list(teams[i + 1])
        tables.append(seats)
    return tables


def _join_names(names: List[str]) -> str:
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{names[0]}, {names[1]} and {len(names) - 2} more"


def _top(counter: Counter, minimum: int):
    """Return (best_count, sorted keys with that count) or (0, []) if below minimum."""
    if not counter:
        return 0, []
    best = max(counter.values())
    if best < minimum:
        return 0, []
    keys = sorted(k for k, v in counter.items() if v == best)
    return best, keys


def _times(n: int) -> str:
    return "once" if n == 1 else "twice" if n == 2 else f"{n} times"


def compute_facts(state: Dict) -> List[Dict[str, str]]:
    """
    Return a list of {"big", "tag", "text"} facts for the ticker.

    big  - a short headline number such as "6×" or "T3"
    tag  - a short category label such as "Table buddies"
    text - the sentence shown next to it
    """
    facts: List[Dict[str, str]] = []

    # --- Loners won this round (reported from the phones) -------------------
    current_round = state.get("round") or 0
    loners = [l for l in state.get("loners") or []
              if isinstance(l, dict) and l.get("round") == current_round and l.get("player")]
    if len(loners) == 1:
        l = loners[0]
        facts.append({"big": "+4", "tag": "Loner",
                      "text": f"{l['player']} snagged 4 points alone at Table {l.get('table', '?')}"})
    elif loners:
        names = list(dict.fromkeys(l["player"] for l in loners))
        facts.append({"big": f"{len(loners)}×", "tag": "Loner",
                      "text": f"{len(loners)} loners won this round: {_join_names(names)}"})

    rounds = state.get("round_history") or []
    players = state.get("players") or {}
    active = set(players.keys())
    history = state.get("score_history") or []
    rounds_played = len(rounds)

    # --- Leader ---------------------------------------------------------
    scores = {}
    for name, p in players.items():
        try:
            scores[name] = int(p.get("score", 0)) if isinstance(p, dict) else int(p)
        except (TypeError, ValueError):
            scores[name] = 0
    if scores and max(scores.values()) > 0:
        ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        top_score = ordered[0][1]
        leaders = [n for n, s in ordered if s == top_score]
        if len(leaders) > 1:
            facts.append({"big": str(top_score), "tag": "Dead heat",
                          "text": f"{_join_names(leaders)} are tied for the lead at {top_score}"})
        elif len(ordered) > 1 and rounds_played > 0:
            gap = top_score - ordered[1][1]
            facts.append({"big": f"+{gap}", "tag": "Out in front",
                          "text": f"{leaders[0]} leads {ordered[1][0]} by {gap} point{'s' if gap != 1 else ''}"})

    # --- Round-by-round movement and per-round events ---------------------
    facts.extend(round_facts(state, scores))

    # --- Table buddies & home tables (from round_history) ----------------
    tablemates: Counter = Counter()
    seat_counts: Counter = Counter()
    for teams in rounds:
        for t_index, seats in enumerate(_tables_for_round(teams), start=1):
            for name in seats:
                seat_counts[(name, t_index)] += 1
            for a, b in combinations(sorted(seats), 2):
                tablemates[(a, b)] += 1

    # only talk about people who are still playing
    tablemates = Counter({k: v for k, v in tablemates.items() if k[0] in active and k[1] in active})
    seat_counts = Counter({k: v for k, v in seat_counts.items() if k[0] in active})

    n, pairs = _top(tablemates, minimum=3)
    if pairs:
        a, b = pairs[0]
        extra = f" (and {len(pairs) - 1} other pair{'s' if len(pairs) > 2 else ''})" if len(pairs) > 1 else ""
        facts.append({"big": f"{n}×", "tag": "Table buddies",
                      "text": f"{a} and {b} have shared a table {n} times!{extra}"})

    home_min = max(3, (rounds_played + 1) // 2)
    n, seats = _top(seat_counts, minimum=home_min)
    if seats:
        name, table = seats[0]
        facts.append({"big": f"T{table}", "tag": "Home table",
                      "text": f"{name} can’t seem to escape Table {table}: {n} of {rounds_played} rounds"})

    # --- Per-round scores (score_history) --------------------------------
    tens: Counter = Counter()
    zeros: Counter = Counter()
    for entry in history:
        for name, pts in (entry.get("scores") or {}).items():
            if name not in active:
                continue
            if int(pts) >= 10:
                tens[name] += 1
            elif int(pts) == 0:
                zeros[name] += 1

    n, names = _top(tens, minimum=1)
    if names:
        facts.append({"big": str(n), "tag": "10-point rounds",
                      "text": f"{_join_names(names)} {'leads' if len(names) == 1 else 'lead'} the room with "
                              f"{n} ten-point round{'s' if n != 1 else ''}"})

    n, names = _top(zeros, minimum=1)
    if names:
        facts.append({"big": str(n), "tag": "Goose eggs",
                      "text": f"{_join_names(names)} {'has' if len(names) == 1 else 'have'} "
                              f"{n} goose egg{'s' if n != 1 else ''}. Tough night."})

    if len(history) >= 3:
        recent: Counter = Counter()
        for entry in history[-3:]:
            for name, pts in (entry.get("scores") or {}).items():
                if name in active:
                    recent[name] += int(pts)
        n, names = _top(recent, minimum=1)
        if names:
            facts.append({"big": f"+{n}", "tag": "Hot streak",
                          "text": f"{_join_names(names)} scored {n} points over the last 3 rounds"})

    if history:
        last = history[-1]
        last_scores = {k: int(v) for k, v in (last.get("scores") or {}).items() if k in active}
        if last_scores:
            best = max(last_scores.values())
            names = sorted(k for k, v in last_scores.items() if v == best)
            facts.append({"big": str(best), "tag": f"Round {last.get('round', '')} best",
                          "text": f"{_join_names(names)} put up {best} last round"})

    # --- Sit-outs ---------------------------------------------------------
    sits = Counter({name: int(p.get("sit_outs", 0)) for name, p in players.items() if isinstance(p, dict)})
    n, names = _top(sits, minimum=2)
    if names and len(names) < len(sits):
        facts.append({"big": f"{n}×", "tag": "Bench warmer",
                      "text": f"{_join_names(names)} {'has' if len(names) == 1 else 'have'} sat out "
                              f"{_times(n)}, the most in the room"})

    if not facts:
        facts.append({"big": "★", "tag": "Live stats",
                      "text": "Fun facts show up here as rounds are played"})
    return facts


# ---------------------------------------------------------------------------
# Round-based stats (approved list): Lead Change, Wire to Wire, Rocket, Free Fall,
# Choke Artist, Comeback, Shutout, Giant Killer, Ice Cold, Steady Eddie, Rollercoaster.
# ---------------------------------------------------------------------------
def _history(state) -> List[Dict]:
    """score_history entries sorted by round, with int points."""
    out = []
    for e in state.get("score_history") or []:
        try:
            out.append({"round": int(e.get("round", 0)),
                        "scores": {str(k): int(v) for k, v in (e.get("scores") or {}).items()}})
        except (TypeError, ValueError):
            continue
    return sorted(out, key=lambda e: e["round"])


def _ranks(totals: Dict[str, int]) -> Dict[str, int]:
    """Competition ranking: 1 + number of players with a higher score."""
    vals = sorted(totals.values(), reverse=True)
    return {n: 1 + sum(1 for v in vals if v > s) for n, s in totals.items()}


def _sole_leader(totals: Dict[str, int]):
    if not totals:
        return None
    best = max(totals.values())
    leaders = [n for n, v in totals.items() if v == best]
    return leaders[0] if len(leaders) == 1 and best > 0 else None


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def standings_by_round(state, scores: Dict[str, int]):
    """
    [(label_round, {name: total})] oldest to newest, rebuilt backwards from today's totals
    using each saved round's points. The first entry is the standings before the first
    saved round; the last entry is now (after the latest finished round).
    Only players still in the game are included, and only from their first round on.
    """
    hist = _history(state)
    if not hist:
        return []
    rounds = state.get("round_history") or []
    first_seen = {}
    for idx, teams in enumerate(rounds, start=1):
        for team in teams:
            for name in team:
                first_seen.setdefault(name, idx)
    for e in hist:
        for name in e["scores"]:
            first_seen.setdefault(name, e["round"])

    snaps = []
    totals = dict(scores)
    after = [None] * len(hist)
    for i in range(len(hist) - 1, -1, -1):
        after[i] = dict(totals)
        for name, pts in hist[i]["scores"].items():
            if name in totals:
                totals[name] -= pts
    before_round = hist[0]["round"] - 1
    snaps.append((before_round, totals))
    for i, e in enumerate(hist):
        snaps.append((e["round"], after[i]))
    # keep each player only once they had joined
    cleaned = []
    for rnd, tot in snaps:
        present = {n: v for n, v in tot.items() if first_seen.get(n, 10 ** 6) <= max(rnd, 0) or rnd == snaps[-1][0]}
        cleaned.append((rnd, present))
    return cleaned


def _team_points(team, pts):
    got = [pts[p] for p in team if p in pts]
    return max(got) if got else None


def round_facts(state, scores: Dict[str, int]) -> List[Dict[str, str]]:
    facts: List[Dict[str, str]] = []
    active = set(scores)
    field = len(active)
    hist = _history(state)
    snaps = standings_by_round(state, scores)
    rounds = state.get("round_history") or []

    # ---- events from the latest finished round -----------------------------
    if hist:
        last = hist[-1]
        r = last["round"]
        teams = rounds[r - 1] if 0 < r <= len(rounds) else []
        prev_totals = snaps[-2][1] if len(snaps) >= 2 else {}
        prev_leader = _sole_leader(prev_totals)
        shutouts = []
        for t, i in enumerate(range(0, len(teams) - 1, 2), start=1):
            a, b = teams[i], teams[i + 1]
            pa, pb = _team_points(a, last["scores"]), _team_points(b, last["scores"])
            if pa is None or pb is None:
                continue
            win, lose, pw, pl = (a, b, pa, pb) if pa > pb else (b, a, pb, pa)
            giant = bool(prev_leader and prev_leader in lose and pw > pl)
            if giant:
                how = "shut out" if pw >= 10 and pl == 0 else "beat"
                facts.append({"big": f"{pw}–{pl}", "tag": "Giant killer",
                              "text": f"{' & '.join(win)} {how} the leader's team "
                                      f"({' & '.join(lose)}) in round {r}"})
            elif pw >= 10 and pl == 0:
                shutouts.append((t, win, lose, pw))
        if shutouts:
            t, win, lose, pw = shutouts[0]
            more = f" (one of {len(shutouts)} this round)" if len(shutouts) > 1 else ""
            facts.append({"big": f"{pw}–0", "tag": "Shutout",
                          "text": f"{' & '.join(win)} blanked {' & '.join(lose)} at Table {t} in round {r}{more}"})

    # ---- movement in the standings -----------------------------------------
    if len(snaps) >= 2 and field >= 6:
        now_totals = snaps[-1][1]
        now_r = _ranks(now_totals)
        prev_r = _ranks(snaps[-2][1])

        # Lead Change / Wire to Wire
        leaders = [_sole_leader(t) for _, t in snaps]
        now_leader, prev_leader = leaders[-1], leaders[-2]
        if now_leader and prev_leader and now_leader != prev_leader:
            facts.append({"big": "1st", "tag": "New leader",
                          "text": f"{now_leader} takes 1st place from {prev_leader}!"})
        else:
            changes = sum(1 for a, b in zip(leaders, leaders[1:]) if a and b and a != b)
            if changes >= 3:
                facts.append({"big": f"{changes}×", "tag": "Lead changes",
                              "text": f"The lead has changed hands {changes} times tonight"})
        if now_leader:
            streak = 0
            for name in reversed(leaders[1:]):
                if name != now_leader:
                    break
                streak += 1
            if streak >= 3:
                facts.append({"big": f"{streak} rds", "tag": "Wire to wire",
                              "text": f"{now_leader} has led for {streak} straight rounds"})

        # Rocket / Free Fall (last round)
        step = max(3, math.ceil(field / 5))
        moves = {n: prev_r[n] - now_r[n] for n in now_r if n in prev_r}
        if moves:
            up = max(moves.values())
            if up >= step:
                name = sorted(n for n, m in moves.items() if m == up)[0]
                facts.append({"big": f"▲{up}", "tag": "Rocket",
                              "text": f"{name} jumped {up} places last round, up to {_ordinal(now_r[name])}"})
            down = min(moves.values())
            fall_name = sorted(n for n, m in moves.items() if m == down)[0] if down <= -step else None
        else:
            fall_name = None

        # Choke Artist (last 3 rounds)
        span = min(3, len(snaps) - 1)
        choke_name = None
        if span >= 2:
            old_r = _ranks(snaps[-1 - span][1])
            drops = {n: now_r[n] - old_r[n] for n in now_r if n in old_r}
            worst = max(drops.values()) if drops else 0
            if worst >= max(3, math.ceil(field / 4)):
                choke_name = sorted(n for n, d in drops.items() if d == worst)[0]
                facts.append({"big": f"▼{worst}", "tag": "Choke artist",
                              "text": f"{choke_name} has dropped {worst} places in {span} rounds, "
                                      f"from {_ordinal(old_r[choke_name])} to {_ordinal(now_r[choke_name])}"})
        if fall_name and fall_name != choke_name:
            facts.append({"big": f"▼{-down}", "tag": "Free fall",
                          "text": f"{fall_name} slid {-down} places last round, down to {_ordinal(now_r[fall_name])}"})

        # Comeback: on the podium now, was in the bottom half earlier tonight
        if field >= 8:
            best_story = None
            for name, rank in now_r.items():
                if rank > 3:
                    continue
                worst_rank = max((_ranks(t).get(name, 0) for _, t in snaps[:-1]), default=0)
                if worst_rank > field / 2 and (best_story is None or worst_rank > best_story[1]):
                    best_story = (name, worst_rank, rank)
            if best_story:
                name, was, rank = best_story
                facts.append({"big": f"▲{was - rank}", "tag": "Comeback",
                              "text": f"{name} went from {_ordinal(was)} to {_ordinal(rank)}, right onto the podium"})

    # ---- per-player round patterns ------------------------------------------
    per_player: Dict[str, List[int]] = {}
    for e in hist:
        for name, pts in e["scores"].items():
            if name in active:
                per_player.setdefault(name, []).append(pts)

    # Ice Cold: below the room's average in each of the player's last 3+ rounds played
    cold = {}
    for name in active:
        streak = 0
        for e in reversed(hist):
            if name not in e["scores"]:
                continue  # sat out: doesn't break or extend the streak
            avg = sum(e["scores"].values()) / len(e["scores"])
            if e["scores"][name] < avg:
                streak += 1
            else:
                break
        if streak >= 3:
            cold[name] = streak
    if cold:
        n = max(cold.values())
        names = sorted(k for k, v in cold.items() if v == n)
        facts.append({"big": f"{n} rds", "tag": "Ice cold",
                      "text": f"{_join_names(names)} {'has' if len(names) == 1 else 'have'} been below the room "
                              f"average {n} rounds in a row"})

    def last4(vals):
        return ", ".join(str(v) for v in vals[-4:])

    # Steady Eddie: smallest spread over 4+ rounds
    steady = []
    for name, vals in per_player.items():
        if len(vals) >= 4:
            mean = sum(vals) / len(vals)
            sd = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
            if sd <= 1.5 and 0 < mean < 9.5:  # steady, not just winning every game
                steady.append((sd, name.lower(), name))
    if steady:
        _, _, name = min(steady)
        facts.append({"big": "≈", "tag": "Steady Eddie",
                      "text": f"{name}'s scores barely move: {last4(per_player[name])}"})

    # Rollercoaster: biggest average swing between consecutive rounds
    swings = []
    for name, vals in per_player.items():
        if len(vals) >= 4:
            swing = sum(abs(a - b) for a, b in zip(vals, vals[1:])) / (len(vals) - 1)
            if swing >= 5:
                swings.append((-swing, name.lower(), name, swing))
    if swings:
        _, _, name, swing = min(swings)
        facts.append({"big": f"±{round(swing)}", "tag": "Rollercoaster",
                      "text": f"{name}'s rounds are all over the place: {last4(per_player[name])}"})
    return facts
