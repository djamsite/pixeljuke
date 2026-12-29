// Pixeljuke Lore: what there is to read about one game. The manual, walkthroughs, wiki pages, your own files and links.
const $ = (id) => document.getElementById(id);
const id = Number(new URLSearchParams(location.search).get("id")) || 0;
const el = (tag, props, ...kids) => { const e = Object.assign(document.createElement(tag), props || {}); e.append(...kids.flat().filter((k) => k != null && k !== false)); return e; };
const size = (b) => (b >= 2 ** 20 ? (b / 2 ** 20).toFixed(1) + " MB" : Math.max(1, Math.ceil(b / 1024)) + " KB");
const post = (url, body) => fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-Pixeljuke": "1" }, body: JSON.stringify(body) });
let toastAt = 0;
const toast = (t) => { const x = $("toast"); x.textContent = t; x.hidden = false; clearTimeout(toastAt); toastAt = setTimeout(() => (x.hidden = true), 4000); };
const KIND = { ".pdf": "PDF", ".html": "Page", ".txt": "Text", ".cbz": "Comic", ".xlsx": "Sheet", ".png": "Picture", ".jpg": "Picture", ".jpeg": "Picture", ".gif": "Picture", ".webp": "Picture" };
const PICS = [".png", ".jpg", ".jpeg", ".gif", ".webp"];
let game = null, onItem = null, keys = null;

const view = (...kids) => { if (keys) removeEventListener("keydown", keys); keys = null; $("view").replaceChildren(...kids); };
const mark = (row) => { document.querySelectorAll(".it.on").forEach((r) => r.classList.remove("on")); row?.classList.add("on"); onItem = row; };
const frame = (src, title) => view(el("iframe", { src, title, referrerPolicy: "no-referrer" }));

// Pictures in a row, with arrows: the pictures you added, or the pages of a comic
const pictures = (srcs, name, from = 0) => {
  let i = from;
  const img = el("img", { alt: name }), count = el("span", { className: "count" });
  const go = (d) => { i = Math.max(0, Math.min(srcs.length - 1, i + d)); img.src = srcs[i]; count.textContent = `${i + 1} of ${srcs.length}`; };
  view(el("div", { className: "pics" }, img, srcs.length > 1 && el("button", { className: "nav prev", ariaLabel: "Previous page", textContent: "‹", onclick: () => go(-1) }),
    srcs.length > 1 && el("button", { className: "nav next", ariaLabel: "Next page", textContent: "›", onclick: () => go(1) }), count));
  keys = (e) => { if (e.key === "ArrowRight" || e.key === "PageDown") go(1); else if (e.key === "ArrowLeft" || e.key === "PageUp") go(-1); else return; e.preventDefault(); };
  addEventListener("keydown", keys); go(0);
  if (facts?.shots === srcs) $("view").querySelector(".pics").append(el("button", { className: "nav back", ariaLabel: "Back to About", textContent: "✕", onclick: () => aboutView(onItem) }));
};

// About: the story, the facts and the pictures Pixeljuke already has from RomM (IGDB and ScreenScraper)
let facts = null;
const some = (a) => (Array.isArray(a) ? a.join(", ") : a || "");
const aboutView = (row) => {
  mark(row);
  const f = facts || {}, shots = f.shots || [];
  const rows = [["Made by", some(f.dev)], ["Published by", some(f.pub)], ["Kind", some(f.kind)], ["World", some(f.world)], ["Players", f.players], ["Age", some(f.age)], ["Series", some(f.series)], ["Also on", some(f.also)],
    ["Released", f.date ? new Date(f.date + "T00:00:00Z").toLocaleDateString("en-IE", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }) : ""]].filter(([, v]) => v);
  view(el("article", { className: "about" }, f.art ? el("img", { className: "art", src: f.art, alt: "" }) : null, el("h1", { textContent: game.name }),
    el("p", { className: "sub", textContent: [game.platform, game.year].filter(Boolean).join(", ") }),
    f.about ? el("p", { textContent: f.about }) : el("p", { className: "soft", textContent: "RomM has no story for this game." }),
    rows.length ? el("dl", {}, rows.flatMap(([a, b]) => [el("dt", { textContent: a }), el("dd", { textContent: b })])) : null,
    shots.length ? el("div", { className: "shots" }, shots.map((u, n) => el("img", { src: u, alt: `Picture ${n + 1}`, tabIndex: 0, onclick: () => pictures(shots, game.name, n), onkeydown: (e) => { if (e.key === "Enter") pictures(shots, game.name, n); } }))) : null));
  $("view").querySelectorAll("img").forEach((i) => (i.onerror = () => i.remove()));
};

