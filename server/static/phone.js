// Player phone page: pick your name once, then follow your table, scores, standings and stats all night.
// Everything comes from GET /state (polled while the page is open) and GET /facts.
"use strict";

const POLL_MS = 2500;
const FRESH_SECS = 20;            // alerts only make noise for events this fresh (no delayed buzzing)
const STORE_PLAYER = "euchre_last_player_v1";   // { gameName: playerName }
const STORE_INTRO = "euchre_intro_seen_v1";     // { "game|player": roundNumber }

const $ = (id) => document.getElementById(id);
const norm = (s) => (s || "").toString().trim().toLowerCase();
const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

let S = null;                 // latest /state payload
let facts = [];
let factsSig = "";
let me = null;                // canonical player name for this phone
let tab = "round";
let ui = { pts: null, editing: false, justSent: false };
let pick = null;              // name selected on the welcome screen
let gameName = null;
let seenLoners = null;        // Set of loner ids already known (null until first state)
let sheetWho = null;
let pollTimer = null;
const panelSigs = {};

// ---------- small DOM helper (text is always set with textContent, never parsed as HTML) ----------
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  if (props) {
    for (const [k, v] of Object.entries(props)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k === "style") el.style.cssText = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2).toLowerCase(), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
  }
  return el;
}
const svg = (markup) => { const t = document.createElement("template"); t.innerHTML = markup.trim(); return t.content.firstChild; };
const personIcon = (color, size) => svg(`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="${color}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="6.5" r="3.5"/><path d="M5 21c0-4.4 3.1-7.5 7-7.5s7 3.1 7 7.5"/></svg>`);

// ---------- storage ----------
function readStore(key) { try { return JSON.parse(localStorage.getItem(key) || "{}") || {}; } catch (e) { return {}; } }
function writeStore(key, obj) { try { localStorage.setItem(key, JSON.stringify(obj)); } catch (e) { /* private mode */ } }
function savedPlayer(game) { return game ? readStore(STORE_PLAYER)[game] || null : null; }
function savePlayer(game, name) { const o = readStore(STORE_PLAYER); o[game] = name || ""; writeStore(STORE_PLAYER, o); }
function introSeen(game, name) { return readStore(STORE_INTRO)[game + "|" + name] || 0; }
function markIntro(game, name, round) { const o = readStore(STORE_INTRO); o[game + "|" + name] = round; writeStore(STORE_INTRO, o); }

// ---------- sound + buzz (only ever called for events happening right now) ----------
let audio = null;
function unlockAudio() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    audio = audio || new AC();
    if (audio.state === "suspended") audio.resume();
  } catch (e) { audio = null; }
}
// Loner: three air-horn blasts. Detuned sawtooth chords, a quick pitch scoop up and some
// distortion give it the brassy, metallic blare.
const HORN_BLASTS = [[0, 0.2], [0.28, 0.2], [0.56, 0.75]];   // [start, length] in seconds
const HORN_CHORD = [233, 294, 349];
function airHorn() {
  const t0 = audio.currentTime + 0.02;
  const shaper = audio.createWaveShaper();
  const curve = new Float32Array(1024);
  for (let i = 0; i < curve.length; i++) { const x = (i / 511.5) - 1; curve[i] = Math.tanh(3 * x); }
  shaper.curve = curve;
  const tone = audio.createBiquadFilter();
  tone.type = "lowpass"; tone.frequency.value = 3200; tone.Q.value = 2;
  const out = audio.createGain();
  out.gain.value = 0.22;
  shaper.connect(tone).connect(out).connect(audio.destination);
  for (const [start, len] of HORN_BLASTS) {
    const t = t0 + start;
    const g = audio.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(1, t + 0.025);
    g.gain.setValueAtTime(1, t + len - 0.06);
    g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    g.connect(shaper);
    for (const f of HORN_CHORD) {
      for (const detune of [-12, 12]) {
        const o = audio.createOscillator();
        o.type = "sawtooth";
        o.detune.value = detune;
        o.frequency.setValueAtTime(f * 0.82, t);
        o.frequency.exponentialRampToValueAtTime(f, t + 0.06);
        o.connect(g);
        o.start(t); o.stop(t + len + 0.02);
      }
    }
  }
}

