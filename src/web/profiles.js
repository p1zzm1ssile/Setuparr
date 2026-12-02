"use strict";

// TRaSH profiles: preview and import.
// Every script shares one global scope, loaded in the order app.html lists them.

// ---------- TRaSH profiles ----------

const PROFILE_APPS = { sonarr: "Sonarr", radarr: "Radarr" };
const FORMAT_ACTIONS = { add: "Added", update: "Updated to TRaSH's version", same: "Already matches" };

async function showProfiles(app) {
  if (!PROFILE_APPS[app]) app = "sonarr";
  const label = PROFILE_APPS[app];
  view.replaceChildren(el("h1", { text: "Profiles" }), el("p", { class: "muted", text: "Downloading the TRaSH guides…" }));
  const d = await api(`/api/trash?app=${app}`);
  const have = new Set((d.have || []).map((n) => String(n).toLowerCase()));

  function profileCard(p) {
    const result = el("span", { class: "result", role: "status" });
    const details = el("div");
    const previewButton = el("button", { type: "button", text: "Preview", disabled: !d.connected });
    previewButton.addEventListener("click", async () => {
      previewButton.disabled = true;
      result.textContent = "";
      try {
        const v = await post("/api/trash/preview", { app, id: p.id });
        const count = (a) => v.formats.filter((f) => f.action === a).length;
        const importButton = el("button", { type: "button", class: "primary", text: v.profile === "update" ? `Update in ${label}` : `Import into ${label}` });
        importButton.addEventListener("click", async () => {
          if (!confirm(`${v.profile === "update" ? "Update" : "Add"} the profile "${v.name}" in ${label}, add ${count("add")} and update ${count("update")} custom formats? You can undo it on the Dashboard.`)) return;
          importButton.disabled = true;
          try {
            flash(result, true, (await post("/api/trash/import", { app, id: p.id })).message);
            if (!have.has(v.name.toLowerCase())) title.append(" ", el("span", { class: "badge info", text: `In ${label}` }));
            have.add(v.name.toLowerCase());
          } catch (e) {
            flash(result, false, e.message);
            importButton.disabled = false;
          }
        });
        details.replaceChildren(
          el("ul", {},
            el("li", { text: v.profile === "update"
              ? `Updates your profile "${v.name}" (${label} already has one with this name) to TRaSH's qualities and scores. Scores for your other custom formats are kept.`
              : `Adds the quality profile "${v.name}".` }),
            el("li", { text: `Custom formats: ${count("add")} added, ${count("update")} updated to TRaSH's version, ${count("same")} already match.` })),
          el("details", {},
            el("summary", { text: `The ${v.formats.length} custom formats and their scores` }),
            el("ul", {}, v.formats.map((f) => el("li", { text: `${f.name}: ${f.score} (${FORMAT_ACTIONS[f.action]})` })))),
          el("p", { class: "muted small", text: "Optional custom format groups (such as HDR boosts, anime release groups or streaming services for other countries) aren't added. Add them in the guide's order if you want them." }),
          el("div", { class: "card-actions" }, importButton, result));
      } catch (e) {
        flash(result, false, e.message);
      } finally {
        previewButton.disabled = !d.connected;
      }
    });
    const title = el("h2", {}, p.name, " ", have.has(p.name.toLowerCase()) ? el("span", { class: "badge info", text: `In ${label}` }) : null);
    return el("div", { class: "panel" },
      title,
      p.description ? el("p", { class: "muted small", style: "white-space: pre-line", text: p.description }) : null,
      details,
      el("div", { class: "card-actions" },
        previewButton,
        p.url ? el("a", { href: p.url, target: "_blank", rel: "noopener noreferrer", text: "Read the guide" }) : null,
        details.childElementCount ? null : result));
  }

  view.replaceChildren(
    el("h1", { text: "Profiles" }),
    el("p", { class: "muted", text: `Add a TRaSH guide quality profile, with its custom formats and scores, to ${label} in one go. Press Preview to see exactly what changes first. Nothing is deleted, and each import can be undone under Recent fixes on the Dashboard. The guides are downloaded from GitHub once a day; nothing about your setup is sent.` }),
    el("div", { class: "chips" }, Object.entries(PROFILE_APPS).map(([key, name]) =>
      el("a", { class: `button${key === app ? " primary" : ""}`, href: `#/profiles/${key}`, text: name }))),
    ...(d.syncer ? [el("div", { class: "notice warn" }, `${d.syncer} runs on your server. If it manages ${label}'s profiles, add profiles in ${d.syncer}'s settings instead, so the two don't undo each other's changes at every sync.`)] : []),
    ...(d.connected ? [] : [el("div", { class: "notice bad" }, `${label} isn't connected yet. `, el("a", { href: `#/settings/${app}`, text: `Connect ${label} in Settings` }), " to import profiles.")]),
    ...d.groups.flatMap((g) => [el("h2", { text: g.name, style: "margin: 1.5rem 0 0.75rem" }), ...g.profiles.map(profileCard)]));
}
