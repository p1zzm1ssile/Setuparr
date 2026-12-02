"use strict";

// The Dashboard: findings, the health score, what changed, and recent fixes.
// Every script shares one global scope, loaded in the order app.html lists them.

// ---------- Dashboard ----------

const SEVERITY = {
  problem: { label: "Problem", badge: "bad", tile: "bad", many: "Problems" },
  warning: { label: "Warning", badge: "warn", tile: "warn", many: "Warnings" },
  tip: { label: "Tip", badge: "info", tile: "info", many: "Tips" },
};
const AREAS = { all: "Everything", unraid: "Unraid", downloads: "Downloads", library: "Library", arr: "Sonarr, Radarr & Lidarr", trash: "TRaSH guide", limits: "Your limits", prowlarr: "Prowlarr", tags: "Tags", anime: "Anime", bazarr: "Bazarr", seerr: "Seerr", media: "Plex, Jellyfin & Emby" };
let dashArea = "all";
let showDismissed = false;

function findingCard(f, reload) {
  const result = el("span", { class: "result", role: "status" });
  const actions = [];
  if (f.fix && !f.dismissed) {
    const button = el("button", { type: "button", class: "primary", text: f.fix.label });
    button.addEventListener("click", async () => {
      if (!confirm(f.fix.confirm)) return;
      button.disabled = true;
      try {
        flash(result, true, (await post("/api/fix", { id: f.id })).message);
        setTimeout(reload, 1500);
      } catch (e) {
        flash(result, false, e.message);
        button.disabled = false;
      }
    });
    actions.push(button);
  }
  if (!f.dismissed) {
    const recheck = el("button", { type: "button", text: "Re-check" });
    recheck.addEventListener("click", async () => {
      recheck.disabled = true;
      result.className = "result muted";
      result.textContent = "Checking…";
      try {
        const r = await post("/api/recheck", { id: f.id });
        flash(result, r.fixed, r.message);
        if (r.fixed) setTimeout(reload, 1500);
      } catch (e) {
        flash(result, false, e.message);
      } finally {
        recheck.disabled = false;
      }
    });
    actions.push(recheck);
  }
  const dismiss = el("button", { type: "button", text: f.dismissed ? "Show again" : "Dismiss" });
  dismiss.addEventListener("click", async () => {
    await post("/api/dismiss", { id: f.id, dismissed: !f.dismissed });
    reload();
  });
  actions.push(dismiss);
  if (f.link) {
    const own = f.link.startsWith("#");
    actions.push(el("a", { href: f.link, target: own ? undefined : "_blank", rel: own ? undefined : "noopener", text: linkLabel(f.link) }));
  }

  return el("div", { class: "panel" },
    el("div", { class: "row-wrap" },
      el("span", { class: `badge ${SEVERITY[f.severity].badge}`, text: SEVERITY[f.severity].label }),
      el("span", { class: "badge", text: f.app })),
    el("h2", { text: f.title }),
    el("p", { class: "muted", text: f.detail }),
    f.unraid_sent ? el("p", { class: "muted small" }, `From the Unraid settings sent ${ago(f.unraid_sent)}. Changed a container since? `,
      el("a", { href: "#/unraid", text: "Send them again" }), " and this updates.") : null,
    f.items.length ? el("details", {},
      el("summary", { text: f.item_count > f.items.length ? `Show ${f.items.length} of ${f.item_count}` : `Show ${f.item_count}` }),
      el("ul", {}, f.items.map((i) => el("li", { text: i })))) : null,
    f.steps.length ? el("div", {}, el("strong", { text: "How to fix it" }),
      el("ol", {}, f.steps.map((s) => el("li", { text: s })))) : null,
    el("div", { class: "card-actions" }, actions, result));
}