function chime(kind) {
  if (!audio || audio.state !== "running") return;
  if (kind === "loner") { airHorn(); return; }
  const notes = [660, 880];
  const step = 0.18;
  const t0 = audio.currentTime + 0.02;
  notes.forEach((f, i) => {
    const o = audio.createOscillator(), g = audio.createGain();
    o.type = "sine"; o.frequency.value = f;
    const t = t0 + i * step;
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.35, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.45);
    o.connect(g).connect(audio.destination);
    o.start(t); o.stop(t + 0.5);
  });
}
function buzz(pattern) { try { if (navigator.vibrate) navigator.vibrate(pattern); } catch (e) { /* not supported */ } }
const pageVisible = () => document.visibilityState === "visible";
const isFresh = (at) => S && at && (Number(S.server_time) - Number(at)) < FRESH_SECS;

// ---------- deriving what this phone needs from /state ----------
function tablesOf(teams) { const t = []; for (let i = 0; i < (teams || []).length; i += 2) t.push(teams.slice(i, i + 2)); return t; }
function seatIn(teams, name) {
  const n = norm(name);
  const tables = tablesOf(teams);
  for (let i = 0; i < tables.length; i++) {
    for (let ti = 0; ti < tables[i].length; ti++) {
      if ((tables[i][ti] || []).some((p) => norm(p) === n)) {
        return { table: i + 1, team: tables[i][ti], opp: tables[i][1 - ti] || [] };
      }
    }
  }
  return null;
}
function subFor(subs, name) {
  const n = norm(name);
  for (const [k, v] of Object.entries(subs || {})) if (norm(k) === n) return v;
  return undefined;
}

function model() {
  const players = S.players || {};
  const round = Number(S.round || 0);
  const history = S.round_history || [];
  const current = history.length ? history[history.length - 1] : [];
  const subs = S.current_round_submissions || {};
  const expected = S.current_round_expected || [];
  const expectedSet = new Set(expected.map(norm));
  const seat = round ? seatIn(current, me) : null;
  const prev = history.length > 1 ? seatIn(history[history.length - 2], me) : null;
  const sitting = !!(round && current.length && !seat && players[me] !== undefined);

  const scores = Object.entries(players).map(([name, p]) => ({ name, score: Number((p && p.score) || 0) }));
  scores.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
  const standings = scores.map((row) => {
    const rank = 1 + scores.filter((o) => o.score > row.score).length;
    let status = null;
    if (expected.length) {
      if (!expectedSet.has(norm(row.name))) status = "break";
      else status = subFor(subs, row.name) !== undefined ? "in" : "out";
    }
    return { ...row, rank, status };
  });
  const mine = standings.find((r) => norm(r.name) === norm(me)) || { score: 0, rank: "–" };
  const vals = Object.values(subs).map(Number).filter((v) => Number.isFinite(v));
  const avg = vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
  const loners = (S.loners || []).filter((l) => Number(l.round) === round);
  return {
    round, current, tables: tablesOf(current), subs, expected, seat, prev, sitting,
    playing: !!seat, inCount: Object.keys(subs).length, expCount: expected.length,
    standings, myScore: mine.score, myRank: mine.rank, avg, loners,
  };
}
function ordinal(n) {
  if (typeof n !== "number") return n;
  const s = ["th", "st", "nd", "rd"], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
}
const teamLabel = (team) => (team || []).map((n) => (norm(n) === norm(me) ? "You" : n)).join(" & ");

// ---------- screens ----------
function showWelcome() {
  $("main").hidden = true;
  $("welcome").hidden = false;
  $("welcomeCancel").hidden = !me;
  pick = null;
  $("whoSearch").value = "";
  renderWelcome();
}
function showMain() {
  $("welcome").hidden = true;
  $("main").hidden = false;
  renderAll();
}

function renderWelcome() {
  if (!S) return;
  $("welcomeMeta").textContent = (S.game_name || "Euchre Tournament") + (S.round ? " · Round " + S.round : "");
  const q = norm($("whoSearch").value);
  const expected = new Set((S.current_round_expected || []).map(norm));
  const names = Object.keys(S.players || {}).sort((a, b) => a.localeCompare(b));
  const list = $("whoList");
  list.replaceChildren();
  const shown = names.filter((n) => !q || norm(n).includes(q));
  for (const name of shown) {
    const on = pick === name;
    list.appendChild(h("button", {
      class: "who" + (on ? " on" : ""), role: "option", "aria-selected": on ? "true" : "false",
      onclick: () => { pick = name; renderWelcome(); },
    }, h("span", { class: "av", text: name.charAt(0).toUpperCase() }), h("span", { class: "nm", text: name }),
       h("span", { class: "nt", text: expected.size && !expected.has(norm(name)) ? "sitting out" : "" })));
  }
  if (!names.length) list.appendChild(h("div", { class: "empty", text: "No players yet. The host adds everyone before the first round." }));
  else if (!shown.length) list.appendChild(h("div", { class: "empty", text: `No one called “${$("whoSearch").value.trim()}”. Ask the host to add you.` }));
  const btn = $("pickBtn");
  btn.disabled = !pick;
  btn.textContent = pick ? "That's me: " + pick : "Tap your name";
}