const openItem = async (it, row) => {
  mark(row);
  const src = `/media/lore/${id}/${it.id}`;
  if (it.kind === "link") return window.open(it.url, "_blank", "noopener,noreferrer");
  if (it.ext === ".cbz") {
    const r = await fetch(`/api/lore/comic?id=${id}&item=${it.id}`, { credentials: "same-origin" }), c = await r.json().catch(() => ({}));
    if (!c.pages) return view(el("div", { className: "empty", textContent: "This comic has no pictures in it." }));
    return pictures(Array.from({ length: c.pages }, (_, n) => `${src}/${n}`), it.title);
  }
  if (PICS.includes(it.ext)) {
    const all = game.items.filter((x) => PICS.includes(x.ext));
    const srcs = all.map((x) => `/media/lore/${id}/${x.id}`);
    pictures(srcs, it.title);
    return;
  }
  frame(src, it.title);
};

const row = (it) => {
  const sub = it.kind === "wiki" ? `${it.site}${it.pages > 1 ? `, ${it.pages} pages in one` : ""}` : it.kind === "link" ? new URL(it.url).hostname : `${KIND[it.ext] || "File"}, ${size(it.size || 0)}`;
  const r = el("div", { className: "it" });
  r.append(el("button", { className: "open", type: "button", onclick: () => openItem(it, r) }, el("span", { className: "t", textContent: (it.kind === "link" ? "↗ " : "") + it.title }), el("small", { textContent: sub })),
    el("button", { className: "x", type: "button", ariaLabel: "Remove " + it.title, title: "Remove", textContent: "✕", onclick: async () => {
      if (!confirmRemove(r)) return;
      const x = await post("/api/lore/remove", { id, item: it.id }); if (x.ok) { game.items = game.items.filter((y) => y.id !== it.id); draw(); if (onItem === r) view(el("div", { className: "empty", textContent: "Removed." })); } } }));
  return r;
};
// Removing asks once, on the button itself: a second press within 3 seconds removes
const confirmRemove = (r) => { const b = r.querySelector(".x"); if (b.dataset.sure) return true; b.dataset.sure = "1"; b.textContent = "Sure?"; setTimeout(() => { delete b.dataset.sure; b.textContent = "✕"; }, 3000); return false; };

let found = null;
const foundRows = () => {
  if (found === null) return [el("p", { className: "soft", textContent: "Looking on StrategyWiki and Wikipedia..." })];
  if (!found.length) return [el("p", { className: "soft", textContent: "Nothing found on StrategyWiki or Wikipedia for this game." })];
  return found.map((f) => {
    const site = f.site === "strategywiki" ? "StrategyWiki" : "Wikipedia";
    const kept = game.items.some((i) => i.kind === "wiki" && i.site === site && i.title.split("/")[0].toLowerCase() === f.title.toLowerCase());
    const keep = el("button", { className: "keep", type: "button", textContent: kept ? "Kept" : "Keep", disabled: kept, title: "Keep it here, chapters and all, to read any time", onclick: async () => {
      keep.disabled = true; keep.textContent = "Keeping...";
      const r = await post("/api/lore/keep", { id, site: f.site, title: f.title }), it = await r.json().catch(() => ({}));
      if (!r.ok) { keep.disabled = false; keep.textContent = "Keep"; return toast(it.error || "That did not work."); }
      game.items.push(it); draw(); toast(`Kept: ${it.title}${it.pages > 1 ? `, ${it.pages} pages` : ""}.`);
      const mine = [...document.querySelectorAll(".it")].find((x) => x.querySelector(".t")?.textContent === it.title); openItem(it, mine);
    } });
    return el("div", { className: "it" }, el("a", { className: "open", href: f.url, target: "_blank", rel: "noopener noreferrer" }, el("span", { className: "t", textContent: "↗ " + f.title }), el("small", { textContent: site })), keep);
  });
};