// The health score out of 100, how it's changed since the first check a week or more ago (or the first check of all),
// and a line of the last checks' scores
function scoreTile(now, history) {
  const tone = now.score >= 80 ? "ok" : now.score >= 50 ? "warn" : "bad";
  const weekAgo = Date.now() / 1000 - 7 * 86400;
  const before = [...history].reverse().find((h) => h.at <= weekAgo) || history[0];
  let trend = "";
  if (before && history.length > 1) {
    const change = now.score - before.score;
    const since = before.at <= weekAgo ? `since ${new Date(before.at * 1000).toLocaleDateString()}` : "since the first check";
    trend = change === 0 ? `No change ${since}` : `${change > 0 ? "Up" : "Down"} ${Math.abs(change)} ${since}`;
  }
  return el("div", { class: `tile ${tone}`, title: "The average of each app's score: 100, minus 10 for each problem, 4 for each warning and 1 for each tip. Dismissed ones don't count." },
    el("span", { class: "num", text: `${now.score}/100` }),
    el("span", { class: "label", text: "Health score" }),
    trend ? el("span", { class: "label small", text: trend }) : null,
    history.length > 1 ? sparkline(history.map((h) => h.score)) : null);
}

// Each app's own score, worst first, so one app with problems stands out
function appScores(scores) {
  const entries = Object.entries(scores || {}).sort((a, b) => a[1] - b[1]);
  if (entries.length < 2) return null;
  return el("div", { class: "chips", "aria-label": "Score for each app" }, entries.map(([app, score]) =>
    el("span", { class: `chip ${score >= 80 ? "ok" : score >= 50 ? "warn" : "bad"}`, text: `${app} ${score}` })));
}

// What the last check run found that's new, and what's gone since the one before
function changesPanel(c, findings) {
  if (!c || (!c.new.length && !c.gone.length)) return null;
  const byId = Object.fromEntries(findings.map((f) => [f.id, f]));
  const fresh = c.new.map((id) => byId[id]).filter(Boolean);
  const parts = [];
  if (fresh.length) parts.push(`${fresh.length} new`);
  if (c.gone.length) parts.push(`${c.gone.length} fixed or gone`);
  const moved = c.score_before == null ? "" : ` Score before: ${c.score_before}.`;
  return el("div", { class: "panel" },
    el("h2", { text: `Since the check ${ago(c.since)}: ${parts.join(", ")}` }),
    moved ? el("p", { class: "muted small", text: moved.trim() }) : null,
    fresh.length ? el("details", { open: fresh.length <= 5 }, el("summary", { text: "New" }),
      el("ul", {}, fresh.map((f) => el("li", { text: `${SEVERITY[f.severity].label}: ${f.app}: ${f.title}` })))) : null,
    c.gone.length ? el("details", { open: c.gone.length <= 5 }, el("summary", { text: "Fixed or gone" }),
      el("ul", {}, c.gone.map((f) => el("li", { text: `${f.app}: ${f.title}` })))) : null,
    c.complete ? null : el("p", { class: "muted small", text: "Some apps couldn't be read this time, so nothing is shown as fixed until they can." }));
}

function sparkline(values) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const w = 140, h = 28;
  svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
  svg.setAttribute("class", "sparkline");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("preserveAspectRatio", "none");
  // Scaled to the scores' own range (at least 10 points), so small changes still show
  const low = Math.min(...values), span = Math.max(10, Math.max(...values) - low);
  const points = values.map((v, i) => `${(i * w / (values.length - 1)).toFixed(1)},${(h - 2 - (v - low) * (h - 4) / span).toFixed(1)}`);
  const line = document.createElementNS(ns, "polyline");
  line.setAttribute("points", points.join(" "));
  svg.append(line);
  return svg;
}