function confirmPick() {
  if (!pick || !S) return;
  me = pick;
  savePlayer(S.game_name, me);
  tab = "round";
  ui = { pts: null, editing: false, justSent: false };
  showMain();
  maybeIntro(true);
}

// ---------- main rendering ----------
function renderIfChanged(id, sig, build) {
  if (panelSigs[id] === sig) return;
  panelSigs[id] = sig;
  const panel = $(id);
  panel.replaceChildren(...build().flat(Infinity).filter(Boolean));
}

function renderAll() {
  if (!S || !me || $("main").hidden) return;
  const m = model();
  $("gameName").textContent = S.game_name || "Euchre";
  $("roundLine").textContent = m.round
    ? `Round ${m.round} · ${m.inCount} of ${m.expCount} scores in`
    : "Waiting for the first round";
  $("meName").textContent = me;
  $("meInitial").textContent = me.charAt(0).toUpperCase();
  $("lonerBtn").disabled = !m.playing;

  for (const b of document.querySelectorAll(".tab[data-tab]")) b.classList.toggle("on", b.dataset.tab === tab);
  for (const t of ["round", "standings", "history", "stats"]) $("tab-" + t).hidden = t !== tab;

  const base = [me, m.round, JSON.stringify(m.subs), JSON.stringify(S.players), JSON.stringify(m.loners), m.current.length];
  renderIfChanged("tab-round", JSON.stringify([base, ui, facts]), () => roundPanel(m));
  renderIfChanged("tab-standings", JSON.stringify(base), () => standingsPanel(m));
  renderIfChanged("tab-history", JSON.stringify([base, (S.score_history || []).length]), () => historyPanel(m));
  renderIfChanged("tab-stats", JSON.stringify(facts), () => statsPanel());
  if (ui.justSent) ui.justSent = false;
}

function lonersCard(m) {
  if (!m.loners.length) return null;
  return h("section", { class: "card loners" },
    h("div", { class: "eyebrow red", text: "LONERS THIS ROUND" }),
    m.loners.map((l) => h("div", { class: "loner-row" },
      h("span", { class: "loner-ic" }, personIcon("#D7372F", 16)),
      h("div", null,
        h("div", { class: "l1", text: `${norm(l.player) === norm(me) ? "You" : l.player} snagged 4 points at Table ${l.table}` }),
        (l.vs || []).length ? h("div", { class: "l2", text: "vs " + teamLabel(l.vs) }) : null))));
}
function factCard(f) {
  if (!f) return null;
  return h("section", { class: "card fact" }, h("span", { class: "big", text: f.big }),
    h("div", null, h("div", { class: "eyebrow red", text: (f.tag || "").toUpperCase() }), h("div", { class: "txt", text: f.text })));
}