// What fits the game for sure (the same name) is kept by itself, once: so Lore fills itself in.
// What you remove stays removed: each page is kept by itself only one time.
const norm = (s) => s.toLowerCase().replace(/\(.*?\)|\[.*?\]/g, "").replace(/[^a-z0-9]/g, "");
const autoKeep = async () => {
  const key = norm(game.name), tried = JSON.parse(localStorage["lore-auto"] || "{}"), mine = tried[id] || [];
  const sure = found.filter((f) => f.sure || norm(f.title) === key);
  const pick = ["strategywiki", "wikipedia"].map((s) => sure.find((f) => f.site === s)).filter(Boolean);
  for (const f of pick) {
    const site = f.site === "strategywiki" ? "StrategyWiki" : "Wikipedia", tag = f.site + ":" + f.title;
    if (mine.includes(tag) || game.items.some((i) => i.kind === "wiki" && i.site === site && norm(i.title.split("/")[0]) === norm(f.title))) continue;
    mine.push(tag); tried[id] = mine; localStorage["lore-auto"] = JSON.stringify(tried);
    toast(`Getting the ${site} page...`);
    const r = await post("/api/lore/keep", { id, site: f.site, title: f.title }), it = await r.json().catch(() => ({}));
    if (r.ok) { game.items.push(it); draw(); toast(`Kept for you: ${it.title} from ${site}${it.pages > 1 ? `, ${it.pages} pages` : ""}.`); }
  }
};

// Files come in one by one, as they are
const upload = async (files) => {
  for (const f of files) {
    toast(`Adding ${f.name}...`);
    const r = await fetch(`/api/lore/file?id=${id}&name=${encodeURIComponent(f.name)}`, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/octet-stream", "X-Pixeljuke": "1" }, body: f }).catch(() => null);
    const it = await r?.json().catch(() => ({}));
    if (!r?.ok) { toast(`${f.name}: ${it?.error || "did not come in."}`); continue; }
    game.items.push(it); draw(); toast(`Added ${f.name}.`);
  }
};
const adder = () => {
  const pick = el("input", { type: "file", multiple: true, hidden: true, accept: ".txt,.html,.htm,.pdf,.cbz,.xlsx,.png,.jpg,.jpeg,.gif,.webp", onchange: () => { upload([...pick.files]); pick.value = ""; } });
  const drop = el("div", { id: "drop", tabIndex: 0, role: "button", textContent: "Drop files here, or click to pick: TXT, HTML, PDF, CBZ, XLSX, pictures", onclick: () => pick.click(), onkeydown: (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick.click(); } } });
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); }; drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); upload([...e.dataTransfer.files]); };
  const url = el("input", { type: "url", placeholder: "https://... (a wiki page, a map, a video)", required: true }), name = el("input", { type: "text", placeholder: "Name (optional)", maxLength: 120 });
  const form = el("form", { className: "link", onsubmit: async (e) => {
    e.preventDefault(); const r = await post("/api/lore/link", { id, url: url.value, title: name.value }), it = await r.json().catch(() => ({}));
    if (!r.ok) return toast(it.error || "That did not work."); game.items.push(it); url.value = name.value = ""; draw(); } }, url, el("div", { className: "row" }, name, el("button", { className: "btn plain", type: "submit", textContent: "Add link" })));
  return [drop, pick, form];
};

