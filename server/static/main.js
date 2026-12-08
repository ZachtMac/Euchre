// ...existing code...
const STATE_URL = "/state";
const SCORES_URL = "/scores";
const SUBMIT_URL = "/submit_round";

const STORAGE_KEY = "euchre_last_player_v1"; // versioned key in case format changes later

const el = (id) => document.getElementById(id);
const showResult = (msg, ok = false) => {
  const r = el("result");
  if (!r) return;
  r.innerText = msg;
  r.style.color = ok ? "#10b981" : "#f87171"; // green / red
};

let LATEST_STATE = null;
let ACTIVE_PLAYER = null; // currently-selected player name
let dropdownActive = false; // tracks if user is interacting with dropdown
let refreshTimer = null;

async function fetchState() {
  try {
    const r = await fetch(STATE_URL, { cache: "no-store" });
    if (!r.ok) return null;
    const s = await r.json();
    LATEST_STATE = s;
    return s;
  } catch (e) {
    return null;
  }
}

function saveLastPlayer(gameName, playerName) {
  try {
    if (!gameName) return;
    const obj = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    obj[gameName] = playerName || "";
    localStorage.setItem(STORAGE_KEY, JSON.stringify(obj));
  } catch (e) { /* ignore storage errors */ }
}

function getLastPlayer(gameName) {
  try {
    if (!gameName) return null;
    const obj = JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    return obj[gameName] || null;
  } catch (e) { return null; }
}

function normalize(name) {
  return (name || "").toString().trim().toLowerCase();
}

function renderPlayerList(state) {
  const container = el("playerList");
  const previousSelection = ACTIVE_PLAYER || getLastPlayer(state?.game_name) || "";

  container.innerHTML = "";
  const players = state?.players || {};
  const names = Object.keys(players);
  if (!names.length) {
    container.innerText = "No players yet";
    return;
  }

  const expected = (state?.current_round_expected || []).map(n => normalize(n));
  const submissions = state?.current_round_submissions || {};

  const select = document.createElement("select");
  select.id = "playerSelect";
  select.className = "player-select";

  // Pause refresh when dropdown is focused/open
  select.addEventListener("focus", () => { dropdownActive = true; });
  select.addEventListener("blur", () => { 
    dropdownActive = false; 
    // After blur, immediately refresh UI in case state changed while paused
    setTimeout(refreshUI, 10);
  });

  // placeholder option
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.innerText = "Select your name";
  select.appendChild(placeholder);

  for (const n of names) {
    const opt = document.createElement("option");
    const isSitting = expected.length > 0 && !expected.includes(normalize(n));
    let label = n;
    if (isSitting) label += " (sitting)";
    if (submissions && submissions[n] !== undefined) label += ` — ${submissions[n]} submitted`;
    opt.value = n;
    opt.innerText = label;

    // Make the option text green if this player has already submitted.
    // Note: option styling is browser-dependent but works in many modern browsers.
    if (submissions && submissions[n] !== undefined) {
      opt.style.color = "#10b981"; // emerald / green
    }

    select.appendChild(opt);
  }

  select.addEventListener("change", () => {
    const val = select.value;
    if (val) {
      onPlayerClicked(val);
    } else {
      // clear selection
      ACTIVE_PLAYER = null;
      saveLastPlayer(state?.game_name, "");
      clearSelectedCard();
      validateForm();
    }
  });

  container.appendChild(select);

  // restore/keep previous selection without re-triggering the click handler
  if (previousSelection && names.includes(previousSelection)) {
    select.value = previousSelection;
    ACTIVE_PLAYER = previousSelection;
  } else {
    ACTIVE_PLAYER = null;
  }
}

function clearSelectedCard() {
  const selContainer = el("selectedPlayers");
  if (selContainer) selContainer.innerHTML = "";
}