function roundPanel(m) {
  if (!m.round || !m.current.length) {
    return [h("section", { class: "card pad" },
      h("div", { class: "break-title", text: "Hang tight" }),
      h("div", { class: "break-sub", text: "The host hasn't started the first round yet. This screen updates by itself." }))];
  }
  if (m.sitting) return sittingPanel(m);
  if (!m.seat) {
    return [h("section", { class: "card pad" },
      h("div", { class: "break-title", text: "You're not in this round" }),
      h("div", { class: "break-sub", text: "If that's wrong, tap your name at the top to pick again, or ask the host." }))];
  }

  const { table, team, opp } = m.seat;
  const partner = team.find((n) => norm(n) !== norm(me));
  const mySub = subFor(m.subs, me);
  const oppSub = opp.length ? subFor(m.subs, opp[0]) ?? subFor(m.subs, opp[1]) : undefined;
  const seats = [...team, ...opp];
  const tableIn = seats.filter((n) => subFor(m.subs, n) !== undefined).length;
  const sent = mySub !== undefined && !ui.editing;

  const teamCard = h("section", { class: "card pad" },
    h("div", { class: "chip-row" },
      h("button", { class: "table-chip", "aria-label": `Table ${table}. Show the round intro again`, onclick: () => playIntro(m, false) }, `TABLE ${table}`),
      h("span", { class: "chip-note", text: `Round ${m.round} · you're playing` })),
    h("div", { class: "vs-grid" },
      h("div", { class: "team mine" },
        h("div", { class: "eyebrow", text: "YOUR TEAM" }),
        h("div", { class: "team-names" }, me, h("br"), partner ? "& " + partner : ""),
        h("div", { class: "team-status " + (mySub !== undefined ? "ok" : "go"), text: mySub !== undefined ? `✓ Sent ${mySub} pts` : "Your turn to score" })),
      h("div", { class: "vs", text: "VS" }),
      h("div", { class: "team" },
        h("div", { class: "eyebrow", text: "OPPONENTS" }),
        h("div", { class: "team-names" }, opp[0] || "No one", opp[1] ? h("br") : null, opp[1] ? "& " + opp[1] : ""),
        h("div", { class: "team-status " + (oppSub !== undefined ? "ok" : ""), text: oppSub !== undefined ? `✓ Sent ${oppSub} pts` : "Waiting…" }))),
    h("div", { class: "dots" },
      seats.map((n) => h("span", { class: "dot" + (subFor(m.subs, n) !== undefined ? " ok" : ""), title: n })),
      h("span", { class: "dots-note", text: `${tableIn} of ${seats.length} scores in · you have ${m.myScore} pts (${ordinal(m.myRank)})` })));

  let scoreCard;
  if (!sent) {
    scoreCard = h("section", { class: "card pad score-card" },
      h("h2", { text: "How many points did your team get?" }),
      h("p", { text: partner ? `${partner}'s score is filled in too.` : "Pick your team's points for this round." }),
      h("div", { class: "chips" }, Array.from({ length: 11 }, (_, n) => h("button", {
        class: "pt" + (ui.pts === n ? " on" : ""), "aria-label": `${n} points`, "aria-pressed": ui.pts === n ? "true" : "false",
        onclick: () => { ui.pts = n; renderAll(); },
      }, String(n)))),
      h("button", { class: "primary-btn", disabled: ui.pts === null, onclick: submitPoints },
        ui.pts === null ? "Pick your points" : `Submit ${ui.pts} points`),
      ui.editing ? h("button", { class: "plain-btn", onclick: () => { ui.editing = false; ui.pts = null; renderAll(); } }, `Keep ${mySub} points`) : null);
  } else {
    const waitingOn = oppSub === undefined && opp.length ? `Waiting on ${teamLabel(opp)}.` : "Both teams are in. Waiting for the next round.";
    scoreCard = h("section", { class: "card sent-card" + (ui.justSent ? " animate" : "") },
      h("div", { class: "check" }, h("span", { class: "ripple" }),
        h("div", { class: "disc" }, svg('<svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="#FFFFFF" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>'))),
      h("div", { class: "sent-title", text: `${mySub} points sent` }),
      h("div", { class: "sent-sub", text: (partner ? `Sent for you and ${partner}. ` : "") + waitingOn }),
      h("button", { class: "ghost-btn", onclick: () => { ui.editing = true; ui.pts = mySub; renderAll(); } }, "Change score"));
  }
  // the loners card already covers loners, so show the first other fact here
  return [teamCard, scoreCard, lonersCard(m), factCard(facts.find((f) => f.tag !== "Loner"))];
}

function sittingPanel(m) {
  const after = m.avg === null ? "–" : "≈" + (m.myScore + m.avg);
  const main = h("section", { class: "card pad" },
    h("div", { class: "chip-row" },
      h("button", { class: "table-chip sit", "aria-label": "Sitting out. Show the round intro again", onclick: () => playIntro(m, false) }, "SIT OUT"),
      h("span", { class: "chip-note", text: `Round ${m.round} · you're on a break` })),
    h("div", { class: "break-row" },
      h("div", { class: "break-ic", "aria-hidden": "true", text: "☕" }),
      h("div", null, h("div", { class: "break-title", text: `Take a break, ${me}` }),
        h("div", { class: "break-sub", text: "You'll get this round's average score. Nothing to enter." }))),
    h("div", { class: "two-up" },
      h("div", null, h("div", { class: "eyebrow", text: "ROUND AVERAGE" }),
        h("div", { class: "big-num" }, m.avg === null ? "–" : String(m.avg), " ", h("small", { text: m.avg === null ? "no scores yet" : "pts so far" }))),
      h("div", null, h("div", { class: "eyebrow", text: "YOU AFTER" }),
        h("div", { class: "big-num" }, after, " ", h("small", { text: `from ${m.myScore}` })))),
    h("div", { class: "small-note", text: `Average of the ${m.inCount} score${m.inCount === 1 ? "" : "s"} in so far. Final when the round ends.` }));

  const tables = h("section", { class: "card", style: "padding:6px 6px 8px" },
    h("div", { class: "list-head" }, h("h2", { text: `Round ${m.round} tables` }), h("span", { text: `${m.inCount} of ${m.expCount} in` })),
    m.tables.map((t, i) => {
      const seats = t.flat();
      const k = seats.filter((n) => subFor(m.subs, n) !== undefined).length;
      return h("div", { class: "trow" },
        h("span", { class: "tnum", text: String(i + 1) }),
        h("div", { class: "tteams" }, h("b", { text: (t[0] || []).join(" & ") }), t[1] ? h("span", { text: "vs " + t[1].join(" & ") }) : null),
        h("span", { class: "tag " + (k === seats.length ? "ok" : k ? "" : "no"), text: `${k}/${seats.length}` }));
    }));

  const back = h("section", { class: "card fact" }, h("span", { class: "big", text: "R" + (m.round + 1) }),
    h("div", null, h("div", { class: "eyebrow red", text: "BACK IN NEXT ROUND" })));
  return [main, tables, lonersCard(m), back];
}

