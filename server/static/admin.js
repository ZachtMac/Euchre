// Admin page: enter or fix any team's points for the current round, adjust anyone's total,
// and start the next round. Reads GET /state every few seconds.
"use strict";
(() => {
  const $ = (id) => document.getElementById(id);
  const norm = (s) => (s || "").toString().trim().toLowerCase();
  let S = null;
  let openTeam = null;      // "round|firstPlayer" of the team whose picker is open
  let openPlayer = null;    // player whose total-adjust row is open
  let delta = 0;
  let lastSig = "";

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2).toLowerCase(), v);
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid === null || kid === undefined || kid === false) continue;
      el.appendChild(typeof kid === "string" || typeof kid === "number" ? document.createTextNode(String(kid)) : kid);
    }
    return el;
  }

  function toast(text, error) {
    const t = $("toast");
    t.textContent = text;
    t.classList.toggle("err", !!error);
    t.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { t.hidden = true; }, 3000);
  }

  async function post(url, body) {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const js = await r.json().catch(() => ({}));
    if (!r.ok || js.success === false) throw new Error(js.error || (js.missing ? "scores missing" : `HTTP ${r.status}`));
    return js;
  }

  function subFor(name) {
    const subs = (S && S.current_round_submissions) || {};
    for (const [k, v] of Object.entries(subs)) if (norm(k) === norm(name)) return v;
    return undefined;
  }

  // ---------- this round ----------
  function renderTables() {
    const q = norm($("search").value);
    const teams = (S.round_history || []).length ? S.round_history[S.round_history.length - 1] : [];
    const box = $("tables");
    box.replaceChildren();
    $("roundTitle").textContent = S.round ? `Round ${S.round}` : "No round yet";
    if (!teams.length) {
      box.appendChild(h("div", { class: "card table-card muted", text: "The first round hasn't started yet." }));
      $("sitting").textContent = "";
      return;
    }
    for (let i = 0; i < teams.length; i += 2) {
      const table = teams.slice(i, i + 2);
      const seats = table.flat();
      if (q && !seats.some((n) => norm(n).includes(q))) continue;
      const done = seats.filter((n) => subFor(n) !== undefined).length;
      const card = h("div", { class: "card table-card" },
        h("div", { class: "table-head" },
          h("span", { class: "tnum", text: `TABLE ${i / 2 + 1}` }),
          h("span", { class: "tstatus" + (done === seats.length ? " ok" : ""), text: done === seats.length ? "✓ All in" : `${done}/${seats.length} in` })));
      for (const team of table) card.append(...teamRow(team, q));
      box.appendChild(card);
    }
    if (!box.children.length) box.appendChild(h("div", { class: "card table-card muted", text: `No one called “${$("search").value.trim()}” is playing this round.` }));

    const expected = new Set((S.current_round_expected || []).map(norm));
    const sitting = Object.keys(S.players || {}).filter((n) => !expected.has(norm(n)));
    $("sitting").textContent = sitting.length ? `Sitting out: ${sitting.join(", ")}. They get the round's average automatically.` : "";
  }

  function teamRow(team, q) {
    const key = `${S.round}|${team[0]}`;
    const val = subFor(team[0]) ?? subFor(team[1]);
    const open = openTeam === key;
    const btn = h("button", {
      class: "team-btn" + (open ? " open" : "") + (q && team.some((n) => norm(n).includes(q)) ? " hit" : ""),
      "aria-expanded": open ? "true" : "false",
      onclick: () => { openTeam = open ? null : key; render(true); },
    }, h("span", { class: "names", text: team.join(" & ") }),
       h("span", { class: "val" + (val !== undefined ? " ok" : ""), text: val !== undefined ? `${val} pts` : "—" }));
    if (!open) return [btn];
    const picker = h("div", { class: "picker" },
      h("div", { class: "chips" }, Array.from({ length: 11 }, (_, n) => h("button", {
        class: "pt" + (val === n ? " on" : ""), "aria-label": `${n} points for ${team.join(" and ")}`,
        onclick: async () => {
          try {
            await post("/submit_team", { player: team[0], points: n });
            toast(`${team.join(" & ")}: ${n} points saved`);
            openTeam = null;
          } catch (e) { toast("Couldn't save: " + e.message, true); }
          poll(true);
        },
      }, String(n)))),
      h("div", { class: "picker-foot" },
        val !== undefined ? h("button", { class: "link", onclick: async () => {
          try { await post("/admin/clear_team", { player: team[0] }); toast(`Cleared ${team.join(" & ")}`); openTeam = null; }
          catch (e) { toast("Couldn't clear: " + e.message, true); }
          poll(true);
        } }, "Clear score") : h("span"),
        h("button", { class: "link grey", onclick: () => { openTeam = null; render(true); } }, "Close")));
    return [btn, picker];
  }

  // ---------- totals ----------
  function renderPlayers() {
    const q = norm($("search").value);
    const rows = Object.entries(S.players || {}).map(([name, p]) => ({ name, score: Number((p && p.score) || 0) }));
    rows.sort((a, b) => b.score - a.score || a.name.localeCompare(b.name));
    const box = $("players");
    box.replaceChildren();
    rows.forEach((r) => {
      if (q && !norm(r.name).includes(q)) return;
      const rank = 1 + rows.filter((o) => o.score > r.score).length;
      const open = openPlayer === r.name;
      box.appendChild(h("button", { class: "prow" + (open ? " open" : ""), "aria-expanded": open ? "true" : "false",
        onclick: () => { openPlayer = open ? null : r.name; delta = 0; render(true); } },
        h("span", { class: "rank", text: String(rank) }), h("span", { class: "pname", text: r.name }), h("span", { class: "pscore", text: String(r.score) })));
      if (open) box.appendChild(adjustRow(r));
    });
    if (!box.children.length) box.appendChild(h("div", { class: "muted", style: "padding:12px", text: "No matching players." }));
  }

  function adjustRow(r) {
    const input = h("input", { class: "delta", type: "number", inputmode: "numeric", value: String(delta), "aria-label": `Points to add to ${r.name}` });
    const save = h("button", { class: "save" });
    const note = h("div", { class: "muted" });
    const sync = () => {
      const d = Number.isInteger(delta) ? delta : 0;
      save.disabled = d === 0;
      save.textContent = d === 0 ? "Save" : d > 0 ? `Add ${d}` : `Take away ${-d}`;
      note.textContent = `New total: ${Math.max(0, r.score + d)} (now ${r.score})`;
    };
    input.addEventListener("input", () => { delta = parseInt(input.value, 10) || 0; sync(); });
    const step = (n) => () => { delta = (delta || 0) + n; input.value = String(delta); sync(); };
    save.addEventListener("click", async () => {
      if (!delta) return;
      try {
        const js = await post("/host/adjust_score", { player: r.name, delta });
        toast(`${r.name} now has ${js.score} points`);
        openPlayer = null; delta = 0;
      } catch (e) { toast("Couldn't save: " + e.message, true); }
      poll(true);
    });
    sync();
    return h("div", { class: "adjust" },
      h("button", { class: "step", "aria-label": "One less", onclick: step(-1) }, "−"), input,
      h("button", { class: "step", "aria-label": "One more", onclick: step(1) }, "+"), save, note);
  }

  // ---------- header + next round ----------
  function renderHeader() {
    const expected = S.current_round_expected || [];
    const inCount = expected.filter((n) => subFor(n) !== undefined).length;
    $("gameName").textContent = S.game_name || "Euchre";
    $("roundLine").textContent = S.round ? `Round ${S.round} · ${inCount} of ${expected.length} scores in` : "Waiting for the first round";
    $("progress").style.width = expected.length ? `${Math.round((inCount / expected.length) * 100)}%` : "0%";
    const missing = expected.length - inCount;
    $("nextNote").textContent = !S.round ? "" : missing ? `${missing} player${missing === 1 ? "" : "s"} still missing a score.` : "Every score is in.";
  }

  function render(force) {
    if (!S) return;
    const sig = JSON.stringify([S.round, S.current_round_submissions, S.players, S.round_history && S.round_history.length, $("search").value, openTeam, openPlayer]);
    if (!force && sig === lastSig) return;
    // don't redraw under someone typing a points adjustment
    if (!force && document.activeElement && document.activeElement.classList.contains("delta")) return;
    lastSig = sig;
    renderHeader();
    renderTables();
    renderPlayers();
  }

  async function poll(force) {
    try {
      const r = await fetch("/state", { cache: "no-store" });
      if (!r.ok) throw new Error();
      S = await r.json();
      $("offline").hidden = true;
      render(force === true);
    } catch (e) {
      $("offline").hidden = false;
    }
  }

  $("search").addEventListener("input", () => render(true));
  $("nextBtn").addEventListener("click", async () => {
    if (!S) return;
    const expected = S.current_round_expected || [];
    const missing = expected.filter((n) => subFor(n) === undefined);
    const msg = missing.length
      ? `${missing.length} player${missing.length === 1 ? " hasn't" : "s haven't"} got a score: ${missing.join(", ")}.\n\nStart the next round anyway? They get no points this round.`
      : `Start round ${(S.round || 0) + 1}?`;
    if (!confirm(msg)) return;
    $("nextBtn").disabled = true;
    try {
      const js = await post("/admin/next_round");
      toast(`Round ${js.round} started`);
      openTeam = null; openPlayer = null;
    } catch (e) { toast("Couldn't start the next round: " + e.message, true); }
    $("nextBtn").disabled = false;
    poll(true);
  });

  poll(true);
  setInterval(poll, 3000);
})();