function renderSelectedCard(playerName, state) {
  const selContainer = el("selectedPlayers");
  if (!selContainer) return;

  // Always clear previous card(s) before rendering new one
  selContainer.innerHTML = "";

  let card = document.createElement("div");
  card.className = "selected-card";
  card.dataset.player = playerName;

  const title = document.createElement("div");
  title.className = "selected-card-title";
  title.innerText = playerName;
  card.appendChild(title);

  const details = document.createElement("div");
  details.className = "selected-card-details";
  card.appendChild(details);

  selContainer.appendChild(card);

  // fill details: score, table number, teammate
  const players = state?.players || {};
  const score = (players[playerName] && players[playerName].score) || 0;

  const last_round_teams = state?.round_history && state.round_history.length ? state.round_history[state.round_history.length - 1] : [];
  let tableIndex = null;
  let teammate = null;
  for (let i = 0; i < last_round_teams.length; i++) {
    const team = last_round_teams[i];
    if (Array.isArray(team) && team.length === 2) {
      if (normalize(team[0]) === normalize(playerName)) {
        teammate = team[1];
        tableIndex = Math.floor(i / 2) + 1;
        break;
      } else if (normalize(team[1]) === normalize(playerName)) {
        teammate = team[0];
        tableIndex = Math.floor(i / 2) + 1;
        break;
      }
    }
  }

  const scoreEl = document.createElement("div");
  scoreEl.innerText = `Score: ${score}`;
  details.appendChild(scoreEl);

  const tableEl = document.createElement("div");
  tableEl.innerText = tableIndex ? `Table: ${tableIndex}` : "Table: —";
  details.appendChild(tableEl);

  const mateEl = document.createElement("div");
  mateEl.innerText = teammate ? `Teammate: ${teammate}` : "Teammate: —";
  details.appendChild(mateEl);

  // Visual highlight for active selected
  card.classList.add("active");
}

function onPlayerClicked(name) {
  ACTIVE_PLAYER = name;
  if (LATEST_STATE && LATEST_STATE.game_name) saveLastPlayer(LATEST_STATE.game_name, name);
  renderSelectedCard(name, LATEST_STATE || {});
  validateForm();
}

function renderBoard(state) {
  const board = el("board");
  board.innerHTML = "";
  const players = state?.players || {};
  const submissions = state?.current_round_submissions || {};
  const expected = (state?.current_round_expected || []).map(n => normalize(n));

  const rows = Object.entries(players).sort((a,b)=> (b[1].score||0) - (a[1].score||0));
  for (const [name, info] of rows) {
    const card = document.createElement("div");
    card.className = "player-card";

    const left = document.createElement("div");
    const pname = document.createElement("div");
    pname.className = "player-name";

    const isSitting = expected.length > 0 && !expected.includes(normalize(name));
    pname.innerText = isSitting ? `${name} (sitting)` : name;

    const meta = document.createElement("div");
    meta.style.color = "var(--muted)";
    meta.style.fontSize = "13px";

    // Build meta as HTML so we can style the 'submitted' part green.
    // This is safe because the server-controlled values are player names and numeric scores.
    let metaHtml = `sit-outs: ${info.sit_outs || 0}`;
    if (submissions && submissions[name] !== undefined) {
      // Wrap 'submitted: X' in a green span
      metaHtml += ` — <span style="color:#10b981; font-weight:700;">submitted: ${submissions[name]}</span>`;
    }
    meta.innerHTML = metaHtml;

    left.appendChild(pname);
    left.appendChild(meta);

    const right = document.createElement("div");
    right.className = "player-score";
    right.innerText = info.score || 0;

    card.appendChild(left);
    card.appendChild(right);
    board.appendChild(card);
  }
}

function setHeader(state) {
  el("gameName").innerText = state?.game_name || "—";
  const expected = state?.current_round_expected || [];
  const submissions = state?.current_round_submissions || {};
  const submittedCount = Object.keys(submissions || {}).length;
  el("roundInfo").innerText = `Round ${state?.round || 0} — ${submittedCount}/${expected.length} submitted`;
}

async function refreshUI() {
  // If dropdown is open, skip this refresh
  if (dropdownActive) return;

  const state = await fetchState();
  if (!state) {
    showResult("Unable to reach server. Make sure it's running.", false);
    return;
  }
  renderPlayerList(state);
  renderBoard(state);
  setHeader(state);
  if (ACTIVE_PLAYER) renderSelectedCard(ACTIVE_PLAYER, state);
  showResult("Ready", true);
  validateForm();
}

function validatePointsValue(v) {
  if (v === "" || v === null || v === undefined) return false;
  const n = Number(v);
  if (!Number.isFinite(n)) return false;
  if (!Number.isInteger(n)) return false;
  if (n < 0 || n > 10) return false;
  return true;
}

