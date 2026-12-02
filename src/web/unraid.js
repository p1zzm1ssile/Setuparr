"use strict";

// The Unraid page: sending Unraid's settings, and what was read from them.
// Every script shares one global scope, loaded in the order app.html lists them.

// ---------- Unraid ----------

const ROLE_LABEL = { arr: "Library app", client: "Download client", server: "Media server" };

function readAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = () => reject(new Error(`${file.name} couldn't be read`));
    reader.readAsDataURL(file);
  });
}

// Only the files Setuparr reads are sent, whatever folder is chosen
const WANTED = /(\.xml|\.cfg|\.plg|compose\.ya?ml|appdata\.backup[^/]*\/config\.json|\.zip|\.tar|\.tar\.gz|\.tgz)$/i;

async function showUnraid(message) {
  const d = await api("/api/unraid");
  const s = d.summary;
  const result = el("div", { class: "result", role: "status" });
  if (message) flash(result, true, message);
  const files = el("input", { type: "file", multiple: true, accept: ".zip,.tar,.gz,.tgz,.xml,.cfg,.plg,.yml,.yaml" });
  const folder = el("input", { type: "file", webkitdirectory: true, multiple: true });

  async function upload(list) {
    const chosen = [...list].filter((f) => WANTED.test(f.webkitRelativePath || f.name));
    if (!chosen.length) { flash(result, false, "None of those are Docker templates, share settings or compose files"); return; }
    result.className = "result muted";
    result.textContent = `Reading ${chosen.length} file(s)…`;
    try {
      const payload = await Promise.all(chosen.map(async (f) => ({ name: f.webkitRelativePath || f.name, data: await readAsBase64(f) })));
      const r = await post("/api/unraid/upload", { files: payload });
      showUnraid(`Imported ${r.summary.containers.length} containers and ${r.summary.shares.length} shares. The checks are running.`);
    } catch (e) {
      flash(result, false, e.message);
    }
  }
  files.addEventListener("change", () => upload(files.files));
  folder.addEventListener("change", () => upload(folder.files));

  // Option 1: a one-time link, so the files go straight from Unraid to Setuparr and nothing is written to disk
  const commandBox = el("input", { type: "text", readonly: true, "aria-label": "Command" });
  const copy = el("button", { type: "button", text: "Copy", disabled: true });
  const commandRow = el("div", { class: "copy-row hidden" }, commandBox, copy);
  const getCommand = el("button", { type: "button", class: "primary", text: "Get the command" });
  const waiting = el("p", { class: "muted small", role: "status" });
  getCommand.addEventListener("click", async () => {
    try {
      const t = await post("/api/unraid/token");
      commandBox.value = "cd /boot/config && " + sendCommand(`token=${t.token}`);
      commandRow.classList.remove("hidden");
      copy.disabled = false;
      getCommand.textContent = "Get a new command";
      waiting.textContent = `Works once, for ${t.minutes} minutes. Waiting for Unraid to send the files…`;
      const before = s ? s.imported_at : null;
      every(3000, async () => {
        const now = await api("/api/unraid");
        if (now.summary && now.summary.imported_at !== before) {
          showUnraid(`Read ${now.summary.containers.length} containers and ${now.summary.shares.length} shares. The checks are running.`);
        }
      });
    } catch (e) { flash(result, false, e.message); }
  });
  copy.addEventListener("click", async () => {
    commandBox.select();
    try { await navigator.clipboard.writeText(commandBox.value); } catch { document.execCommand("copy"); }
    copy.textContent = "Copied";
    setTimeout(() => (copy.textContent = "Copy"), 2000);
  });

  // A script for User Scripts that sends the files every night and turns anything new into an Unraid notification
  const scriptBox = el("textarea", { class: "script hidden", readonly: true, rows: 14, "aria-label": "Script" });
  const scriptActions = el("div", { class: "card-actions hidden" });
  const scriptResult = el("p", { class: "muted small", role: "status" });
  async function showScript(fresh) {
    try {
      const k = await post("/api/unraid/schedule", { new: fresh });
      scriptBox.value = scheduledScript(k.key);
      scriptBox.classList.remove("hidden");
      scriptActions.classList.remove("hidden");
      showScriptButton.classList.add("hidden");
      scriptResult.textContent = fresh ? "Made a new key. Paste this script into User Scripts again: the old one won't work any more." : "";
    } catch (e) { flash(scriptResult, false, e.message); }
  }
  const showScriptButton = el("button", { type: "button", class: "primary", text: "Show the script", onclick: () => showScript(false) });
  const copyScript = el("button", { type: "button", text: "Copy", onclick: async () => {
    scriptBox.select();
    try { await navigator.clipboard.writeText(scriptBox.value); } catch { document.execCommand("copy"); }
    copyScript.textContent = "Copied";
    setTimeout(() => (copyScript.textContent = "Copy"), 2000);
  } });
  scriptActions.append(copyScript, el("button", { type: "button", text: "Make a new key", onclick: () => {
    if (confirm("Make a new key? The script you've already added to Unraid will stop working until you paste the new one.")) showScript(true);
  } }));

  const content = [
    el("h1", { text: "Unraid" }),
    el("p", { class: "muted", text: "Setuparr checks your folder mappings and shares from Unraid's own settings files. It never looks around your server: it reads only what you give it here." }),
    d.leftover ? el("div", { class: "notice warn" },
      el("strong", { text: `${d.leftover} is still in Setuparr's config folder. ` }),
      "It was made by an earlier version's instructions and can hold passwords. Read it and delete it, or just delete it.",
      el("div", { class: "card-actions" },
        el("button", { type: "button", class: "primary", text: "Read it, then delete it", onclick: async () => {
          try {
            const r = await post("/api/unraid/import-folder");
            showUnraid(`Read ${r.summary.containers.length} containers and ${r.summary.shares.length} shares, and deleted the file.`);
          } catch (e) { flash(result, false, e.message); }
        } }),
        el("button", { type: "button", class: "danger", text: "Delete it", onclick: async () => {
          await post("/api/unraid/delete-leftover");
          showUnraid("Deleted.");
        } }))) : null,
    el("div", { class: "notice" },
      el("strong", { text: "Passwords, API keys and personal details are removed. " }),
      "Setuparr reads the files in memory and keeps only what the checks need: each container's name, image, folder mappings and host ports, its PUID, PGID and UMASK, whether it's given a GPU or its own IP address, which container's network it uses, and whether its time zone matches Unraid's; for Unpackerr, which apps it's given an address for (only the names, never the addresses or API keys); ",
      "the few Unraid settings it checks; each disk's slot, state, size, free space, error count and temperature; the names of your plugins, where they came from and the Unraid versions they're made for; Appdata Backup's schedule, destination and skipped containers; your Unraid version; the PCI IDs of your devices, which say what kind of GPU and network card you have; the names of your installed containers and of the folders in appdata; and how much space Docker's unused images and volumes take. ",
      "Everything else (passwords, API keys, VPN details, email settings, IP addresses, disk serial numbers, the server's name, other settings, network names and time zones) is dropped as the files are read and never saved. ",
      "Folder and container names are kept because the checks need them, so if one is named after a person, that name is kept too."),
    el("div", { class: "panel" },
      el("h2", { text: "Option 1: from Unraid's terminal (easiest)" }),
      el("ol", {},
        el("li", {}, "Press Get the command, then Copy."),
        el("li", {}, "In Unraid, click the ", el("strong", { text: ">_" }), " terminal icon at the top right, paste it and press Enter."),
        el("li", {}, "The files go straight from Unraid to Setuparr: nothing is written to disk on the way, and this page updates by itself.")),
      el("div", { class: "card-actions" }, getCommand), commandRow, waiting),
    el("div", { class: "panel" },
      el("h2", { text: "Option 2: choose the files" }),
      el("p", { class: "muted small" }, "Turn on the flash share (Shares > flash > SMB export, read-only is fine), open ",
        el("code", { text: "\\\\tower\\flash\\config" }), " from your computer, and choose the ",
        el("code", { text: "plugins\\dockerMan\\templates-user" }), " and ", el("code", { text: "shares" }),
        " folders, or a zip of them. Add ", el("code", { text: "docker.cfg" }), ", ", el("code", { text: "share.cfg" }), ", ",
        el("code", { text: "network.cfg" }), ", ", el("code", { text: "ident.cfg" }), ", ", el("code", { text: "disk.cfg" }), ", ",
        el("code", { text: "plugins\\dynamix\\dynamix.cfg" }), ", ", el("code", { text: "plugins\\appdata.backup" }),
        " and the ", el("code", { text: ".plg" }), " files in ", el("code", { text: "plugins" }),
        " for the Docker, share, time, alert, backup and plugin checks. Only those files are sent; everything else is skipped. ",
        "The disk, start order, GPU, network card and Unraid version checks need the terminal command."),
      el("div", { class: "row-wrap" },
        el("label", { class: "button" }, "Choose files…", files),
        el("label", { class: "button" }, "Choose a folder…", folder))),
    el("div", { class: "panel" },
      el("h2", { text: "Check every night, with Unraid notifications" }),
      el("p", { class: "muted small", text: "A script on Unraid sends the same files to Setuparr every night, runs the checks, and shows any new problem or warning as an Unraid notification, like the ones for a failed disk. It only talks to Setuparr on your own network, nothing goes to the internet, and you can read every line before you add it." }),
      el("ol", {},
        el("li", {}, "Install ", el("strong", { text: "User Scripts" }), " from the Apps tab, if you don't have it."),
        el("li", {}, "Go to Settings > User Scripts > Add New Script and call it setuparr. Click its cog, then Edit Script, paste the script in and press Save Changes."),
        el("li", {}, "Set its schedule to Scheduled Daily, then press Run Script once to check it works.")),
      el("div", { class: "card-actions" }, showScriptButton), scriptBox, scriptActions, scriptResult),
    result,
  ];

  if (s) {
    const ignore = {};
    content.push(el("div", { class: "panel" },
      el("h2", { text: "What was imported" }),
      el("p", { class: "muted small" }, `Imported ${when(s.imported_at)}. `,
        "The terminal command leaves out templates of containers you've removed. If you chose the files instead, untick any you don't use, or they'll be checked too."),
      el("table", {},
        el("thead", {}, el("tr", {}, el("th", { text: "Check" }), el("th", { text: "Container" }), el("th", { text: "Type" }), el("th", { text: "Folder mappings" }))),
        el("tbody", {}, s.containers.map((c) => el("tr", {},
          el("td", {}, ignore[c.name] = el("input", { type: "checkbox", checked: !c.ignored, "aria-label": `Check ${c.name}` })),
          el("td", {}, el("strong", { text: c.name }), el("div", { class: "muted small", text: c.image })),
          el("td", { text: c.app ? `${c.app} (${ROLE_LABEL[c.role]})` : "Other" }),
          el("td", { class: "small" }, c.mounts.map((m) => el("div", { text: m }))))))),
      el("p", { class: "muted small", text: s.shares.length ? `Shares: ${s.shares.join(", ")}` : "No share settings were included." }),
      el("p", { class: "muted small", text: [
        s.settings && s.settings.length ? `Unraid settings: ${s.settings.join(", ")}.` : "No Docker, share or network settings were included.",
        s.plugins && s.plugins.length ? `${s.plugins.length} plugins.` : "No plugins were included.",
        s.hardware != null ? `${s.hardware} devices.` : "No hardware list (it's only sent by the terminal command).",
        s.disks != null ? `${s.disks} disks.` : "",
        s.autostart != null ? `${s.autostart} containers start by themselves.` : "",
        s.backup ? "Appdata Backup's settings." : "",
        s.unraid_version ? `Unraid ${s.unraid_version}.` : "",
      ].filter(Boolean).join(" ") }),
      el("div", { class: "card-actions" },
        el("button", { type: "button", class: "primary", text: "Save choices", onclick: async () => {
          await post("/api/unraid/ignore", { names: Object.entries(ignore).filter(([, box]) => !box.checked).map(([n]) => n) });
          showUnraid("Saved. The checks are running.");
        } }),
        el("button", { type: "button", class: "danger", text: "Forget imported settings", onclick: async () => {
          if (!confirm("Forget the imported Unraid settings? The Unraid checks stop until you import them again.")) return;
          await post("/api/unraid/forget");
          showUnraid("Forgotten.");
        } }))));
  }
  view.replaceChildren(...content.filter(Boolean));
}
