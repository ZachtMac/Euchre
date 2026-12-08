(() => {
  const nextBtn = document.getElementById("nextBtn");
  const status = document.getElementById("status");

  function setStatus(msg, isError) {
    status.textContent = msg;
    status.style.color = isError ? "crimson" : "#2a7";
  }

  async function getState() {
    try {
      const resp = await fetch("/state", { method: "GET", cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      return await resp.json();
    } catch (err) {
      return null;
    }
  }

  nextBtn.addEventListener("click", async () => {
    nextBtn.disabled = true;
    setStatus("Checking submissions...", false);

    try {
      const state = await getState();
      if (!state) {
        setStatus("Could not fetch server state.", true);
        nextBtn.disabled = false;
        return;
      }

      // current_round_expected lives on the GameState posted to /state
      const expected = (state.current_round_expected || []).map(s => (s || "").trim()).filter(Boolean);
      const submissions = state.current_round_submissions || {};
      const submitted_norm = new Set(Object.keys(submissions).map(k => (k || "").trim().toLowerCase()));

      // detect missing (preserve canonical expected casing for display)
      const missing = expected.filter(n => !submitted_norm.has((n || "").trim().toLowerCase()));

      let proceed = true;
      if (missing.length) {
        // ask the admin to confirm forcing the round
        const msg = `The following players have NOT submitted: ${missing.join(", ")}.\n\nProceed and force the next round (this will apply averages to sit-outs)?`;
        proceed = confirm(msg);
      }

      if (!proceed) {
        setStatus("Cancelled by admin.", false);
        nextBtn.disabled = false;
        return;
      }

      setStatus("Triggering next round...", false);

      const resp = await fetch("/admin/next_round", {
        method: "POST"
      });

      if (!resp.ok) {
        const body = await resp.json().catch(()=>null);
        setStatus(body && body.error ? `Error: ${body.error}` : `Server error: ${resp.status}`, true);
      } else {
        // attempt to show helpful server response (if JSON)
        const body = await resp.json().catch(()=>null);
        if (body && body.success === false && body.missing) {
          setStatus(`Server returned success=false, missing: ${body.missing.join(", ")}`, true);
        } else {
          setStatus("Next round triggered successfully", false);
        }
      }
    } catch (err) {
      setStatus("Network error: " + err.message, true);
    } finally {
      nextBtn.disabled = false;
    }
  });

  // allow pressing Enter to trigger
  document.addEventListener("keyup", (e) => {
    if (e.key === "Enter") nextBtn.click();
  });
})();