const draw = () => {
  const kept = game.items.filter((i) => i.kind !== "link"), links = game.items.filter((i) => i.kind === "link");
  const manual = game.manual && el("div", { className: "it" }, el("button", { className: "open", type: "button", onclick: (e) => { mark(e.currentTarget.parentElement); frame(game.manual, "Manual"); } }, el("span", { className: "t", textContent: "The game's manual" }), el("small", { textContent: "PDF, from RomM" })),
    el("a", { className: "x", href: game.manual, target: "_blank", title: "Open on its own", ariaLabel: "Open the manual on its own", textContent: "↗" }));
  const guide = game.items.some((i) => i.kind === "wiki" && i.site === "StrategyWiki") || game.items.some((i) => i.kind === "file");
  const findMore = [el("p", { className: "soft", textContent: "These sites don't let programs copy their guides. Open the guide, save it (Ctrl+S, or print it to PDF), then add the file here." }),
    game.find.map(([name, url]) => el("div", { className: "it" }, el("a", { className: "open", href: url, target: "_blank", rel: "noopener noreferrer" }, el("span", { className: "t", textContent: "↗ " + name }), el("small", { textContent: "search for this game" }))))];
  const aboutRow = el("div", { className: "it" }, el("button", { className: "open", type: "button", onclick: (e) => aboutView(e.currentTarget.parentElement) }, el("span", { className: "t", textContent: "About the game" }), el("small", { textContent: "story, facts and pictures" })));
  $("side").replaceChildren(...[
    el("h2", { textContent: "About" }), aboutRow,
    el("h2", { textContent: "Manual" }), manual || el("p", { className: "soft", textContent: "RomM has no manual for this game." }),
    el("h2", { textContent: "Kept here" }), kept.length ? kept.map(row) : el("p", { className: "soft", textContent: "Nothing yet. Keep a walkthrough below, or add your own files." }),
    links.length ? [el("h2", { textContent: "Links" }), links.map(row)] : null,
    el("h2", { textContent: "Walkthroughs and wikis" }), foundRows(),
    guide ? el("details", { className: "more" }, el("summary", { textContent: "Find more on other sites" }), ...findMore.flat())
      : [el("h2", { textContent: "No walkthrough yet: find one" }), findMore],
    el("h2", { textContent: "Add your own" }), adder()].flat(3).filter(Boolean));
};

const start = async () => {
  if (!id) { $("view").replaceChildren(el("div", { className: "empty", textContent: "Open Lore from a game in Pixeljuke." })); return; }
  const r = await fetch("/api/lore/game?id=" + id, { credentials: "same-origin" });
  if (r.status === 401) { location.href = "/"; return; }
  game = await r.json().catch(() => null);
  if (!r.ok || !game) return $("view").replaceChildren(el("div", { className: "empty", textContent: game?.error || "This game is not in RomM." }));
  document.title = game.name + " · Pixeljuke Lore"; $("name").textContent = game.name; $("where").textContent = [game.platform, game.year].filter(Boolean).join(", ");
  if (game.cover) { const i = el("img", { src: game.cover, alt: "" }); i.onerror = () => i.remove(); $("cover").append(i); }
  $("acts").append(el("a", { className: "btn plain", href: "/player?id=" + id, textContent: "Play" }));
  facts = await fetch("/api/games/" + id, { credentials: "same-origin" }).then((x) => (x.ok ? x.json() : {})).catch(() => ({}));
  draw();
  const rows = () => [...$("side").querySelectorAll(".it")];
  if (game.manual) { mark(rows()[1]); frame(game.manual, "Manual"); } else aboutView(rows()[0]);
  found = await fetch("/api/lore/found?id=" + id, { credentials: "same-origin" }).then((x) => x.json()).catch(() => []);
  if (!Array.isArray(found)) found = []; draw();
  await autoKeep();
};
start().catch(() => $("view").replaceChildren(el("div", { className: "empty", textContent: "Something went wrong. Try again in a moment." })));