function standingsPanel(m) {
  const out = [h("h2", { text: "Standings" })];
  if (m.round && m.expCount) {
    const waiting = m.standings.filter((r) => r.status === "out");
    out.push(h("section", { class: "card pad" },
      h("div", { style: "display:flex;align-items:baseline;justify-content:space-between" },
        h("span", { class: "eyebrow", text: `ROUND ${m.round} SCORES IN` }), h("b", { text: `${m.inCount}/${m.expCount}` })),
      h("div", { class: "bar" }, h("div", { style: `width:${Math.round((m.inCount / m.expCount) * 100)}%` })),
      waiting.length
        ? [h("div", { class: "small-note", style: "font-weight:600", text: "Still waiting on" }),
           h("div", { class: "waiting" }, waiting.map((r) => norm(r.name) === norm(me)
             ? h("span", { class: "me", text: "You" }) : h("span", { text: r.name })))]
        : h("div", { class: "small-note", style: "font-weight:600;color:#15803D", text: "Every score is in." })));
  }
  const tags = { in: ["ok", "✓ In"], out: ["no", "✕ In"], break: ["", "Break"] };
  out.push(h("div", { class: "card rows" },
    h("div", { class: "rows-head" }, h("span", { style: "width:28px", text: "#" }), h("span", { style: "flex:1", text: "PLAYER" }),
      h("span", { style: "width:34px;text-align:right", text: "PTS" }), m.expCount ? h("span", { style: "width:50px;text-align:right", text: "ROUND" }) : null),
    m.standings.map((r) => {
      const isMe = norm(r.name) === norm(me);
      const t = r.status ? tags[r.status] : null;
      return h("div", { class: "srow" + (isMe ? " me" : "") },
        h("span", { class: "rank" + (r.rank <= 3 && r.score > 0 ? " top" : ""), text: String(r.rank) }),
        h("span", { class: "sname", text: isMe ? r.name + " (you)" : r.name }),
        h("span", { class: "spts", text: String(r.score) }),
        t ? h("span", { class: "sst" }, h("span", { class: "tag " + t[0], text: t[1] })) : null);
    })));
  return out;
}

