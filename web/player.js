// Pixeljuke Play: one game, in the player RomM carries (EmulatorJS), through Pixeljuke.
// Saves go to Pixeljuke, so a game saved on the phone carries on on the computer.
const $ = (id) => document.getElementById(id);
const id = new URLSearchParams(location.search).get("id") || "";
const el = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); e.append(...kids.filter(Boolean)); return e; };
const windows = /Windows/.test(navigator.userAgent), android = /Android/.test(navigator.userAgent);
const post = (url, body) => fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": body instanceof Uint8Array ? "application/octet-stream" : "application/json", "X-Pixeljuke": "1" }, body: body instanceof Uint8Array ? body : JSON.stringify(body) });
const when = (t) => new Date(t * 1000).toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
let toastAt = 0;
const toast = (text) => { const t = $("toast"); t.textContent = text; t.hidden = false; clearTimeout(toastAt); toastAt = setTimeout(() => (t.hidden = true), 3500); };
const note = (title, text, ...actions) => { const n = $("note"); n.hidden = false; n.replaceChildren(el("h1", { textContent: title }), el("p", { textContent: text }), actions.length ? el("div", { className: "acts" }, ...actions) : ""); };
const link = (href, text, plain) => el("a", { href, textContent: text, target: "_blank", rel: "noopener noreferrer", className: plain ? "plain" : "" });

// On the computer, the helper takes the game to RetroBat. It needs a one-time link, made here.
const onPc = async (g, b) => {
  b.disabled = true; b.textContent = "Getting it ready...";
  const r = await post("/api/play/ticket", { id: g.id }); const t = await r.json().catch(() => ({})); b.disabled = false; b.textContent = "Play on this PC";
  if (!r.ok) return toast(t.error || "That did not work.");
  location.href = "pixeljuke://play/?" + new URLSearchParams({ server: location.origin, t: t.ticket, system: t.system, file: t.file });
  setTimeout(() => toast("Nothing happened? Install the Pixeljuke helper on this PC: see Settings, Play."), 2500);
};

const devicePage = (g) => {
  const pc = windows && g.system && el("button", { className: "btn", textContent: "Play on this PC", onclick: (e) => onPc(g, e.currentTarget) });
  const text = windows ? `The browser can't run ${g.platform} games. "Play on this PC" downloads it once and opens it in ${g.app} through RetroBat.`
    : android ? `The browser can't run ${g.platform} games. Open it in Argosy, RomM's app for Android, which picks ${g.app} or another emulator.`
    : `The browser can't run ${g.platform} games. Play it on a computer or phone with ${g.app}.`;
  note("This one needs a real emulator", text, pc, android && link("https://github.com/rommapp/argosy-launcher", "Get Argosy", !!pc), link(g.link, "Open in RomM", true));
};

// ----- saves -----
let game = null, lastSram = null;
const emu = () => window.EJS_emulator?.gameManager;
const same = (a, b) => a && b && a.length === b.length && a.every((x, i) => x === b[i]);
const fsReady = async () => { for (let i = 0; i < 100; i++) { const m = emu(); if (m?.FS && m.getSaveFilePath) return m; await new Promise((r) => setTimeout(r, 100)); } return null; };
const pushSram = async (quiet) => {
  const m = emu(); if (!m?.getSaveFile) return;
  let d; try { d = m.getSaveFile(false) || m.getSaveFile(); } catch { return; }
  if (!d?.byteLength) return; d = new Uint8Array(d); if (same(d, lastSram)) return;
  const r = await post(`/api/play/save?id=${game.id}&kind=sram`, d).catch(() => null);
  if (r?.ok) { lastSram = d; if (!quiet) toast("Game saved to Pixeljuke."); }
};
const pullSram = async () => {
  if (!game.saves?.sram) return;
  const m = await fsReady(); if (!m) return;
  const r = await fetch(`/media/save/${game.id}/sram`, { credentials: "same-origin" }); if (!r.ok) return;
  const d = new Uint8Array(await r.arrayBuffer());
  try { const p = m.getSaveFilePath(); const dir = p.slice(0, p.lastIndexOf("/")); try { m.FS.mkdirTree?.(dir); } catch {} m.FS.writeFile(p, d); m.loadSaveFiles?.(); lastSram = d; } catch {}
};
const loadState = async () => {
  const r = await fetch(`/media/save/${game.id}/state`, { credentials: "same-origin" });
  if (!r.ok) return toast("No saved state for this game yet. Use Save State first.");
  emu()?.loadState(new Uint8Array(await r.arrayBuffer())); toast("Carried on from your save.");
};
const keepState = async ({ state }) => {
  if (!state?.byteLength) return;
  const r = await post(`/api/play/save?id=${game.id}&kind=state`, new Uint8Array(state)).catch(() => null);
  const t = await r?.json().catch(() => ({}));
  if (r?.ok) { game.saves.state = t.at; toast("Saved. It carries on on any device."); } else toast("The save did not reach Pixeljuke.");
};
const carryOn = () => {
  if (!game.saves?.state) return;
  const b = el("button", { className: "btn", textContent: `Carry on from ${when(game.saves.state)}`, onclick: () => { b.remove(); loadState(); } });
  $("carry").replaceChildren(b); $("carry").hidden = false; setTimeout(() => { $("carry").hidden = true; }, 12000);
};