function validateForm() {
  const pts = el("points").value;
  const okBasic = ACTIVE_PLAYER && validatePointsValue(pts);

  let ok = okBasic;
  if (okBasic && LATEST_STATE) {
    const expected = (LATEST_STATE.current_round_expected || []).map(x => normalize(x));
    if (expected.length > 0) {
      ok = expected.includes(normalize(ACTIVE_PLAYER));
    } else {
      ok = true;
    }
  }

  el("submitBtn").disabled = !ok;
  if (!ok) {
    if (!ACTIVE_PLAYER) showResult("Select your name above to select yourself.");
    else if (el("points").value === "") showResult("Enter points (0–10).");
    else if (!validatePointsValue(el("points").value)) showResult("Points must be a whole number 0–10.");
    else showResult("Selected player is not expected to submit this round (sit-out).");
  } else {
    showResult("Ready", true);
  }
}

async function submitScore() {
  const player = ACTIVE_PLAYER;
  const ptsRaw = el("points").value;
  if (!player) { showResult("Select a player."); return; }
  if (!validatePointsValue(ptsRaw)) { showResult("Points must be a whole number 0–10."); return; }

  const points = Number(ptsRaw);

  if (LATEST_STATE) {
    const expected = (LATEST_STATE.current_round_expected || []).map(x => normalize(x));
    if (expected.length > 0 && !expected.includes(normalize(player))) {
      showResult("You are not expected to submit this round (sit-out).", false);
      return;
    }
  }

  const payload = { player, points };

  try {
    el("submitBtn").disabled = true;
    showResult("Submitting...", true);

    // Primary submission for selected player
    const r = await fetch(SUBMIT_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });

    const json = await r.json().catch(()=>({}));

    if (!r.ok) {
      const err = json.error || JSON.stringify(json);
      showResult("Server rejected: " + err);
      return;
    }

    // refresh state so teammate lookup uses freshest info
    const state = await fetchState();
    saveLastPlayer(state?.game_name, player);

    // Find teammate from the last round pairing (if any)
    const last_round_teams = state?.round_history && state.round_history.length ? state.round_history[state.round_history.length - 1] : [];
    let teammate = null;
    for (let i = 0; i < last_round_teams.length; i++) {
      const team = last_round_teams[i];
      if (Array.isArray(team) && team.length === 2) {
        if (normalize(team[0]) === normalize(player)) {
          teammate = team[1];
          break;
        } else if (normalize(team[1]) === normalize(player)) {
          teammate = team[0];
          break;
        }
      }
    }

    // Attempt partner submission if a different teammate exists and is expected (or if no expected list)
    let partnerSubmitted = false;
    if (teammate && normalize(teammate) !== normalize(player)) {
      const expected = (state?.current_round_expected || []).map(x => normalize(x));
      const teammateExpected = (expected.length === 0) || expected.includes(normalize(teammate));

      if (teammateExpected) {
        const payload2 = { player: teammate, points };
        try {
          const r2 = await fetch(SUBMIT_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload2)
          });
          const json2 = await r2.json().catch(()=>({}));
          if (r2.ok) {
            partnerSubmitted = true;
            showResult(`Submitted ${points} for ${player} and ${teammate}`, true);
          } else {
            const err2 = json2.error || JSON.stringify(json2);
            // Primary succeeded; partner failed — surface both statuses
            showResult(`Submitted for ${player}. Partner ${teammate} failed: ${err2}`, false);
          }
        } catch (e) {
          showResult(`Submitted for ${player}. Network error when submitting for partner ${teammate}.`, false);
        }
      } else {
        // teammate exists but not expected to submit (sit-out)
        showResult(`Submitted ${points} for ${player}. Partner ${teammate} is not expected to submit; partner not submitted.`, true);
      }
    } else {
      // no teammate found or teammate is same as player
      showResult(`Submitted ${json.points ?? points} for ${json.player}`, true);
    }

    // final UI refresh
    await refreshUI();

    el("points").value = "";
    validateForm();
  } catch (e) {
    console.error(e);
    showResult("Network error while submitting.");
  } finally {
    el("submitBtn").disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  el("submitBtn").addEventListener("click", submitScore);
  el("points").addEventListener("input", validateForm);

  refreshUI();
  refreshTimer = setInterval(refreshUI, 3000);
});

window.refreshUI = refreshUI;
window.submitScore = submitScore;