function historyPanel(m) {
  const rounds = S.round_history || [];
  const byRound = {};
  for (const e of S.score_history || []) byRound[Number(e.round)] = e.scores || {};
  const first = rounds.findIndex((teams) => !!seatIn(teams, me));
  const rows = [];
  let wins = 0, best = null, missing = false;
  if (first >= 0) {
    for (let i = rounds.length - 1; i >= first; i--) {
      const rn = i + 1;
      const isNow = rn === m.round;
      const seat = seatIn(rounds[i], me);
      const scores = byRound[rn];
      if (!seat) {
        let pts = "–";
        if (isNow && m.avg !== null) pts = "≈" + m.avg;
        else if (scores) {
          const v = Object.values(scores).map(Number);
          if (v.length) pts = "≈" + Math.round(v.reduce((a, b) => a + b, 0) / v.length);
        }
        rows.push({ rn, t: "–", l1: "Sitting out", l2: "Gets the round average", pts, tag: isNow ? ["now", "Now"] : ["", "Break"], now: isNow });
        continue;
      }
      const partner = seat.team.find((n) => norm(n) !== norm(me));
      const row = { rn, t: "T" + seat.table, l1: partner ? "with " + partner : "on your own", l2: seat.opp.length ? "vs " + seat.opp.join(" & ") : "", now: isNow };
      if (isNow) {
        const mine = subFor(m.subs, me);
        row.pts = mine === undefined ? "–" : mine;
        row.tag = mine === undefined ? ["now", "Now"] : ["ok", "Sent"];
      } else if (scores) {
        const mine = subFor(scores, me) ?? (partner ? subFor(scores, partner) : undefined);
        const theirs = seat.opp.length ? subFor(scores, seat.opp[0]) ?? subFor(scores, seat.opp[1]) : undefined;
        row.pts = mine === undefined ? "–" : mine;
        if (mine !== undefined && theirs !== undefined) {
          const won = mine > theirs;
          if (won) wins++;
          row.tag = [won ? "ok" : "", `${won ? "W" : mine === theirs ? "T" : "L"} ${mine}–${theirs}`];
        } else row.tag = ["", "Played"];
        if (mine !== undefined && (!best || mine > best.pts)) best = { rn, pts: mine };
      } else {
        missing = true;
        row.pts = "–";
        row.tag = ["", "Played"];
      }
      rows.push(row);
    }
  }
  const played = rows.filter((r) => !r.now && r.t !== "–").length;
  return [
    h("h2", { text: "Your rounds" }),
    h("section", { class: "sum3" },
      h("div", { class: "card" }, h("div", { class: "eyebrow", text: "TOTAL" }), h("div", { class: "big-num", text: String(m.myScore) })),
      h("div", { class: "card" }, h("div", { class: "eyebrow", text: "WINS" }), h("div", { class: "big-num" }, String(wins), " ", h("small", { text: "of " + played }))),
      h("div", { class: "card" }, h("div", { class: "eyebrow", text: "BEST" }), h("div", { class: "big-num", text: best ? "R" + best.rn : "–" }))),
    rows.length
      ? h("div", { class: "card rows" }, rows.map((r) => h("div", { class: "hrow" + (r.now ? " now" : "") },
          h("div", { class: "hround" }, h("b", { text: "R" + r.rn }), h("span", { text: r.t })),
          h("div", { class: "hmid" }, h("div", { class: "l1", text: r.l1 }), h("div", { class: "l2", text: r.l2 })),
          h("div", { class: "hright" }, h("b", { text: String(r.pts) }), h("span", { class: "tag " + r.tag[0], text: r.tag[1] })))))
      : h("section", { class: "card pad muted", text: "Your rounds show up here once you've played one." }),
    h("p", { class: "center-note", text: "Points are your team's score that round." + (missing ? " Some early rounds were played before scores were saved." : "") }),
  ];
}

function statsPanel() {
  const list = facts.length ? facts : [{ big: "★", tag: "Live stats", text: "Fun facts show up here as rounds are played" }];
  return [h("h2", { text: "Live stats" }), list.map(factCard)];
}

// ---------- actions ----------
function toast(text, error) {
  const t = $("toast");
  t.textContent = text;
  t.classList.toggle("err", !!error);
  t.hidden = false;
  clearTimeout(toast._t);
  toast._t = setTimeout(() => { t.hidden = true; }, 3500);
}

async function postJSON(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const js = await r.json().catch(() => ({}));
  if (!r.ok || js.success === false) throw new Error(js.error || "The host didn't accept that.");
  return js;
}

let submitting = false;
async function submitPoints() {
  if (submitting || ui.pts === null || !me) return;
  submitting = true;
  try {
    await postJSON("/submit_team", { player: me, points: ui.pts });
    ui = { pts: null, editing: false, justSent: true };
    await poll();
  } catch (e) {
    toast("Couldn't send your score: " + e.message, true);
  } finally {
    submitting = false;
  }
}

function openSheet() {
  if (!S || !me) return;
  const m = model();
  if (!m.playing) return;
  sheetWho = null;
  $("sheetEyebrow").textContent = `TABLE ${m.seat.table} · ROUND ${m.round}`;
  const partner = m.seat.team.find((n) => norm(n) !== norm(me));
  const people = [[me, "You"]];
  if (partner) people.push([partner, "Your partner"]);
  for (const o of m.seat.opp) people.push([o, "Opponent"]);
  const grid = $("sheetPeople");
  const draw = () => {
    grid.replaceChildren(...people.map(([name, role]) => h("button", {
      class: "person" + (sheetWho === name ? " on" : ""), "aria-pressed": sheetWho === name ? "true" : "false",
      onclick: () => { sheetWho = name; draw(); },
    }, h("b", { text: name }), h("span", { text: role }))));
    $("sheetSend").disabled = !sheetWho;
    $("sheetSend").textContent = sheetWho ? "Tell everyone" : "Tap who made it";
  };
  draw();
  $("sheet").hidden = false;
}
function closeSheet() { $("sheet").hidden = true; }