const start = async () => {
  if (!/^[1-9]\d{0,11}$/.test(id)) return note("No game", "Pick a game on the Play page.", el("a", { href: "/#play", textContent: "Play page" }));
  const r = await fetch("/api/play/game?id=" + id, { credentials: "same-origin" });
  if (r.status === 401) { location.href = "/"; return; }
  const g = (game = await r.json().catch(() => ({})));
  if (!r.ok) return note("This game can't start", g.error || "RomM didn't answer.");
  document.title = g.name + " · Pixeljuke Play"; $("name").textContent = g.name; $("where").textContent = [g.platform, g.year].filter(Boolean).join(", "); $("lore").href = "/lore?id=" + g.id; $("lore").hidden = false;
  if (g.why === "neo") return note("This file is for MiSTer or NeoSD", `${g.name} is a .neo file, made for MiSTer and NeoSD hardware. The arcade players in a browser (and RomM's) need the arcade set of the game, a zip named like samsho5.zip. Add that to RomM and it plays here.`, link(g.link, "Open in RomM", true));
  if (g.why === "bios") return note(`${g.platform} needs its BIOS`, `${g.platform} games start only with the console's own BIOS file (for Sega CD: bios_CD_U.bin, bios_CD_E.bin or bios_CD_J.bin). Add it in RomM under the console's BIOS, and give Pixeljuke's RomM token the firmware.read right.`, link(g.link, "Open in RomM", true));
  if (g.why === "bad") return note("Not working in this player yet", `${g.name} (${g.set}) is marked "not working" by MAME 2003-Plus, the arcade player in the browser. RetroBat on a computer, with a newer MAME, can play it.`, link(g.link, "Open in RomM", true));
  if (g.why === "unknown") return note("The arcade players don't know this file", `What is in ${g.file} is no arcade set FinalBurn Neo 1.0.0.03 or MAME 2003-Plus knows: an older dump, a hack, or a set from another MAME version. With the matching set in RomM, it plays here.`, link(g.link, "Open in RomM", true));
  if (g.why === "parent") return note("Part of this game is missing", `This is ${g.set}, a version of ${g.need}. It needs files from ${g.need}.zip, and RomM has no ${g.need}.zip that fits FinalBurn Neo 1.0.0.03. Add that set to RomM and it plays here.`, link(g.link, "Open in RomM", true));
  if (!g.core) return devicePage(g);
  post("/api/play/played", { id: g.id }).catch(() => {});
  Object.assign(window, {
    EJS_player: "#game", EJS_core: g.core, EJS_gameUrl: g.rom, EJS_gameName: g.name, EJS_gameID: g.id, EJS_pathtodata: "/emu/", EJS_biosUrl: g.bios || "", EJS_gameParentUrl: g.parent || "",
    // Arcade sets go beside the game whole, as the zip FinalBurn Neo looks for
    EJS_dontExtractBIOS: !!g.plain,
    EJS_startOnLoaded: true, EJS_color: "#ffb03a", EJS_backgroundColor: "#000000", EJS_language: "en-US", EJS_disableAutoLang: true, EJS_alignStartButton: "center",
    // Only PSP needs threads, and those need this page to stand alone (it does: see the headers)
    EJS_threads: g.core === "ppsspp" && self.crossOriginIsolated,
    EJS_onSaveState: (d) => void keepState(d), EJS_onLoadState: () => void loadState(),
    EJS_onSaveSave: () => void pushSram(false),
    EJS_onGameStart: () => { pullSram(); carryOn(); },
  });
  // The game's own saves (memory card, battery) go up by themselves
  setInterval(() => pushSram(true), 30000);
  $("back").addEventListener("click", async (e) => { e.preventDefault(); await Promise.race([pushSram(true), new Promise((r) => setTimeout(r, 3000))]); location.href = "/#play"; });
  addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") pushSram(true); });
  const s = el("script", { src: "/emu/loader.js", onerror: () => note("The player didn't load", "Pixeljuke couldn't get the player from RomM. Is RomM running?") }); document.body.append(s);
};
start().catch(() => note("Something went wrong", "Try again in a moment."));