async function showDashboard() {
  const d = await api("/api/dashboard");
  const r = d.results;
  const reload = () => showDashboard();
  const visible = r.findings.filter((f) => (dashArea === "all" || f.area === dashArea) && f.dismissed === showDismissed);
  const dismissedCount = r.findings.filter((f) => f.dismissed).length;
  const active = r.findings.filter((f) => !f.dismissed);
  const connected = d.connections.filter((c) => c.enabled);

  const run = el("button", { type: "button", class: "primary", text: r.running ? "Checking…" : "Run checks", disabled: r.running });
  run.addEventListener("click", async () => {
    run.disabled = true;
    run.textContent = "Checking…";
    try { await post("/api/run"); } catch (e) { alert(e.message); }
    const wait = setInterval(async () => {
      const s = await api("/api/dashboard");
      if (!s.results.running) { clearInterval(wait); reload(); }
    }, 1500);
  });

  const setupNeeded = [];
  if (!connected.length) {
    setupNeeded.push(el("li", {}, "Connect Sonarr, Radarr, Lidarr, Prowlarr, Seerr or your download clients under ",
      el("a", { href: "#/settings/sonarr", text: "Settings" }), " to check them."));
  }
  if (r.checked && !r.checked.unraid) {
    setupNeeded.push(el("li", {}, "Add your Unraid Docker templates and share settings on the ",
      el("a", { href: "#/unraid", text: "Unraid page" }), " to check folder mappings and shares."));
  }

  // replaceChildren doesn't skip empty parts or flatten lists the way el() does
  view.replaceChildren(...[
    el("div", { class: "toolbar" },
      el("h1", { text: "Dashboard" }),
      el("span", { class: "spacer" }),
      el("span", { class: "muted small", text: r.ran_at ? `Last checked ${ago(r.ran_at)}` : "Not checked yet" }),
      run),
    setupNeeded.length ? el("div", { class: "notice" }, el("strong", { text: "To check everything" }), el("ul", {}, setupNeeded)) : null,
    r.errors.length ? el("div", { class: "notice bad" }, el("strong", { text: "Some checks couldn't run" }),
      el("ul", {}, r.errors.map((e) => el("li", { text: e })))) : null,
    el("div", { class: "tiles" },
      r.ran_at ? scoreTile(d.score, d.scores) : null,
      Object.entries(SEVERITY).map(([key, s]) => el("div", { class: `tile ${s.tile}` },
        el("span", { class: "num", text: String(active.filter((f) => f.severity === key).length) }),
        el("span", { class: "label", text: s.many })))),
    r.ran_at ? appScores(d.app_scores) : null,
    changesPanel(r.changes, r.findings),
    el("div", { class: "toolbar" },
      el("div", { class: "segmented", role: "group", "aria-label": "Show" },
        Object.entries(AREAS).map(([key, label]) => el("button", {
          type: "button", class: key === dashArea ? "active" : "",
          text: `${label} (${active.filter((f) => key === "all" || f.area === key).length})`,
          onclick: () => { dashArea = key; reload(); },
        }))),
      dismissedCount ? el("label", { class: "chip" },
        el("input", { type: "checkbox", checked: showDismissed, onchange: (e) => { showDismissed = e.target.checked; reload(); } }),
        `Show dismissed (${dismissedCount})`) : null),
    visible.length ? visible.map((f) => findingCard(f, reload))
      : el("div", { class: "panel empty", text: !r.ran_at ? "Press Run checks to start."
        : showDismissed ? "Nothing dismissed here." : "Nothing found here. All good!" }),
    d.fixes.length ? el("div", { class: "panel" },
      el("h2", { text: "Recent fixes" }),
      el("table", {}, el("tbody", {}, d.fixes.map((fix) => {
        const undo = el("button", { type: "button", text: fix.undone ? "Undone" : "Undo", disabled: fix.undone });
        undo.addEventListener("click", async () => {
          if (!confirm(`Undo "${fix.message}"?`)) return;
          undo.disabled = true;
          try { alert((await post("/api/undo", { id: fix.id })).message); reload(); } catch (e) { alert(e.message); undo.disabled = false; }
        });
        return el("tr", {}, el("td", { class: "muted small", text: when(fix.at) }), el("td", { text: fix.message }), el("td", {}, undo));
      })))) : null,
    el("div", { class: "panel" },
      el("h2", { text: "Coming next" }),
      d.planned.map((group) => el("div", {}, el("strong", { text: group.title }),
        el("ul", {}, group.items.map((item) => el("li", { text: item })))))),
    el("p", { class: "muted small" }, "Something you'd like it to check? ",
      el("a", { href: "#/contact", text: "Suggest it" }), "."),
  ].flat().filter(Boolean));
  if (r.running) every(2000, async () => { if (!(await api("/api/dashboard")).results.running) reload(); });
}