async function sendLoner() {
  if (!sheetWho || !me) return;
  $("sheetSend").disabled = true;
  try {
    const js = await postJSON("/loner", { reporter: me, player: sheetWho });
    closeSheet();
    if (js.loner) {
      if (seenLoners) seenLoners.add(js.loner.id);
      if (js.duplicate) toast("Already reported. Everyone got the alert.");
      else showLonerAlert(js.loner, true);
    }
    poll();
  } catch (e) {
    $("sheetSend").disabled = false;
    toast("Couldn't send the loner: " + e.message, true);
  }
}

// ---------- loner alert ----------
function showLonerAlert(l, loud) {
  const who = norm(l.player) === norm(me) ? "You snag" : l.player + " snags";
  const wrap = h("div", { class: "alert-wrap" },
    h("div", { class: "alert-flash" }),
    h("div", { class: "alert", role: "alert" },
      h("div", { class: "alert-in" },
        h("span", { class: "alert-ic" }, personIcon("#D7372F", 28)),
        h("div", { style: "flex:1;min-width:0" },
          h("div", { class: "k", text: "LONER!" }),
          h("div", { class: "h", text: `${who} 4 points at Table ${l.table}!` }),
          (l.vs || []).length ? h("div", { class: "v", text: "vs " + teamLabel(l.vs) }) : null)),
      h("div", { class: "alert-bar" }, h("div"))));
  const remove = () => wrap.remove();
  wrap.querySelector(".alert").addEventListener("click", remove);
  setTimeout(remove, 7200);
  $("alertLayer").appendChild(wrap);
  if (loud) { chime("loner"); buzz([120, 60, 120, 60, 300]); }
}

// ---------- new-round intro ----------
let introTimers = [];
function playIntro(m, loud) {
  clearIntro();
  tab = "round";
  renderAll();
  $("body").scrollTop = 0;
  const sit = m.sitting;
  const seat = m.seat;
  let move = null;
  if (!sit && seat) {
    if (m.prev) move = h("div", { class: "intro-move" }, `Table ${m.prev.table} `, h("span", { class: "arrow", text: "→" }), " ", h("b", { text: `Table ${seat.table}` }));
    else if ((S.round_history || []).length > 1) move = h("div", { class: "intro-move" }, "Back from a break ", h("span", { class: "arrow", text: "→" }), " ", h("b", { text: `Table ${seat.table}` }));
  }
  const partner = seat ? seat.team.find((n) => norm(n) !== norm(me)) : null;
  const pill = h("div", { class: "intro-pill" + (sit ? " sit" : ""), text: sit ? "SIT OUT" : `TABLE ${seat.table}` });
  const overlay = h("div", { class: "intro", role: "dialog", "aria-label": "New round" },
    h("div", { class: "intro-top" }, h("div", { class: "k", text: `ROUND ${m.round} IS UP` }), h("div", { class: "h", text: sit ? "You're sitting out" : "Head to your table" })),
    h("div", { class: "intro-pill-wrap" }, h("div", { class: "intro-ring" + (sit ? " sit" : "") }), pill),
    h("div", { class: "intro-late" },
      sit ? [h("div", { class: "intro-move", text: "☕ Take a break" }), h("div", { class: "w", text: "You'll get the round's average" }), h("div", { class: "v", text: `Back in for Round ${m.round + 1}` })]
          : [move, h("div", { class: "w", text: partner ? "With " + partner : "Playing on your own" }), seat.opp.length ? h("div", { class: "v", text: "vs " + seat.opp.join(" & ") }) : null]),
    h("div", { class: "intro-skip", text: "Tap to skip" }));
  overlay.addEventListener("click", clearIntro);
  $("introLayer").appendChild(overlay);
  if (loud) { chime("round"); buzz([200, 100, 200, 100, 400]); }
  if (pill.animate && !reduceMotion) {
    pill.animate([{ transform: "scale(.55)", opacity: 0 }, { transform: "scale(1.07)", opacity: 1, offset: 0.65 }, { transform: "scale(1)", opacity: 1 }],
      { duration: 650, easing: "ease-out", fill: "both" });
  }
  const hold = reduceMotion ? 3000 : 6400;
  introTimers.push(setTimeout(() => {
    overlay.classList.add("leaving");
    const chip = document.querySelector("#tab-round .table-chip");
    if (chip && pill.animate && !reduceMotion) {
      const a = pill.getBoundingClientRect(), b = chip.getBoundingClientRect();
      const dx = b.left + b.width / 2 - (a.left + a.width / 2);
      const dy = b.top + b.height / 2 - (a.top + a.height / 2);
      const s = b.width / a.width;
      pill.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${dx}px, ${dy}px) scale(${s})`, opacity: 1, offset: 0.92 },
        { transform: `translate(${dx}px, ${dy}px) scale(${s})`, opacity: 0 }], { duration: 1150, easing: "cubic-bezier(.6,0,.25,1)", fill: "forwards" });
      overlay.animate([{ backgroundColor: "rgba(28,25,23,1)" }, { backgroundColor: "rgba(28,25,23,0)" }], { duration: 1000, easing: "ease-in-out", fill: "forwards" });
      introTimers.push(setTimeout(clearIntro, 1200));
    } else {
      overlay.style.transition = "opacity .4s"; overlay.style.opacity = "0";
      introTimers.push(setTimeout(clearIntro, 450));
    }
  }, hold));
}
function clearIntro() {
  introTimers.forEach(clearTimeout);
  introTimers = [];
  $("introLayer").replaceChildren();
}

// The intro plays (with chime + buzz) the first time this phone sees a round, whenever that is.
// Only loner alerts are limited to events happening right now.
function maybeIntro() {
  if (!S || !me || $("main").hidden) return;
  const m = model();
  if (!m.round || !(m.playing || m.sitting)) return;
  if (introSeen(S.game_name, me) >= m.round) return;
  markIntro(S.game_name, me, m.round);
  playIntro(m, true);
}

// ---------- polling ----------
async function fetchFacts() {
  try {
    const r = await fetch("/facts", { cache: "no-store" });
    if (r.ok) facts = (await r.json()).facts || [];
  } catch (e) { /* keep the last facts */ }
}

async function poll() {
  let next;
  try {
    const r = await fetch("/state", { cache: "no-store" });
    if (!r.ok) throw new Error(String(r.status));
    next = await r.json();
    $("offline").hidden = true;
  } catch (e) {
    $("offline").hidden = false;
    return;
  }

  if (next.game_name !== gameName) {      // first load or the host switched games
    gameName = next.game_name;
    seenLoners = null;
    me = savedPlayer(gameName);
    ui = { pts: null, editing: false, justSent: false };
  }
  S = next;
  if (me && !(S.players || {})[me]) {   // saved name isn't in this game (or was removed): ask again
    const match = Object.keys(S.players || {}).find((n) => norm(n) === norm(me));
    me = match || null;
  }

  const sig = JSON.stringify([S.round, S.current_round_submissions, S.players, (S.loners || []).length, (S.score_history || []).length]);
  if (sig !== factsSig) { factsSig = sig; await fetchFacts(); }

  // Loner alerts: only for loners reported while this page is open, and only if fresh.
  const loners = S.loners || [];
  if (seenLoners === null) seenLoners = new Set(loners.map((l) => l.id));
  else {
    for (const l of loners) {
      if (seenLoners.has(l.id)) continue;
      seenLoners.add(l.id);
      if (me && pageVisible() && isFresh(l.at) && !$("main").hidden) showLonerAlert(l, true);
    }
  }

  if (!me) {
    if ($("welcome").hidden) showWelcome(); else renderWelcome();
    return;
  }
  if ($("main").hidden && $("welcome").hidden) showMain();
  if (!$("welcome").hidden) { renderWelcome(); return; }
  renderAll();
  maybeIntro();
}

function schedule() {
  clearInterval(pollTimer);
  if (pageVisible()) pollTimer = setInterval(poll, POLL_MS);
}

document.addEventListener("DOMContentLoaded", () => {
  ["pointerdown", "touchstart", "keydown"].forEach((ev) => document.addEventListener(ev, unlockAudio, { passive: true }));
  $("whoSearch").addEventListener("input", renderWelcome);
  $("pickBtn").addEventListener("click", confirmPick);
  $("welcomeCancel").addEventListener("click", showMain);
  $("switchBtn").addEventListener("click", showWelcome);
  for (const b of document.querySelectorAll(".tab[data-tab]")) {
    b.addEventListener("click", () => { tab = b.dataset.tab; renderAll(); $("body").scrollTop = 0; });
  }
  $("lonerBtn").addEventListener("click", openSheet);
  $("sheetBackdrop").addEventListener("click", closeSheet);
  $("sheetCancel").addEventListener("click", closeSheet);
  $("sheetSend").addEventListener("click", sendLoner);
  document.addEventListener("visibilitychange", () => { schedule(); if (pageVisible()) poll(); });
  poll();
  schedule();
});
