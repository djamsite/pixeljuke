import { chosen, dropped, panel } from "/bulk.js";
import { cards } from "/card.js";
import { cards as themeCards, controls } from "/console.js";
import { HEART, HOLLOW, STAR, calm, clock, h, icon, logo, many, mb, pic, raw, svg, pattern } from "/ui.js";
import { MODES, Sound, show as visuals } from "/visuals.js";
const $ = (id) => document.getElementById(id);
let named = ""; let toastT; const toast = (t) => { $("toast").textContent = t; $("toast").classList.add("on"); clearTimeout(toastT); toastT = setTimeout(() => $("toast").classList.remove("on"), 5000); };

const api = async (path, body) => {
  let r; try { r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Pixeljuke": "1" }, body: JSON.stringify(body) } : {}); } catch { throw Error("Pixeljuke does not answer. Is it still running?"); }
  const d = await r.json().catch(() => ({}));
  if (r.status === 401 && !$("app").hidden) { audio.pause(); tv.close(); door(); }
  if (!r.ok) throw Error(d.error || "Something went wrong.");
  return d;
};
const guard = (f) => async (...a) => { try { return await f(...a); } catch (e) { toast(e.message); } };
const btn = (label, onclick, plain, ic) => h("button", { class: "btn" + (plain ? " plain" : ""), type: "button", onclick: guard(async (e) => { const b = e.currentTarget; b.disabled = true; try { await onclick(); } finally { b.disabled = false; } }) }, ic && icon(ic), label);
const form = (send, ...kids) => h("form", { onsubmit: guard(async (e) => { e.preventDefault(); const f = e.currentTarget, b = f.querySelector("button[type=submit]"); b.disabled = true; try { await send(Object.fromEntries(new FormData(f)), f); } finally { b.disabled = false; } }) }, ...kids);
const field = (label, name, type, more = {}, hint) => h("label", {}, label, hint && h("small", {}, hint), h("input", { name, type, required: true, ...more }));
const top = (title, text, ...right) => h("div", { class: "top" }, h("div", {}, h("h1", {}, title), text && h("p", { class: "soft" }, text)), right.length ? h("div", { class: "row" }, ...right) : null);

/* ---------- favourites, scores, boxes ---------- */
const favs = { albums: new Set(), songs: new Set(), games: new Set() };
const loadFavs = async () => { const d = await api("favs"); for (const k in favs) favs[k] = new Set(d[k]); };
const heart = (kind, id, name, big) => {
  const b = h("button", { type: "button", class: big ? "btn plain heart" : "heart" });
  const draw = () => { const on = favs[kind].has(id); b.replaceChildren(svg("0 0 9 8", on ? HEART : HOLLOW, "i"), big ? "Favourite" : ""); b.setAttribute("aria-pressed", on); if (!big) b.setAttribute("aria-label", "Favourite: " + name); };
  b.onclick = guard(async (e) => { e.stopPropagation(); const on = !favs[kind].has(id); await api("fav", { kind, id, on }); on ? favs[kind].add(id) : favs[kind].delete(id); draw(); });
  draw(); return b;
};
const stars = (score) => {
  if (!score) return null;
  const row = () => { const x = h("span", {}); for (let i = 0; i < 5; i++) x.append(svg("0 0 11 10", STAR)); return x; }, lit = row(); lit.className = "lit"; lit.style.width = score + "%";
  return h("div", { class: "score" }, h("div", { class: "stars", role: "img", "aria-label": `${score} of 100` }, row(), lit), h("b", { "aria-hidden": "true" }, (score / 10).toFixed(1)));
};
const SPINE = ["#ff4f79", "#ff8a3d", "#4fc3b0", "#fff6df", "#8f7be0", "#ffd23f"];
const spine = (t) => { let n = 7; for (const c of t) n = (n * 31 + c.codePointAt(0)) >>> 0; return SPINE[n % SPINE.length]; };
// A box you can turn: the flat cover in front, sides drawn by us
const box = (g, big) => {
  const face = h("div", { class: "face" }), b = h("div", { class: "b3" }, h("div", { class: "side left" }, h("span", {}, g.name)), h("div", { class: "side right" }), h("div", { class: "side lid" }), face), wrap = h("div", { class: "turn" + (big ? " big" : "") }, b);
  b.style.setProperty("--c", spine(g.platform)); const src = big ? g.cover : g.small;
  const plain = () => face.replaceChildren(pattern(g.name)); if (src) { const i = h("img", { src, alt: "", loading: big ? null : "lazy" }); i.onload = () => b.style.setProperty("--r", Math.min(1.45, Math.max(0.55, i.naturalWidth / i.naturalHeight))); i.onerror = plain; face.append(i); } else plain();
  if (matchMedia("(prefers-reduced-motion:reduce)").matches) return wrap;
  wrap.onpointermove = (e) => { const q = wrap.getBoundingClientRect(), x = (e.clientX - q.left) / q.width - 0.5, y = (e.clientY - q.top) / q.height - 0.5; b.style.setProperty("--ry", -x * 80 + "deg"); b.style.setProperty("--rx", y * -24 + "deg"); };
  wrap.onpointerleave = () => { b.style.removeProperty("--ry"); b.style.removeProperty("--rx"); };
  return wrap;
};

/* ---------- player ---------- */
const gameAt = { platform: "", sort: "best", q: "", favPlatform: "", favSort: "added", missedPlatform: "", missedSort: "best", topPlatform: "", topSort: "best" };
// Where a video comes from. YouTube is the sharp one, your own clips are small but start at once.
const SOURCES = [["best", "Best quality"], ["first", "Clips first"], ["own", "Clips only"], ["youtube", "YouTube only"]], from2 = () => (SOURCES.some(([k]) => k === localStorage.src) ? localStorage.src : "own");
// The shelves: all games, and three that show a part or more
const SHELVES = [["", "Shelf", "All games"], ["fav", "Favourites", "Favourite games"], ["missed", "Missed", "Games you miss"], ["top", "Top 100", "Top 100"]];
// Without games of your own there are only the lists from IGDB
const onlyLists = () => about.mode === "lists", shelves = () => (onlyLists() ? [["top", "Top 100", "Top 100"], ["missed", "More", "More games"]] : SHELVES);
const home = () => (about.mode === "folder" ? "your games folder" : "RomM");
const audio = $("audio"); let queue = [], at = -1, mix = false, tries = 0, retryT, slowT, wanted = false, joining = false;
const cur = () => queue[at], sound = new Sound(audio), deaf = new Set(), busy = () => !!cur() && (!audio.paused || joining);
// Music and a game video can run together: the one you started last has the sound
let yielded = false; const quietVideo = () => { const was = tv.sounding; yielded = false; tv.mute(true); if (was) askEar(4000, true); };
const hushMusic = () => { const on = busy(); if (on) toggle(); wanted = false; yielded ||= on; };
// A station may need a while to answer. Until sound comes, say so; after 15 seconds ask it again.
const join = (on) => { if (on && joining) return; joining = on; clearTimeout(slowT); if (on) slowT = setTimeout(() => { tries = Math.max(tries, 2); joining = false; again(); }, 15000); paint(); };
const load = (i) => {
  clearTimeout(retryT); at = i; const t = cur(); if (!t) return;
  // A secure page may not play a plain http station, so that one comes through our own server
  const src = location.protocol === "https:" && t.src.startsWith("http:") ? "/media/station?url=" + encodeURIComponent(t.src) : t.src, ours = src !== t.src;
  quietVideo();
  // Ask the station if the page may hear it, for the visuals. If it says no, it is loaded again in the plain way.
  audio.removeAttribute("src"); t.live && !ours && Sound.can && !deaf.has(t.src) ? (audio.crossOrigin = "anonymous") : audio.removeAttribute("crossorigin"); audio.src = src; wanted = true; joining = false; join(!!t.live); audio.play().catch((e) => { if (e.name === "NotAllowedError") { wanted = false; join(false); } });
  words(); shown(); mark();
};
const words = () => {
  const t = cur(); for (const x of ["song", "ssong"]) $(x).textContent = t ? t.title : "Pixeljuke"; for (const x of ["from", "sfrom"]) $(x).textContent = t ? t.from : "Press play for a random song"; $("song").title = t ? t.title : ""; $("art").disabled = !t?.album; $("art").parentElement.classList.toggle("way", !!t?.album);
  $("art").replaceChildren(t ? pic(t.cover, t.seed, t.sample) : ""); $("live").hidden = !t?.live; for (const x of ["at", "len"]) $(x).hidden = !t || !!t.live; $("seek").hidden = !t || !!t.live;
};
const start = (list, i) => { tries = 0; queue = list; load(i); if (list[i]?.album) api("music/played", { id: list[i].album }).catch(() => {}); };
// Random songs from all albums. When they run out, new ones follow.
const art = (id, a) => (a.cover ? `/media/c${id}?${a.cover}` : a.art); // the end changes when the picture does
const songOf = (t) => ({ key: t.id, src: "/media/" + t.id, title: t.title, from: t.from, cover: art(t.album, t), seed: t.album, sample: t.from.split(" - ").pop(), album: t.album });
const songsOf = (a) => a.tracks.map((t) => ({ key: t.id, src: "/media/" + t.id, title: t.title, from: [t.by || a.by, a.name].filter(Boolean).join(" - "), by: t.by, disc: t.disc, cover: art(a.id, a), seed: a.id, sample: a.name, album: a.id }));
// While a game plays, the music can come from its years: songs of the 80s with a game of the 80s
const era = () => { const y = tv.game?.year; if (!y || localStorage.era === "0") return ""; const d = Math.floor(y / 10) * 10; return "?" + new URLSearchParams({ from: d, to: d + 9 }); };
const lucky = async () => { let list = era() ? (await api("music/random" + era())).map(songOf) : []; if (!list.length) list = (await api("music/random")).map(songOf); if (!list.length) throw Error("There is no music yet. Get some on the Free music page."); if (list.length > 1 && list[0].key === cur()?.key) list.push(list.shift()); list.endless = true; start(list, 0); };
const step = (n) => { if (cur()?.live || !queue.length) return; if (mix && n > 0 && queue.length > 1) { let r; do r = Math.floor(Math.random() * queue.length); while (r === at); return load(r); } if (at + n < 0) return void (audio.currentTime = 0); if (at + n < queue.length) load(at + n); else if (queue.endless) guard(lucky)(); else { wanted = false; paint(); } };
const toggle = () => { if (!cur()) return; if (audio.paused && !joining) { if (cur().live) return load(at); wanted = true; quietVideo(); audio.play().catch(() => {}); } else { wanted = false; clearTimeout(retryT); audio.pause(); join(false); if (cur().live) { audio.removeAttribute("src"); audio.load(); } } };
const mark = () => {
  document.querySelectorAll("[data-album]").forEach((e) => e.classList.toggle("on", !!cur() && e.dataset.album === cur().album));
  document.querySelectorAll("[data-play]").forEach((e) => { const on = e.dataset.play === cur()?.key; e.classList.toggle("on", on); if (e.classList.contains("song")) on ? e.setAttribute("aria-current", "true") : e.removeAttribute("aria-current"); const b = e.querySelector(".listen"); if (b) { const wait = on && joining, now = on && !audio.paused; b.classList.toggle("wait", wait); b.replaceChildren(wait ? h("span", { class: "dots", "aria-hidden": "true" }, h("i"), h("i"), h("i")) : icon(now ? "pause" : "play"), h("span", {}, wait ? "Connecting" : now ? "Stop" : "Listen")); } });
};
// From the player to the song in its album
const find = () => { const t = cur(); if (!t?.album) return; seekSong = true; if (location.hash === "#music/" + t.album) show(); else go("music/" + t.album); };
let seekSong = false; $("art").onclick = find; $("art").nextElementSibling.onclick = find;
const fill = (r) => r.style.setProperty("--p", (r.value / r.max) * 100 + "%");
for (const ev of ["play", "pause", "emptied"]) audio.addEventListener(ev, () => paint());
audio.addEventListener("playing", () => { tries = 0; join(false); });
audio.addEventListener("waiting", () => { if (cur()?.live && wanted) join(true); });
audio.addEventListener("ended", () => (cur()?.live ? again() : step(1)));
audio.addEventListener("timeupdate", () => { if (cur()?.live) return; $("at").textContent = clock(audio.currentTime); $("len").textContent = "of " + clock(audio.duration); if (!seeking) { $("seek").value = audio.duration ? (audio.currentTime / audio.duration) * 1000 : 0; fill($("seek")); } });
const again = () => { if (!wanted) return; if (tries++ < 3) { join(true); retryT = setTimeout(() => wanted && load(at), 1500 * tries); } else { wanted = false; audio.pause(); join(false); toast("This station does not answer. Try another one."); } };
audio.addEventListener("error", () => { if (!cur() || !audio.getAttribute("src")) return; if (cur().live && audio.crossOrigin && !deaf.has(cur().src)) { deaf.add(cur().src); return wanted && load(at); } if (cur().live) return again(); toast(`Your browser cannot play "${cur().title}".`); if (tries++ < 3) step(1); });
let seeking = false; $("seek").addEventListener("input", () => { seeking = true; fill($("seek")); }); $("seek").addEventListener("change", () => { seeking = false; if (audio.duration) audio.currentTime = ($("seek").value / 1000) * audio.duration; });

/* ---------- the screen: a game or a moving picture ---------- */
// YouTube's player tells the page how it goes: removed or blocked trailers, and the end
const YT = "https://www.youtube-nocookie.com";
const trailer = (g, quiet, on) => {
  const f = h("iframe", { src: `${YT}/embed/${g.tube}?` + new URLSearchParams({ autoplay: 1, mute: quiet ? 1 : 0, rel: 0, playsinline: 1, enablejsapi: 1, origin: location.origin }), title: (g.walk ? "Walkthrough of " : "Trailer of ") + g.name, allow: "autoplay; encrypted-media; fullscreen; picture-in-picture", allowfullscreen: true, referrerpolicy: "strict-origin-when-cross-origin" });
  const say = (m) => f.contentWindow?.postMessage(JSON.stringify({ id: 1, channel: "widget", ...m }), YT), tell = (func, ...args) => say({ event: "command", func, args }); let done = false, was = quiet, asked = 0;
  f.mute = (x) => { was = x; asked = Date.now(); tell(x ? "mute" : "unMute"); }; f.volume = (v) => tell("setVolume", Math.round(v * 100)); f.run = (x) => tell(x ? "playVideo" : "pauseVideo");
  f.onload = () => { say({ event: "listening" }); for (const e of ["onError", "onStateChange"]) tell("addEventListener", e); };
  const hear = (e) => {
    if (!f.isConnected) return removeEventListener("message", hear); if (e.origin !== YT || e.source !== f.contentWindow || done) return;
    let m; try { m = JSON.parse(e.data); } catch { return; }
    // Somebody used the sound button inside YouTube's own player
    if (typeof m.info?.muted === "boolean" && m.info.muted !== was && Date.now() - asked > 1500) { was = m.info.muted; on.sound(was); }
    if (m.event === "onError") { done = true; if ([100, 101, 150].includes(+m.info)) api("videos/gone", { tube: g.tube }).catch(() => {}); on.gone(); } else if (m.event === "onStateChange") { if (m.info === 1) on.playing(); else if (m.info === 2) on.resting(); else if (m.info === 0) { done = true; on.ended(); } }
  };
  addEventListener("message", hear); return f;
};
let about = {}; const learn = async () => { [about] = await Promise.all([api("videos/info"), loadFavs()]); };
const tube = $("tube"), tv = {
  on: false, muted: false, running: false, kind: "", list: [], n: -1, misses: 0, turn: 0, asks: 0,
  get game() { return this.on ? this.list[this.n] : null; }, get sounding() { return this.on && !this.muted; }, get player() { return tube.querySelector("video,iframe"); },
  async start({ first = "", kind = "" } = {}) {
    const my = ++this.turn; if (!this.on) { this.muted = localStorage.vmute === "1" || busy(); await learn(); if (my !== this.turn) return; }
    if (onlyLists() && kind !== "missed") kind = "top"; this.kind = kind; const P = kind ? kind + "Platform" : "platform";
    const [yf, yt] = (localStorage.years || "").split("-"), list = await api("videos?" + new URLSearchParams({ platform: gameAt[P], source: from2(), only: kind, first, ...(yf && kind !== "top" && kind !== "missed" && { from: yf, to: yt }) })); if (my !== this.turn) return;
    if (!list.length) return toast(kind === "fav" ? "No favourite with a video here yet." : localStorage.years ? "No video from those years here. Pick other years." : "No video here. Pick another console or source."); this.list = list; this.n = -1; this.on = true; this.ask = this.muted && busy(); this.move(1); picture();
  },
  move(d) {
    if (!this.on) return; if (this.n + d >= this.list.length) return void guard(() => this.start({ kind: this.kind }))(); this.n = Math.max(0, this.n + d); const g = this.game; if (g?.id) localStorage.lastGame = g.id; upNext(null); if (!this.muted) hushMusic(); shown();
    this.last = this.play(g);
  },
  // From YouTube: somebody playing the game. If there is none, the trailer, and else the clip.
  async play(g) {
    const my = ++this.asks; this.later = null;
    if (g.id > 0 && (from2() === "youtube" || (from2() === "best" && !g.video))) {
      const t = setTimeout(() => my === this.asks && this.put(h("p", {}, "Looking for a walkthrough.")), 250); let r = null; try { r = await api(`games/${g.id}/walk`); } catch { /* then the trailer */ } clearTimeout(t); if (my !== this.asks) return;
      if (r?.full && !this.told) { this.told = true; toast("YouTube allows no more searches for now. New games show their trailer until then."); } if (r?.tube) return this.youtube(g, r.tube, true);
    }
    return g.video ? this.clip(g.video) : this.youtube(g, g.tube);
  },
  // The plain YouTube player with nothing on top of it: that is what YouTube asks for.
  youtube(g, id, walk) {
    if (document.hidden) return void (this.later = () => this.youtube(g, id, walk));
    const gone = () => { if (walk && this.misses++ < 5) return this.play(g); if (walk && g.tube && g.tube !== id) return this.youtube(g, g.tube); if (g.clip) { toast("YouTube no longer has this video. Here is your clip."); return this.clip(g.clip); } if (this.misses++ < 8) { toast(`YouTube no longer has the video of ${g.name}. Next game.`); this.move(1); } else this.put(h("p", {}, "YouTube does not show these videos. Choose Clips only on the Games page.")); };
    this.put(trailer({ name: g.name, tube: id, walk }, this.muted, { sound: (x) => this.mute(x), ended: () => this.move(1), playing: () => { this.misses = 0; this.runs(true); this.loud(); }, resting: () => this.runs(false), gone }));
  },
  clip(url) {
    const v = h("video", { src: url, controls: true, controlslist: "nofullscreen", playsinline: true }); v.muted = this.muted; v.volume = loudness(); v.onvolumechange = () => { if (v.isConnected) this.mute(v.muted); }; v.onended = () => this.move(1); v.ontimeupdate = () => upNext(v); v.onloadedmetadata = v.onresize = () => { fill2(); if (v.isConnected) from(); }; v.onplaying = () => { this.misses = 0; this.runs(true); if (this.ask) { this.ask = false; askEar(4000, true); } }; v.onpause = () => v.isConnected && this.runs(false);
    v.onerror = () => { if (!v.isConnected) return; if (this.misses++ < 5) this.move(1); else this.put(h("p", {}, about.mode === "folder" ? "This browser cannot play these clips. MP4 with H.264 works everywhere." : "RomM does not send its videos. Can this device open RomM?")); }; this.put(v); v.play().catch((e) => { if (e.name === "NotAllowedError") { v.muted = true; v.play().catch(() => {}); } });
  },
  put(x) { upNext(null); this.covered = this.waits = false; tube.classList.remove("covered"); const old = tube.querySelector("video"); tube.replaceChildren(x); old?.pause(); tube.hidden = false; $("vis").hidden = true; from(); paint(); stir(); },
  runs(x) { this.running = x; paint(); }, loud() { const p = this.player; if (p?.volume instanceof Function) p.volume(loudness()); else if (p) p.volume = loudness(); },
  // Music that already plays goes on, and the video joins in without sound
  mute(x) { if (x === this.muted) return; this.muted = x; const p = this.player; if (p?.mute) p.mute(x); else if (p) p.muted = x; if (this.on) { if (!x) hushMusic(); else if (yielded) { yielded = false; if (audio.paused && !joining) toggle(); } } paint(); },
  flip() { localStorage.vmute = this.muted ? "0" : "1"; this.mute(!this.muted); },
  toggle() { const p = this.player; if (!p) return this.move(0); this.waits = false; const x = !this.running; if (p.run) p.run(x); else x ? p.play().catch(() => {}) : p.pause(); },
  close() { this.turn++; this.asks++; this.later = null; if (!this.on) return; const back = yielded && !this.muted; this.on = this.running = false; this.muted = true; const old = tube.querySelector("video"); tube.replaceChildren(); old?.pause(); tube.hidden = true; $("vis").hidden = false; yielded = false; if (back && audio.paused && !joining) toggle(); shown(); picture(); big.wake(); paint(); },
  // While something lies on YouTube's player, it waits and is not shown
  cover(x) { const p = tube.querySelector("iframe"); if (!p || x === this.covered) return; this.covered = x; tube.classList.toggle("covered", x); if (x) { this.wasOn = this.running; p.run(false); } else if (this.wasOn) p.run(true); },
  // Nobody sees the page: a clip from RomM plays on, like music. YouTube allows no hidden player, so that one waits and goes on when the page is back.
  rest(gone) {
    if (!gone && this.later) { const go = this.later; this.later = null; return go(); }
    const p = this.player; if (!p || gone === !!this.waits || (gone && (!this.running || (this.muted && !p.run)))) return; this.waits = gone;
    if (p.run) p.run(!gone); else if (!gone && p.paused) p.play().catch(() => { p.muted = true; p.play().catch(() => {}); }); // a phone may have paused it
  },
};
document.addEventListener("visibilitychange", () => { tv.rest(document.hidden); });
// In the last five seconds of a clip: which game comes next. Skip takes that one out.
const upNext = (v) => {
  const u = $("upnext"), g = v && tv.on ? tv.list[tv.n + 1] : null, left = v ? v.duration - v.currentTime : 99;
  if (!g || !(left <= 5.5) || v.paused) { u.hidden = true; return; }
  if (u.hidden || u.dataset.id !== String(g.id)) {
    u.dataset.id = g.id; u.replaceChildren(h("i", { class: "mini" }, pic(g.small || g.cover, g.name)), h("div", {}, h("small", {}, "Up next"), h("b", {}, g.name), h("small", {}, [g.platform, g.year].filter(Boolean).join(", "))),
      h("button", { type: "button", class: "btn plain", onclick: () => { tv.list.splice(tv.n + 1, 1); u.hidden = true; upNext(v); } }, "Skip"));
  }
  u.hidden = false;
};
const NAMES = [["game", "Game"], ["mix", "Mix"], ...MODES]; let mode = MODES.some(([k]) => k === localStorage.visual) ? localStorage.visual : "mix", mixNow = "swirl", mixT = 0;
const big = visuals($("vis"), sound, { mode: () => { if (mode !== "mix") return mode; if (performance.now() - mixT > 25000) { mixT = performance.now(); const rest = MODES.filter(([k]) => k !== mixNow); mixNow = rest[Math.floor(Math.random() * rest.length)][0]; } return mixNow; } });
const wake = () => { if (!calm) big.wake(); }; for (const ev of ["playing", "pause", "emptied"]) audio.addEventListener(ev, wake); addEventListener("resize", () => big.wake()); document.addEventListener("visibilitychange", wake);
const picture = () => { dials.picture(NAMES, tv.on ? 0 : NAMES.findIndex(([k]) => k === mode)); shown(); };
const turnPicture = (d) => pictureAt(((tv.on ? 0 : NAMES.findIndex(([k]) => k === mode)) + d + NAMES.length) % NAMES.length);
const pictureAt = (i) => { const k = NAMES[i][0]; if (k === "game" && tv.on) return; if (k === "game") return guard(() => tv.start({ kind: page() === "games" ? kindNow : "", first: localStorage.lastGame || "" }))(); mode = localStorage.visual = k; mixT = 0; tv.on ? tv.close() : picture(); big.wake(); };
const turnVisual = () => { const i = MODES.findIndex(([k]) => k === (mode === "mix" ? mixNow : mode)); mode = localStorage.visual = MODES[(i + 1) % MODES.length][0]; picture(); big.wake(); }; $("vis").onclick = turnVisual;
// On a wide window nothing scrolls but the list. Either the list is open under a small screen, or the screen has all the room.
let listAt = 0; const roomy = matchMedia("(min-width:1100px)"), grow = (x) => {
  if (!x && whole) { fromList = true; return void leave(); } if (x === $("app").classList.contains("big")) return; card.shut(); if (x) { listAt = $("low").scrollTop; edge(); } $("app").classList.toggle("big", x); if (!x) $("low").scrollTop = listAt;
  big.wake();
};
// Under the big screen the tops of the boxes from the list peek out: press them and the list slides in
const LISTS = { music: "Your albums", free: "Free music", radio: "Your stations", games: "Games shelf", play: "Games to play", lore: "Lore of your games", settings: "Settings" };
const edge = () => {
  const word = page() === "games" && kindNow ? SHELVES.find(([k]) => k === kindNow)[2] : LISTS[page()], all = [...$("main").querySelectorAll(".boxes .game, .rw, .item")], near = Math.max(0, all.findIndex((e) => e.offsetParent && e.offsetTop + e.offsetHeight > $("low").scrollTop));
  const some = [...all.slice(near), ...all.slice(0, near)].slice(0, 32).map((e) => { const name = e.querySelector("b")?.textContent || "", img = e.querySelector("img"), i = h("i", {}, pic(img?.getAttribute("src"), name)); i.style.setProperty("--c", spine(name)); i.firstChild.loading = "eager"; return i; });
  $("edge").replaceChildren(h("span", {}, icon("rise"), word), ...some); $("edge").setAttribute("aria-label", "Open: " + word);
};
$("edge").onclick = () => { grow(false); $("main").focus({ preventScroll: true }); };
let edgeT; new MutationObserver(() => { clearTimeout(edgeT); edgeT = setTimeout(() => $("app").classList.contains("big") && edge(), 150); }).observe($("main"), { childList: true, subtree: true });
// The big screen has three sizes. The controls beside it shrink to make room.
const size = (n) => { $("app").dataset.size = localStorage.size = n; $("sizes").querySelectorAll("button:not(#full)").forEach((b, i) => b.setAttribute("aria-pressed", i === n)); big.wake(); };
$("sizes").prepend(...["Normal", "Wide", "Widest"].map((t, i) => h("button", { type: "button", "aria-label": t + " screen", title: t + " screen", onclick: () => { fromList = false; if (whole) leave(); size(i); grow(true); } }, svg("0 0 24 24", ["M8 8h8v8H8z", "M5 6h14v12H5z", "M2 4h20v16H2z"][i], "i")))); size([1, 2].find((n) => String(n) === localStorage.size) || 0);
// In the bigger sizes a clip fills the screen: partly stretched, partly cut off at two edges.
// An upright arcade picture would lose too much, so that one stays whole.
// With the game info folded away the screen is wider than a clip can fill. Then the clip keeps the widest size
// it can fill, never smaller than with the info open, and a soft glow of the clip fills the sides.
let barred = false;
const fill2 = () => {
  const v = tube.querySelector("video"); if (!v?.videoWidth) return void (barred = false); const ratio = v.videoWidth / v.videoHeight, alone = document.fullscreenElement === v, H = tube.clientHeight;
  const may = !alone && (whole || (roomy.matches && $("app").matches('.big:not([data-size="0"])'))), capped = may && !whole && ratio >= 1 && $("side").classList.contains("tucked") && tube.clientWidth / H / ratio >= 1.7;
  const W = capped ? Math.floor(H * ratio * 1.69) : tube.clientWidth; v.style.width = capped ? W + "px" : "";
  const wide = W / H / ratio, off = Math.max(wide, 1 / wide);
  const on = may && off < 1.7;
  barred = (on ? W : Math.min(W, H * ratio)) < tube.clientWidth * 0.96; const cut = Math.max(0, (1 - Math.max(1.15, off ** 0.65) / off) * 50).toFixed(2) + "%", crop = CSS.supports("object-view-box", "inset(1%)");
  v.style.objectFit = !on ? "contain" : crop || off <= 1.15 ? "fill" : "cover"; v.style.objectViewBox = on && crop ? `inset(${wide > 1 ? cut + " 0" : "0 " + cut})` : "none";
};
new ResizeObserver(fill2).observe(tube);
const glow = $("glow"), glowPen = glow.getContext("2d");
setInterval(() => {
  const v = tube.hidden ? null : tube.querySelector("video"), show = !!v && barred && !document.hidden && localStorage.glow !== "0"; glow.hidden = !show;
  if (show && !v.paused && v.readyState >= 2) try { glowPen.drawImage(v, 0, 0, glow.width, glow.height); } catch {}
}, 200);
// Full screen is the whole player: the picture, and under it a slim bar with all keys. Nothing lies on the picture.
let whole = false, fromList = false; const root = document.documentElement;
const whole_ = (x) => {
  if (x === whole) return; whole = x; if (x) { fromList = !$("app").classList.contains("big"); grow(true); } $("app").classList.toggle("fs", x); if (!x && fromList) grow(false);
  $("full").replaceChildren(icon(x ? "small" : "full"), ...(x ? [h("span", {}, "Exit"), h("span", { class: "xtra" }, "full screen")] : [])); $("full").title = x ? "" : "Full screen"; $("full").setAttribute("aria-label", x ? "Exit full screen" : "Full screen"); fill2(); big.wake(); stir();
};
// In full screen the bar goes away when nobody moves for a while, and comes back at the first move.
// Not over YouTube: that page tells us nothing about the mouse, so the bar could not come back.
let stillT, spot = "", woken = 0; const still = (x) => $("app").classList.toggle("still", x);
const stir = () => {
  still(false); clearTimeout(stillT); if (!whole) return;
  stillT = setTimeout(() => { const plays = tv.running || !audio.paused, busyBar = document.querySelector(".keys:hover,.strip:hover,.mitte :is(button,input):focus-visible,#pop"); if (!plays || busyBar || tube.querySelector("iframe")) return stir(); still(true); }, 3000);
};
// A mouse that did not move does not count: browsers also report that when the picture changes size
document.addEventListener("pointermove", (e) => { const at = e.screenX + "," + e.screenY; if (at !== spot) { spot = at; if (whole) stir(); } });
document.addEventListener("pointerdown", (e) => { if (!whole) return; if (e.pointerType !== "mouse" && $("app").classList.contains("still")) woken = Date.now(); stir(); }, true);
// The touch that brings the bar back does nothing else
document.addEventListener("click", (e) => { if (Date.now() - woken < 700) { woken = 0; e.preventDefault(); e.stopPropagation(); } }, true);
document.addEventListener("keydown", () => whole && stir(), true);
// A browser in the middle of a change refuses, so ask again until it is out
let going = 0; const leave = async () => {
  const my = ++going; whole_(false);
  for (let calm2 = 0, i = 0; calm2 < 4 && i < 30 && my === going; i++) { if (document.fullscreenElement) { calm2 = 0; await document.exitFullscreen().catch(() => {}); } else calm2++; await new Promise((r) => setTimeout(r, 60)); }
};
// A browser that refuses still fills its window
const full = () => { if (whole || document.fullscreenElement) return void leave(); going++; whole_(true); root.requestFullscreen?.().catch(() => {}); };
// YouTube and some browsers have their own key for full screen in the video. When the screen is full already, that key means: back to the page.
document.addEventListener("fullscreenchange", () => { const e = document.fullscreenElement; if (whole && e !== root) leave(); else fill2(); });
$("full").append(icon("full")); $("full").title = "Full screen"; $("full").setAttribute("aria-label", "Full screen");
// The box of the game beside the big screen, never on top of it
// A photo of the console beside the button, when there is one for it. The names are as RomM and IGDB give them.
const CONSOLES = new Set(["game-boy", "game-boy-color", "game-boy-advance", "super-famicom", "super-nintendo-entertainment-system", "nintendo-entertainment-system", "nintendo-64", "playstation", "playstation-2", "playstation-portable", "sega-mega-drive-genesis", "sega-cd", "sega-game-gear", "sega-saturn", "dreamcast", "neo-geo-aes", "neo-geo-cd", "neo-geo-pocket", "nintendo-3ds", "nintendo-ds", "nintendo-gamecube", "wii", "wii-u", "nintendo-switch"]);
const ALSO = { "snes": "super-nintendo-entertainment-system", "super-nes": "super-nintendo-entertainment-system", "nes": "nintendo-entertainment-system", "famicom": "nintendo-entertainment-system", "family-computer": "nintendo-entertainment-system", "n64": "nintendo-64", "ps1": "playstation", "psx": "playstation", "ps2": "playstation-2", "psp": "playstation-portable", "sega-mega-drive": "sega-mega-drive-genesis", "sega-genesis": "sega-mega-drive-genesis", "mega-drive": "sega-mega-drive-genesis", "genesis": "sega-mega-drive-genesis", "sega-mega-cd": "sega-cd", "mega-cd": "sega-cd", "game-gear": "sega-game-gear", "sega-dreamcast": "dreamcast", "neo-geo-pocket-color": "neo-geo-pocket", "neo-geo-aes-home": "neo-geo-aes", "gamecube": "nintendo-gamecube", "switch": "nintendo-switch", "3ds": "nintendo-3ds", "new-nintendo-3ds": "nintendo-3ds", "ds": "nintendo-ds", "gameboy": "game-boy", "gbc": "game-boy-color", "gba": "game-boy-advance", "saturn": "sega-saturn" };
// Arcade games get a cabinet, in one of six colours: the same game always the same one
const CABINETS = ["white", "red", "blue", "black", "yellow", "purple"], ARCADE = new Set(["mame", "naomi", "arcade", "neo-geo-mvs", "fbneo", "fba", "cps1", "cps2", "cps3", "atomiswave"]);
const photo = (name, id, link) => {
  const k = String(name || "").toLowerCase().replace(/&/g, "and").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""), s = CONSOLES.has(k) ? k : ALSO[k];
  if (s) return "/consoles/" + s + ".webp";
  // MAME: RomM's own cabinet picture, straight from RomM
  if (k === "mame" && id > 0 && /^https?:\/\//.test(link || "")) return new URL(link).origin + "/assets/platforms/mame.svg";
  return ARCADE.has(k) ? "/consoles/arcade-" + CABINETS[Math.abs(Number(id) || 0) % CABINETS.length] + ".webp" : "";
};
// Play opens the game in RomM's own player in a new tab: the video and music here stop first
const playLink = (g, cls = "btn") => g.play && h("a", { class: cls + " playit", href: g.play, target: "_blank", rel: "noopener noreferrer", title: "Play it in RomM, in a new tab", onclick: () => { if (tv.running) tv.toggle(); hushMusic(); } }, icon("play"), "Play");
const goRow = (g) => {
  const open = g.link && h("a", { class: "btn plain", href: g.link, target: "_blank", rel: "noopener noreferrer" }, g.id > 0 ? (g.play ? "RomM" : "Open in RomM") : "Open in IGDB"), src = photo(g.platform, g.id, g.link);
  const link = g.play ? h("div", { class: "two" }, playLink(g), open) : open;
  if (!src) return link || "";
  const img = h("img", { src, alt: "", decoding: "async" }), card = h("div", { class: "con", title: g.platform }, img, h("small", {}, g.platform));
  img.onerror = () => card.remove();
  return h("div", { class: "go" }, h("div", { class: "pair" + (link ? "" : " solo") }, link || "", card));
};
// The panel folds away after 30 seconds so the video gets the room. A click on its edge brings it back for another 30.
// Not while the mouse is on it or a list in it is open: then it waits until that is over.
// How long is chosen in Settings, on each device: 15, 30 or 60 seconds, or never. A ring round the fold key shows the time left.
// i or B on a controller: the game info open or folded. In full screen, the tag with the name.
const panelKey = () => { if (whole || !$("app").classList.contains("big")) return tv.game && tag(tv.game); if ($("side").hidden) return; $("side").classList.contains("tucked") ? untuck() : tuckNow(); };
// ? or Select: every key on one card
const KEYS = [["\u2190 \u2192", "Previous or next game, or picture"], ["i", "Show or hide the game info"], ["m", "Sound of the video on or off"], ["f", "Full screen"], ["w", "Wider screen"], ["l", "Big screen on or off"], ["Esc", "Leave full screen, close a card"], ["?", "This card"]];
window.pjPlay = playLink;
const PADKEYS = [["A", "Play or pause"], ["B", "Show or hide the game info"], ["D-pad \u2190 \u2192", "Previous or next"], ["D-pad \u2191 \u2193", "Louder or softer"], ["Start", "Full screen"], ["Select", "This card"]];
const help = () => {
  if (document.getElementById("keys")) return document.getElementById("keys").remove();
  const list = (t, rows) => [h("h3", {}, t), h("dl", {}, rows.map(([k, v]) => h("div", {}, h("dt", {}, h("kbd", {}, k)), h("dd", {}, v))))];
  const el = h("div", { id: "keys", role: "dialog", "aria-label": "Keys", onclick: (e) => e.target === el && el.remove() }, h("div", { class: "in" }, h("h2", {}, "Keys"), ...list("Keyboard", KEYS), ...list("Game controller", PADKEYS), h("button", { type: "button", class: "btn", onclick: () => el.remove() }, "Close")));
  document.body.append(el); el.querySelector("button").focus();
};
addEventListener("keydown", (e) => { if (e.key === "Escape" && document.getElementById("keys")) { document.getElementById("keys").remove(); e.stopPropagation(); } }, true);
// Sleep timer: everything stops after so long. Only this page, it ends with a reload.
let sleepT = 0, sleepAt = 0;
const sleep = (min) => {
  clearTimeout(sleepT); sleepAt = min ? Date.now() + min * 60000 : 0; if (!min) return;
  sleepT = setTimeout(() => { sleepAt = 0; if (!audio.paused) toggle(); if (tv.running) tv.toggle(); toast("Sleep timer: everything stopped. Good night."); paint(); }, min * 60000);
};
// A game controller: buttons as in the standard layout. Polled only while one is there.
let padRun = 0, padWas = [];
const vol = (d) => { level = Math.max(0, Math.min(30, level + d)); silent = false; localStorage.level = level; louder(); };
const PAD = { 0: () => press(), 1: () => panelKey(), 8: () => help(), 9: () => full(), 12: () => vol(2), 13: () => vol(-2), 14: () => $("prev").click(), 15: () => $("next").click() };
const padLoop = () => {
  const pad = [...(navigator.getGamepads?.() || [])].find(Boolean); if (!pad) { padRun = 0; padWas = []; return; }
  padRun = requestAnimationFrame(padLoop); const now = pad.buttons.map((b) => b.pressed);
  now.forEach((x, i) => { if (x && !padWas[i] && !$("app").hidden) { if (whole) stir(); if (i !== 8) document.getElementById("keys")?.remove(); PAD[i]?.(); } }); padWas = now;
};
addEventListener("gamepadconnected", () => { if (!padRun) { toast("Controller ready. Press Select to see its buttons."); padLoop(); } });
// TV mode: bigger type and a clear ring round what has focus, for a screen across the room
const tvMode = () => document.documentElement.classList.toggle("tvmode", localStorage.tvmode === "1"); tvMode();
// Top 100 and missed games: one console or all. The consoles are the ones chosen for the lists from IGDB.
const listConsoles = {};
const listConsole = (kind) => {
  const P = kind + "Platform", x = h("select", { "aria-label": "Which console" }), put = (names) => { x.replaceChildren(h("option", { value: "" }, kind === "top" ? "Top 100 of all consoles" : "All consoles"), ...names.map((n) => h("option", { value: n }, kind === "top" ? "Top 100 on " + n : n))); x.value = names.includes(gameAt[P]) ? gameAt[P] : ""; };
  put(listConsoles[kind] || []); if (!listConsoles[kind]) api("games?" + new URLSearchParams({ only: kind, page: 1 })).then((d) => { listConsoles[kind] = Object.keys(d.platforms || {}); if (x.isConnected) put(listConsoles[kind]); }).catch(() => {});
  x.onchange = guard(async () => { gameAt[P] = x.value; await tv.start({ kind }); }); return x;
};
const YEARS = [["", "Any year"], ["1970-1984", "Before 1985"], ["1985-1989", "1985 to 1989"], ["1990-1994", "1990 to 1994"], ["1995-1999", "1995 to 1999"], ["2000-2009", "2000 to 2009"], ["2010-2099", "2010 and later"]];
const FOLDS = [["15", "15 seconds"], ["30", "30 seconds"], ["60", "1 minute"], ["never", "Never"]], foldMs = () => (localStorage.fold === "never" ? 0 : (Number(localStorage.fold) || 30) * 1000);
let tuckAt = 0, tuckFor = null, ringAt = 0, ringMs = 0, inside = false;
const ring = () => { const c = $("side").querySelector(".fold circle"); if (c) c.style.animation = ringMs ? `fold-ring ${ringMs}ms linear ${Date.now() - ringAt > 0 ? -(Date.now() - ringAt) : 0}ms forwards` : "none"; };
const tuckLater = (ms = foldMs()) => {
  clearTimeout(tuckAt); ringMs = 0;
  if (ms && !inside) { ringAt = Date.now(); ringMs = ms; tuckAt = setTimeout(() => (document.activeElement?.closest?.("#side select") ? tuckLater(4000) : $("side").classList.add("tucked")), ms); }
  ring();
};
const untuck = () => { $("side").classList.remove("tucked"); tuckLater(); };
const tuckNow = () => { clearTimeout(tuckAt); ringMs = 0; $("side").classList.add("tucked"); };
$("side").addEventListener("pointerenter", (e) => { if (e.pointerType !== "mouse") return; inside = true; clearTimeout(tuckAt); ringMs = 0; ring(); });
$("side").addEventListener("pointerleave", (e) => { if (e.pointerType !== "mouse") return; inside = false; if (!$("side").hidden && !$("side").classList.contains("tucked")) tuckLater(); });
// On a phone and in full screen there is no room for the panel: a short tag on the picture names the game. A tap brings it back.
let tagAt = 0;
const tag = (g, fresh) => {
  const t = $("tag"); clearTimeout(tagAt); if (!g || ($("app").classList.contains("big") && !whole)) return void (t.hidden = true);
  if (fresh || t.hidden || t.dataset.id !== String(g.id)) { const src = photo(g.platform, g.id, g.link); t.dataset.id = g.id; t.replaceChildren(src ? h("img", { src, alt: "", decoding: "async", onerror: (e) => e.target.remove() }) : "", h("div", {}, h("b", {}, g.name), h("small", {}, [g.platform, g.year].filter(Boolean).join(", ")))); }
  t.hidden = false; t.classList.remove("gone"); tagAt = setTimeout(() => { t.classList.add("gone"); tagAt = setTimeout(() => (t.hidden = true), 450); }, 5000);
};
$("screen").addEventListener("pointerdown", () => tv.game && tag(tv.game), true);
// Pictures of the game from RomM, small under the lists. A click shows one big.
const shotsOf = new Map();
const shotsRow = (g) => {
  const row = h("div", { class: "shots2" }); if (!(g.id > 0) || about.mode !== "romm") return row;
  const fill = (list) => { row.replaceChildren(...(list || []).slice(0, 4).map((u, i) => h("button", { type: "button", "aria-label": `Picture ${i + 1} of ${g.name}`, onclick: () => bigShot(list, i) }, h("img", { src: u, alt: "", loading: "lazy", onerror: (e) => e.target.parentElement.remove() })))); };
  if (shotsOf.has(g.id)) fill(shotsOf.get(g.id));
  else { shotsOf.set(g.id, null); api("games/" + g.id).then((f) => { shotsOf.set(g.id, f?.shots || []); if (tv.game?.id === g.id) fill(f?.shots); }).catch(() => shotsOf.delete(g.id)); }
  return row;
};
const bigShot = (list, i) => {
  document.getElementById("shot")?.remove(); tv.cover(true);
  const img = h("img", { src: list[i], alt: "" }), go = (d) => { i = (i + d + list.length) % list.length; img.src = list[i]; };
  const bye = () => { el.remove(); tv.cover(!!document.getElementById("boxpop")); removeEventListener("keydown", keys, true); }, keys = (e) => { if (e.key === "Escape") bye(); else if (e.key === "ArrowRight") go(1); else if (e.key === "ArrowLeft") go(-1); else return; e.preventDefault(); e.stopPropagation(); };
  const el = h("div", { id: "shot", role: "dialog", "aria-label": "Picture of the game", onclick: (e) => e.target === el && bye() }, img, list.length > 1 ? h("button", { type: "button", class: "prev", "aria-label": "Previous picture", onclick: () => go(-1) }, "\u2039") : "", list.length > 1 ? h("button", { type: "button", class: "next", "aria-label": "Next picture", onclick: () => go(1) }, "\u203a") : "", h("button", { type: "button", class: "x", "aria-label": "Close", onclick: () => bye() }, "\u00d7"));
  document.body.append(el); addEventListener("keydown", keys, true); el.querySelector(".x").focus();
};
// The cover in the panel pops out as a 3D box over the video. A click turns it round to its back, the next click puts it away. No second video.
const boxPop = (g, from) => {
  if (document.getElementById("boxpop")) return;
  const r = from.getBoundingClientRect(), src = g.cover || g.small;
  const front = h("div", { class: "face front" }, src ? h("img", { src, alt: "" }) : pattern(g.name));
  const facts = h("dl", {}), shots = h("div", { class: "bshots" }), about = h("p", {}, g.about || "");
  const back = h("div", { class: "face back" }, h("div", { class: "bscroll" }, h("h3", {}, g.name), h("div", { class: "bsub" }, [g.platform, g.year].filter(Boolean).join(" \u00b7 ")), about, shots, facts),
    h("div", { class: "bbar" }, playLink(g) || "", g.id > 0 ? h("a", { class: "btn plain", href: "/lore?id=" + g.id }, "Lore") : "", g.link ? h("a", { class: "btn plain", href: g.link, target: "_blank", rel: "noopener noreferrer" }, g.id > 0 ? "Open in RomM" : "Open in IGDB") : ""));
  const cube = h("div", { class: "cube", title: "Click to turn it round, click again to put it away" }, front, back), fly = h("div", { class: "fly" }, cube);
  // Buttons, links, pictures and the story's scroll keep their own clicks
  cube.onclick = (e) => { if (e.target.closest("a,button,.bshots img") || window.getSelection()?.toString()) return; if (el.classList.contains("back")) bye(); else el.classList.add("back"); };
  const el = h("div", { id: "boxpop", role: "dialog", "aria-label": g.name, onclick: (e) => e.target === el && bye() }, fly, h("p", { class: "bhint" }, "Click the box to turn it, click again to put it away"), h("button", { type: "button", class: "x", "aria-label": "Close", onclick: () => bye() }, "\u00d7"));
  fly.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`;
  const bye = () => { el.classList.remove("on", "back"); fly.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px`; setTimeout(() => el.remove(), 450); document.body.classList.remove("boxing"); tv.cover(false); removeEventListener("keydown", keys, true); };
  const keys = (e) => { if (document.getElementById("shot")) return; if (e.key === "Escape") bye(); else if ((e.key === "Enter" || e.key === " ") && e.target === document.body) cube.click(); else return; e.preventDefault(); e.stopPropagation(); };
  document.body.append(el); document.body.classList.add("boxing"); tv.cover(true); addEventListener("keydown", keys, true);
  const H = Math.min(innerHeight * 0.72, 620), W = Math.min(H * 0.75, innerWidth * 0.8);
  requestAnimationFrame(() => requestAnimationFrame(() => { el.classList.add("on"); fly.style.cssText = `left:${(innerWidth - W) / 2}px;top:${(innerHeight - H) / 2 - 20}px;width:${W}px;height:${H}px`; }));
  const put = (f) => {
    if (f.about) about.textContent = f.about;
    const list = (f.shots || []).slice(0, 6);
    list.forEach((u, n) => { const i = h("img", { src: u, alt: "Screenshot " + (n + 1), loading: "lazy", tabindex: 0, role: "button" }); i.onerror = () => i.remove(); i.onclick = () => bigShot(list, n); i.onkeydown = (e) => { if (e.key === "Enter") bigShot(list, n); }; shots.append(i); });
    const rows = [["Made by", (f.dev || []).join(", ")], ["Kind", (f.kind || g.genres || []).join(", ")], ["Players", f.players || g.players], ["Age", (f.age || []).join(", ")], ["Score", g.score > 0 ? g.score + " of 100" : ""]].filter(([, v]) => v);
    facts.replaceChildren(...rows.flatMap(([a, b]) => [h("dt", {}, a), h("dd", {}, b)]));
  };
  put({}); if (g.id > 0) api("games/" + g.id).then((f) => f && put(f)).catch(() => {});
};
// The story of the game takes the room that is left, so the panel never scrolls. "More" shows all of it.
let moreFor = null, storyEye = null;
const story = (g) => {
  if (!g.about) return [];
  const p = h("p", { class: "story" + (moreFor === g.id ? " all" : "") }, g.about), more = h("button", { type: "button", class: "more", hidden: true, onclick: () => { moreFor = moreFor === g.id ? null : g.id; p.classList.toggle("all", moreFor === g.id); more.textContent = moreFor === g.id ? "Less" : "More"; if (moreFor !== g.id) $("side").scrollTop = 0; } }, moreFor === g.id ? "Less" : "More");
  storyEye?.disconnect(); storyEye = new ResizeObserver(() => { more.hidden = !p.classList.contains("all") && p.scrollHeight <= p.clientHeight + 2; }); storyEye.observe(p);
  return [p, more];
};
// The cover as wide as the panel, the name on a dark fade at its foot
const hero = (g, who) => {
  const art = h("div", { class: "art" }), src = g.cover || g.small;
  const plain = () => art.replaceChildren(pattern(g.name));
  if (src) { const i = h("img", { src, alt: "", decoding: "async" }); i.onerror = plain; art.append(i); } else plain();
  const box = h("div", { class: "hero", title: "Open the box", role: "button", tabindex: 0, "aria-label": "Open the box of " + g.name }, art, who);
  let wait = 0; box.onclick = () => { clearTimeout(wait); boxPop(g, box); };
  box.onpointerenter = (e) => { if (e.pointerType !== "mouse") return; clearTimeout(wait); wait = setTimeout(() => box.isConnected && !$("side").classList.contains("tucked") && boxPop(g, box), 700); };
  box.onpointerleave = () => clearTimeout(wait); box.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); boxPop(g, box); } };
  return box;
};
const side = (g) => {
  $("side").hidden = !g; if (!g) { tag(null); clearTimeout(tuckAt); tuckFor = null; $("side").classList.remove("tucked"); return $("side").replaceChildren(); }
  if (g.id !== tuckFor) { tuckFor = g.id; $("side").scrollTop = 0; untuck(); tag(g, true); }
  const facts = [g.platform, g.year, ...g.genres, g.players && g.players + (g.players === "1" ? " player" : " players"), g.score > 0 && `Score ${g.score}`, g.rank && `Number ${g.rank}`, g.have === false && !onlyLists() && (g.where ? "You have it for " + g.where : "Not in your collection")].filter(Boolean);
  const choice = (label, list, now, set) => { const x = h("select", { "aria-label": label }, list.map(([k, t]) => h("option", { value: k }, t))); x.value = now; x.onchange = guard(() => set(x.value)); return x; };
  const lists = shelves().filter(([k]) => about.igdb !== "off" || k === "" || k === "fav" || k === tv.kind).map(([k, , t]) => [k, t]);
  $("side").replaceChildren(h("button", { type: "button", class: "tab", title: "Show the game info", "aria-label": "Show the game info for " + g.name, onclick: untuck }, h("b", { "aria-hidden": "true" }, "\u2039"), photo(g.platform, g.id, g.link) ? h("img", { src: photo(g.platform, g.id, g.link), alt: "", decoding: "async", onerror: (e) => e.target.remove() }) : "", h("span", {}, g.name)),
    h("button", { type: "button", class: "fold", title: "Hide the game info", "aria-label": "Hide the game info", onclick: tuckNow }, h("span", { "aria-hidden": "true" }, "\u203a"), raw('<svg class="ring" viewBox="0 0 36 36" aria-hidden="true"><circle cx="18" cy="18" r="16.5" pathLength="100"/></svg>')), hero(g, h("div", { class: "who" }, h("h2", {}, g.name), stars(g.score) || "", h("small", {}, [g.platform, g.year].filter(Boolean).join(", ")))), h("ul", {}, facts.slice(g.platform ? 1 : 0).filter((x) => x !== g.year).map((x) => h("li", {}, x)), h("li", { class: "how" })), goRow(g),
    h("div", { class: "picks" }, choice("Which games", lists, tv.kind, async (k) => { await tv.start({ kind: k }); if (page() === "games" && kindNow !== tv.kind) quiet = true, location.hash = (tv.kind ? "games/" + tv.kind : "games"); }), !onlyLists() && choice("Which videos", SOURCES, from2(), source), ["top", "missed"].includes(tv.kind) ? h("span", { class: "yrs" }, listConsole(tv.kind)) : h("span", { class: "yrs" }, choice("Which years", YEARS, localStorage.years || "", async (v) => { if (v) localStorage.years = v; else delete localStorage.years; await tv.start({ kind: tv.kind }); })), h("p", { class: "tally" }, `${many(about.videos || 0, "game")} with a video, ${many(favs.games.size, "favourite")}`)), shotsRow(g), ...story(g)); ring();
};
// Clips from RomM or trailers from YouTube: the same game goes on, from the other place
const source = async (v) => {
  localStorage.src = v; if ($("src")) $("src").value = v; const pick = $("side").querySelector("[aria-label='Which videos']"); if (pick) pick.value = v; const same = tv.game?.id; if (!same) return; await tv.start({ first: same, kind: tv.kind }); await tv.last;
  const g = tv.game; if (g?.id !== same) return;
  const yt = tube.querySelector("iframe"); if (v === "youtube" && !yt) toast("YouTube has nothing for this game. Here is your clip."); else if (v === "own" && yt) toast("There is no clip of this game. Here is the trailer.");
};
const from = () => { const yt = tube.querySelector("iframe"), v = tube.querySelector("video"), how = yt ? "YouTube" : v ? "Clip" + (v.videoHeight ? `, ${v.videoHeight}p` : "") : ""; document.querySelectorAll(".how").forEach((e) => { e.textContent = how; e.hidden = !how; }); $("shown").querySelectorAll("[data-from]").forEach((b) => b.setAttribute("aria-pressed", (b.dataset.from === "youtube") === !!yt)); if ($("kind")) $("kind").textContent = (yt ? yt.title.split(" ")[0] : tube.querySelector("video") ? "Clip" : "On screen") + ": "; };
const shown = () => { const g = tv.game; $("idle").hidden = !!g || !!cur(); side(g); $("shown").replaceChildren(...(g ? [h("i", { class: "mini" }, pic(g.small || g.cover, g.name)), h("span", {}, h("span", { id: "kind" }, "On screen: "), h("b", {}, g.name), h("small", {}, [g.platform, g.year].filter(Boolean).join(", ")), h("small", { class: "how" })), !onlyLists() && h("div", { class: "from", role: "group", "aria-label": "Video from" }, [["own", "Clip"], ["youtube", "YouTube"]].map(([k, t]) => h("button", { type: "button", "data-from": k, onclick: guard(() => source(k)) }, t))), h("button", { type: "button", class: "tellme", onclick: () => card.open(g, $("screen")) }, "About"), ...[g.link].filter(Boolean).map(() => h("a", { href: g.link, target: "_blank", rel: "noopener noreferrer" }, g.id > 0 ? "Open in RomM" : "Open in IGDB")), ...(g.id > 0 ? [heart("games", g.id, g.name)] : []), h("button", { type: "button", onclick: () => { tv.close(); grow(false); } }, "Close")] : [h("span", {}, "On screen: ", h("b", {}, NAMES.find(([k]) => k === mode)[1])), h("button", { type: "button", onclick: turnVisual }, "Next picture")])); from(); };

/* ---------- the controls ---------- */
let level = Number(localStorage.level ?? (localStorage.vol ?? 73) * 0.3), silent = false; if (!(level >= 0 && level <= 30)) level = 22;
const loudness = () => (silent ? 0 : (level / 30) ** 2), louder = () => { audio.volume = (level / 30) ** 2; audio.muted = silent; tv.loud(); dials.volume(level, silent); $("loud").value = silent ? 0 : level; fill($("loud")); };
$("loud").oninput = () => { level = +$("loud").value; silent = false; localStorage.level = level; louder(); };
const PAGES = [["music", "Music library", "music"], ["free", "Free music", "free"], ["radio", "Radio", "radio"], ["games", "Games", "game"], ["play", "Play", "play"], ["lore", "Lore", "book"], ["settings", "Settings", "gear"]];
const page = () => { const p = location.hash.slice(1).split("/")[0]; return p === "upload" || !PAGES.some(([k]) => k === p) ? "music" : p; }, pageAt = () => PAGES.findIndex(([k]) => k === page());
let knob = {}, kindNow = ""; const dial = (k) => { knob = k; dials.console("Console", k.list || [], Math.max(0, k.at || 0)); dials.order(k.ways ? (k.ways.find(([w]) => w === k.way) || k.ways[0])[1] : ""); };
const hush = (x) => { silent = x; louder(); paint(); };
// On a clip: what do you hear, and the choice of music, video or nothing. Never on YouTube, whose player must stay free.
const ear = $("ear"), earSays = h("p", { role: "status" }), hears = () => (silent ? "mute" : tv.sounding ? "video" : busy() ? "music" : "");
const choose = { music() { if (silent) hush(false); if (tv.sounding) { localStorage.vmute = "1"; tv.mute(true); } if (!busy()) cur() ? toggle() : guard(lucky)(); }, video() { if (silent) hush(false); localStorage.vmute = "0"; tv.mute(false); }, mute() { hush(true); } };
const earKeys = [["music", "Music", "music"], ["video", "Video", "screen"], ["mute", "Mute all", "mute"]].map(([k, t, i]) => h("button", { type: "button", "data-ear": k, onclick: () => { choose[k](); askEar(2500); } }, icon(i), t));
const earRun = h("button", { type: "button", class: "run", onclick: () => { tv.toggle(); askEar(2500); } });
ear.append(h("div", { class: "in" }, earSays, h("div", { class: "row" }, earRun, earKeys)));
let earT; const heard = () => { const k = hears(); earSays.textContent = { mute: "All sound is off", video: "You hear the video", music: "You hear your music" }[k] || "The video has no sound now"; for (const b of earKeys) b.setAttribute("aria-pressed", b.dataset.ear === k); if (earRun.dataset.on !== String(tv.running)) { earRun.dataset.on = tv.running; earRun.replaceChildren(icon(tv.running ? "pause" : "play"), tv.running ? "Pause" : "Play"); } if (!tube.querySelector("video")) ear.hidden = true; };
const askEar = (ms, loud) => { if (!tube.querySelector("video")) return void (ear.hidden = true); if (loud) ear.classList.add("ask"); else if (ear.hidden) ear.classList.remove("ask"); ear.hidden = false; heard(); clearTimeout(earT); earT = setTimeout(function off() { if (ear.querySelector(":focus-visible")) return void (earT = setTimeout(off, 1000)); ear.hidden = true; }, ms); };
$("screen").addEventListener("pointermove", (e) => { if (e.movementX || e.movementY) askEar(ear.classList.contains("ask") && !ear.hidden ? 4000 : 2500); }); $("screen").addEventListener("pointerup", (e) => { if (e.pointerType === "touch") askEar(3000); });
const gamesKeys = () => page() === "games" && tv.on;
const dials = controls($("left"), $("right"), PAGES.map((p) => p[1]), PAGES.map((p) => p[2]), {
  source: (d) => { const i = pageAt(), n = Math.max(0, Math.min(PAGES.length - 1, i + d)); if (n !== i) go(PAGES[n][0]); }, sourceAt: (i) => go(PAGES[i][0]),
  console: (d) => { grow(false); const n = knob.list?.length; if (n > 1) knob.pick(((knob.at || 0) + d + n) % n); }, order: () => { grow(false); if (knob.ways) knob.turn(knob.ways[(knob.ways.findIndex(([w]) => w === knob.way) + 1) % knob.ways.length][0]); },
  picture: turnPicture, pictureAt: (i) => pictureAt(i), random: guard(async () => { if (page() !== "games") return lucky(); await tv.start({ kind: kindNow }); if (tv.on) grow(true); }), sound: () => (silent ? hush(false) : tv.on ? tv.flip() : toast("Put a game on the screen first. Then this swaps the sound between music and video.")),
  volume: (v) => { level = v; silent = false; localStorage.level = v; louder(); }, silence: hush,
});
const paint = () => {
  const run = tv.sounding ? tv.running : !audio.paused || joining, dead = !gamesKeys() && (!cur() || cur().live); mark(); $("live").textContent = joining ? "WAIT" : !audio.paused ? "LIVE" : "OFF"; $("live").classList.toggle("wait", joining);
  for (const x of ["play", "splay"]) { $(x).replaceChildren(icon(run ? "pause" : "play")); $(x).setAttribute("aria-label", run ? "Pause" : "Play"); } for (const x of ["prev", "next", "snext"]) $(x).disabled = dead; $("play").setAttribute("aria-pressed", run);
  $("prev").setAttribute("aria-label", gamesKeys() ? "Previous game" : "Previous song"); $("next").setAttribute("aria-label", gamesKeys() ? "Next game" : "Next song"); dials.sound(silent ? "Off" : tv.sounding ? "Video" : "Music"); heard(); slim();
  if ("mediaSession" in navigator) {
    navigator.mediaSession.playbackState = run ? "playing" : "paused"; const g = tv.sounding && tv.game, t = g ? { title: g.name, from: g.platform, cover: g.small || g.cover } : cur(), id = t ? t.title + t.from : "";
    if (id !== named) { named = id; navigator.mediaSession.metadata = t && new MediaMetadata({ title: t.title, artist: t.from || "", artwork: [{ src: t.cover || "/icon-512.png" }] }); }
  }
};
for (const [id, ic] of [["prev", "prev"], ["next", "next"], ["snext", "next"], ["mix", "mix"]]) $(id).prepend(icon(ic));
const press = () => (tv.sounding ? tv.toggle() : cur() ? toggle() : guard(lucky)()); $("play").onclick = $("splay").onclick = press; $("next").onclick = $("snext").onclick = () => (gamesKeys() ? tv.move(1) : step(1)); $("prev").onclick = () => (gamesKeys() ? tv.move(-1) : audio.currentTime > 4 ? (audio.currentTime = 0) : step(-1));
$("mix").onclick = () => { mix = !mix; $("mix").setAttribute("aria-pressed", mix); }; $("full").onclick = full;
 $("more").onclick = () => { const x = $("amp").classList.toggle("open"); $("more").setAttribute("aria-expanded", x); $("more").textContent = x ? "Less" : "Controls"; };
if ("mediaSession" in navigator) for (const [k, f] of [["play", press], ["pause", press], ["nexttrack", () => (tv.sounding ? tv.move(1) : step(1))], ["previoustrack", () => (tv.sounding ? tv.move(-1) : step(-1))], ["seekto", (d) => { if (!tv.sounding && cur() && !cur().live) audio.currentTime = d.seekTime; }]]) try { navigator.mediaSession.setActionHandler(k, f); } catch { /* not every browser has every key */ }
// When the rack is out of sight, a thin bar keeps the most needed keys
let away = false; const slim = () => { $("slim").hidden = !away || !(cur() || tv.on); if (tv.on && !cur()) { $("ssong").textContent = tv.game?.name || ""; $("sfrom").textContent = "On the screen"; } };
new IntersectionObserver(([e]) => { away = !e.isIntersecting; slim(); }, { rootMargin: "-40px 0px 0px" }).observe(document.querySelector(".mitte .keys")); $("up").onclick = () => scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });
// Arrow keys change the game, M switches its sound, W makes it wider, F fills the screen
addEventListener("keydown", (e) => { if ($("app").hidden || document.getElementById("pop") || document.getElementById("boxpop") || e.target.closest?.("input,select,video,textarea,[role=slider]") || e.ctrlKey || e.altKey || e.metaKey) return; const side = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (side && tv.on) tv.move(side); else if (side && whole) turnPicture(side); else if (e.key === "Escape" && whole) leave(); else if (e.key === "m" && tv.on) tv.flip(); else if (e.key === "i") panelKey(); else if (e.key === "?") help(); else if (e.key === "f") full(); else if (e.key === "w" && roomy.matches) $("app").classList.contains("big") && !whole ? size((+$("app").dataset.size + 1) % 3) : ((fromList = false), whole && leave(), grow(true)); else if (e.key === "l" && roomy.matches) grow(!$("app").classList.contains("big")); else return; e.preventDefault(); });

/* ---------- pages ---------- */
const away2 = (href, t) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, t);
const lists = (state, r) => h("div", {}, h("p", {}, state === "off" ? "With a free key from IGDB, the Games page also shows the 100 best known games of each console, and well known games that you do not have." : state === "ready" ? "On. Top 100 and Missed are on the Games page. The lists are read again once a day." : state === "loading" ? "Reading the lists. This takes about a minute." : "Problem: " + state.slice(7)),
  state !== "off" ? btn("Remove the key", async () => { await api("igdb/forget", {}); show(); }, true) : form(async (d) => { await api("igdb/connect", d); location.hash = r.mode === "off" ? "settings" : "games/top"; location.reload(); /* the page rules now allow pictures from IGDB */ }, h("ol", { class: "steps" }, h("li", {}, "Open the ", away2("https://dev.twitch.tv/console/apps", "Twitch developer page"), ", sign in and register an application. Any name will do, with http://localhost as its address."), h("li", {}, "Press New Secret there."), h("li", {}, "Paste both here. RomM uses the same pair, if you gave it one.")), h("div", { class: "fields" }, field("Client ID", "id", "text", { autocomplete: "off" }), field("Client Secret", "secret", "password", { autocomplete: "off" }, "It stays on this server and is sent only to Twitch, which looks after IGDB."), h("div", {}, h("button", { class: "btn", type: "submit" }, "Use this key")))),
  state !== "off" && ["off", "lists"].includes(r.mode) && picking(r));
// Without a collection nobody can tell which consoles you like, so you say it
const picking = (r) => form(async (d, f) => { await api("igdb/consoles", { names: [...f.querySelectorAll("input:checked")].map((x) => x.value) }); go("games/top"); }, h("fieldset", { class: "pickc" }, h("legend", {}, "Consoles you want to see"), r.choices.map((c) => { const x = h("input", { type: "checkbox", value: c }); x.checked = r.consoles.includes(c); return h("label", {}, x, " ", c); })), h("button", { class: "btn", type: "submit" }, "Show these"));
const walks = (on) => h("div", {}, h("p", {}, on ? "On. With YouTube chosen, a game shows somebody playing it, sharp videos first. Without one you see the trailer." : "With YouTube chosen you now see trailers. With a free key from Google, Pixeljuke looks for a walkthrough of each game instead, sharp videos first."),
  on ? btn("Remove the key", async () => { await api("youtube/forget", {}); show(); }, true) : form(async (d) => { await api("youtube/connect", d); localStorage.src = "youtube"; toast("Done. YouTube now shows walkthroughs."); show(); }, h("ol", { class: "steps" }, h("li", {}, "Open the ", away2("https://console.cloud.google.com/apis/library/youtube.googleapis.com", "YouTube Data API page"), " at Google, sign in, make a project if it asks, and press Enable."), h("li", {}, "Under Credentials, create an API key. Limit it to YouTube Data API v3."), h("li", {}, "Paste it here.")), h("div", { class: "fields" }, field("YouTube key", "key", "password", { autocomplete: "off" }, "It stays on this server. Google allows about 100 new games a day; games found before are remembered for four weeks."), h("div", {}, h("button", { class: "btn", type: "submit" }, "Use this key")))),
  h("p", { class: "soft" }, "Pixeljuke uses YouTube API Services. By watching YouTube videos here or using a key you agree to the ", away2("https://www.youtube.com/t/terms", "YouTube terms"), " and the ", away2("https://policies.google.com/privacy", "Google privacy policy"), " applies. Your server keeps the key, and for four weeks which video belongs to which game. Remove the key, and both are gone."));
const RIGHTS = "roms.read, collections.read and collections.write";
const syncing = (r) => h("div", {}, h("p", {}, r.favsync ? "On. Games with a heart are in the collection Pixeljuke favourites of your RomM. What you add or remove there comes here." : "Hearts on games stay in Pixeljuke. Switch this on, and RomM also gets a collection named Pixeljuke favourites with these games. What you add or remove there comes here. The Favorites of RomM itself stay as they are."), r.favproblem && h("p", { class: "bad" }, "Problem: " + r.favproblem),
  r.favsync ? h("div", { class: "row" }, btn("Sync now", async () => { await api("romm/favs", { on: true }); await loadFavs(); toast("Favourites are in step with RomM."); show(); }, true), btn("Switch off", async () => { await api("romm/favs", { on: false }); show(); }, true))
    : form(async (d) => { await api("romm/favs", { on: true, token: d.token }); await loadFavs(); toast(`Done. ${many(favs.games.size, "favourite game")} in both.`); show(); }, h("div", { class: "fields" }, field("New token from RomM", "token", "password", { autocomplete: "off", required: false }, `In RomM, under Client API Tokens, make one with ${RIGHTS}. It takes the place of the old one here. Leave this empty if your token has these rights already.`), h("div", {}, h("button", { class: "btn", type: "submit" }, "Switch on")))));
const musicAt = { group: "" }; let radioWord = "chiptune", visit = 0, wasPage = "";
const go = (hash) => { grow(false); if (location.hash === "#" + hash) show(); else location.hash = hash; };
const show = async () => {
  if ($("app").hidden) return;
  const [name, id] = (location.hash.slice(1) || "music").split("/"), my = ++visit, p = page(); card.shut();
  $("nav").querySelectorAll("button").forEach((b) => (b.dataset.page === p ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"))); dials.source(pageAt()); if (p !== wasPage) dial({});
  // Music, radio and free music get the moving pictures: a game leaves the screen with its page
  if (wasPage && p !== wasPage && !["games", "settings"].includes(p)) tv.close(); paint();
  const put = (...x) => { if (my === visit) { $("main").replaceChildren(...x.filter(Boolean)); mark(); } return my === visit; };
  try { await (VIEW[name] || (name === "videos" ? VIEW.games : VIEW.music))(put, id, () => my === visit); } catch (e) { put(top("This did not work", e.message, btn("Try again", show))); }
  // The list starts at its top. On a phone that also means: past the screen.
  if (my === visit && roomy.matches) { if (location.hash !== shownAt) $("low").scrollTop = 0; wasPage = p; shownAt = location.hash; }
  else if (my === visit) { const y = $("low").getBoundingClientRect().top; if (y < 0 || (wasPage && innerWidth <= 760 && location.hash !== shownAt)) scrollBy(0, y - 8); wasPage = p; shownAt = location.hash; }
};
let shownAt = "";
// Sync: look in the music folder, read what is new, and say what came
let syncing2 = null, syncDone = () => {}, tell = () => {}, lastSync = null;
const letter = (name) => { const c = name.replace(/^(the|an?)\s+(?=\S)/i, "").normalize("NFD").match(/[\p{L}\p{N}]/u)?.[0].toUpperCase() || "#"; return /[A-Z]/.test(c) ? c : "#"; };
const said = (d) => {
  if (syncing2) return [syncing2.step ? `Reading songs: ${syncing2.step[0].toLocaleString("en")} of ${syncing2.step[1].toLocaleString("en")}. You can go on listening.` : "Looking in your music folder."];
  const when = d.synced && `Last sync ${new Date(d.synced * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}. `; if (!lastSync) return [when, "New music also comes by itself, every ten minutes."].filter(Boolean);
  const n = lastSync, links = n.more.slice(0, 5).flatMap((a, i) => [i ? ", " : "", h("a", { href: "#music/" + a.id }, a.name)]);
  return [when, ...(n.more.length ? [`${many(n.more.length, "new album")}: `, ...links, n.more.length > 5 ? ` and ${n.more.length - 5} more. ` : ". "] : []), n.songs > 0 && `${many(n.songs, "new song")} in albums you had. `, n.gone && `${many(n.gone, "album")} gone. `, !n.more.length && n.songs <= 0 && !n.gone && "Nothing new."].filter(Boolean);
};
const follow = async () => {
  for (;;) {
    await new Promise((r) => setTimeout(r, 900)); let d; try { d = await api("music"); } catch { syncing2 = null; return tell(); }
    if (d.step) { syncing2.step = d.step; tell(); continue; }
    const old = syncing2.old; syncing2 = null;
    if (old) { const more = d.albums.filter((a) => !old.has(a.id)), here = new Set(d.albums.map((a) => a.id)); lastSync = { more, songs: d.albums.reduce((n, a) => n + (old.has(a.id) ? Math.max(0, a.count - old.get(a.id)) : 0), 0), gone: [...old.keys()].filter((k) => !here.has(k)).length }; toast(more.length ? `${many(more.length, "new album")}.` : lastSync.songs ? `${many(lastSync.songs, "new song")}.` : lastSync.gone ? `${many(lastSync.gone, "album")} gone.` : "Nothing new."); }
    if (page() === "music" && !/\//.test(location.hash) && !/upload/.test(location.hash)) syncDone(); return;
  }
};
const VIEW = {
  async music(put, id, here) {
    if (id) return album(put, id);
    await loadFavs();
    const d = await api("music");
    // Says what it found, and where it looked
    const check = async () => { if (syncing2) return; syncing2 = { step: null, old: new Map(d.albums.map((a) => [a.id, a.count])) }; tell(); await api("music/scan", { deep: true }).catch((e) => { syncing2 = null; throw e; }); follow(); };
    syncDone = () => here() && show(); if (d.step && !syncing2) { syncing2 = { step: d.step, old: null }; follow(); }
    if (!d.ready) { put(top("Music library", "Reading your music folder.")); return void setTimeout(() => here() && show(), 1500); }
    if (!d.albums.length) return put(top("Music library"), h("div", { class: "note" }, h("p", {}, "No music yet. There are three ways to get it here."), h("ul", { class: "steps" }, h("li", {}, h("b", {}, "You have a music collection: "), "let Pixeljuke read the folder it is in. Nothing is copied and nothing is changed. With Docker, put its place in compose.yaml in front of :/music:ro and start again. Without Docker, set PIXELJUKE_MUSIC. Now it reads " + d.folder + "."), h("li", {}, h("b", {}, "The music is on this device: "), "upload songs or whole folders."), h("li", {}, h("b", {}, "You have none: "), "get free albums that artists released for sharing.")), h("div", { class: "row" }, btn("Upload music", () => go("upload"), false, "up"), btn("Get free music", () => go("free"), true), btn("Sync music", check, true, "sync"))));
    const songs = favs.songs.size ? await api("music/songs") : [], grid = h("div", { class: "rows" });
    const sync = btn("Sync music", check, true, "sync"), state = h("p", { class: "soft sync", role: "status" }); tell = () => { sync.disabled = !!syncing2; sync.lastChild.textContent = syncing2 ? "Syncing" : "Sync music"; state.replaceChildren(...said(d)); }; tell();
    let sort = localStorage.sort || "name", word = "", seen; const tail = h("div", { class: "tail" });
    const groups = {}; let alone = 0; for (const a of d.albums) if (a.group) groups[a.group] = (groups[a.group] || 0) + 1; else alone++; if (!groups[musicAt.group] && !(musicAt.group === "-" && alone)) musicAt.group = "";
    const side = h("select", { "aria-label": "Console or group", onchange: () => { musicAt.group = side.value; draw(); } }, h("option", { value: "" }, "All groups"), Object.keys(groups).sort((a, b) => a.localeCompare(b, undefined, { numeric: true })).map((g) => h("option", { value: g }, `${g} (${groups[g]})`)), alone && alone < d.albums.length && h("option", { value: "-" }, `Not in a group (${alone})`)); side.value = musicAt.group;
    const ways = { name: "A to Z", added: "Newest", plays: "Most played", fav: "Favourites" }; if (!ways[sort]) sort = "name";
    const chips = h("div", { class: "chips" }, Object.entries(ways).map(([k, t]) => h("button", { type: "button", "data-k": k, onclick: () => { sort = localStorage.sort = k; draw(); } }, t)));
    const play = guard(async (a) => { const list = songsOf(await api("music/" + a.id)); if (list.length) start(list, mix ? Math.floor(Math.random() * list.length) : 0); });
    const row = (a) => h("div", { class: "rw", "data-album": a.id, title: a.name }, h("button", { type: "button", class: "cov", "aria-label": "Play " + a.name, onclick: () => play(a) }, pic(art(a.id, a), a.id, a.name), icon("play")), h("button", { type: "button", class: "ttl", onclick: () => go("music/" + a.id) }, h("b", {}, a.name), h("span", {}, [a.by, a.year].filter(Boolean).join(", ") || many(a.count, "track"))), h("small", {}, a.group), heart("albums", a.id, a.name));
    const names = Object.keys(groups).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
    const draw = () => {
      chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === sort)); side.value = musicAt.group;
      dial({ list: ["All", ...names], at: names.indexOf(musicAt.group) + 1, pick: (i) => { musicAt.group = names[i - 1] || ""; draw(); }, ways: Object.entries(ways), way: sort, turn: (k) => { sort = localStorage.sort = k; draw(); } });
      const list = d.albums.filter((a) => (a.name + " " + a.by + " " + a.group).toLowerCase().includes(word) && (!musicAt.group || a.group === (musicAt.group === "-" ? "" : musicAt.group)) && (sort !== "fav" || favs.albums.has(a.id))); if (sort === "added" || sort === "plays") list.sort((a, b) => b[sort] - a[sort]);
      const firstRows = list.slice(0, 100); let next = 100; seen?.disconnect();
      const grow2 = (to) => { const part = list.slice(next, to); if (!part.length) return; next = to; tail.before(...part.map(row)); mark(); if (next >= list.length) { seen.disconnect(); tail.remove(); } };
      jump = (i) => { grow2(Math.max(next, i + 40)); const e = grid.querySelector(`[data-album="${list[i].id}"]`); e.scrollIntoView({ block: "center" }); flash(e); };
      const first = {}; if (sort === "name" && list.length > 40) list.forEach((a, i) => { const c = letter(a.name); first[c] ??= i; });
      az.replaceChildren(...Object.entries(first).sort((a, b) => a[1] - b[1]).map(([c, i]) => h("button", { type: "button", "aria-label": "Go to " + (c === "#" ? "numbers" : c), onclick: () => jump(i) }, c))); az.hidden = !az.children.length;
      const mineAt = () => list.findIndex((a) => a.id === cur()?.album); playing.onclick = () => { if (mineAt() < 0) { word = searchBox.value = ""; musicAt.group = ""; if (sort === "fav") sort = localStorage.sort = "name"; draw(); } if (mine2() >= 0) jump(mine2()); }; mine2 = mineAt;
      seen = new IntersectionObserver(([e]) => { if (e.isIntersecting) grow2(next + 100); }, { root: null, rootMargin: "900px" });
      grid.replaceChildren(...(sort === "fav" && songs.length && !word && !musicAt.group ? [h("div", { class: "rw" }, h("button", { type: "button", class: "cov loved", "aria-label": "Play your favourite songs", onclick: () => start(songs.map(songOf), 0) }, svg("-3 -3 15 14", HEART)), h("button", { type: "button", class: "ttl", onclick: () => go("music/songs") }, h("b", {}, "Favourite songs"), h("span", {}, many(songs.length, "track"))))] : []), ...firstRows.map(row)); if (list.length > next) { grid.append(tail); seen.observe(tail); } mark(); if (!grid.children.length) grid.append(h("p", { class: "soft wide" }, sort === "fav" && !word ? "Press the heart on an album or a song, and it shows up here." : "No album fits."));
    };
    let jump, mine2; const az = h("div", { class: "az", role: "group", "aria-label": "Go to a letter" }), playing = h("button", { type: "button", class: "nowat", hidden: !cur()?.album }, icon("play"), "Show what plays"), searchBox = h("input", { type: "search", placeholder: "Find an album, artist or group", "aria-label": "Find an album, artist or group", oninput: (e) => { word = e.target.value.toLowerCase().trim(); draw(); } });
    const looks = h("div", { class: "looks", role: "group", "aria-label": "Look of the list" }, [["covers", "Covers", "grid"], ["list", "List", "bars"]].map(([k, t, i]) => h("button", { type: "button", "data-k": k, onclick: () => look(k) }, icon(i), t))), look = (k) => { localStorage.look = k; grid.classList.toggle("tiles", k !== "list"); looks.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); }; look(localStorage.look === "list" ? "list" : "covers");
    draw(); put(top("Music library", `${many(d.albums.length, "album")}, ${many(d.albums.reduce((n, a) => n + a.count, 0), "song")}`, btn("Upload music", () => go("upload"), true, "up"), sync), state, h("form", { class: "tools", onsubmit: (e) => e.preventDefault() }, searchBox, side), h("div", { class: "bar2" }, chips, playing, looks), az, grid);
  },
  async upload(put, id, here) {
    const old = id && (await api("music/" + id)), group = await groupField(); let files = [], cover = null, busy = false;
    const SONG = /\.(mp3|ogg|oga|opus|flac|m4a|aac|wav)$/i, PIC = /\.(jpe?g|png|webp)$/i, list = h("ul", { class: "list" }), bar = h("i"), word = h("span", { class: "soft" });
    const pick = h("input", { type: "file", multiple: true, accept: ".mp3,.ogg,.oga,.opus,.flac,.m4a,.aac,.wav,.jpg,.jpeg,.png,.webp", hidden: true, onchange: () => { add([...pick.files]); pick.value = ""; } });
    const drop = h("button", { type: "button", class: "drop", onclick: () => pick.click() }, icon("up"), h("b", {}, old ? "Drop songs here, or press to choose them" : "Drop songs or folders here, or press to choose songs"), h("span", {}, "mp3, ogg, opus, flac, m4a, aac or wav, and one picture for the cover"));
    const over = (e) => { e.preventDefault(); drop.classList.toggle("over", e.type === "dragover"); }; drop.ondragover = over; drop.ondragleave = over; drop.ondrop = (e) => { over(e); const dirs = !old && dropped(e.dataTransfer); if (dirs) take(dirs); else add([...e.dataTransfer.files]); };
    const many2 = panel(api, (see) => { if (see) go("music"); else { toast("Your music is here."); if (page() === "music" && !location.hash.includes("upload") && !location.hash.includes("/")) show(); } }, () => show());
    const pickDir = h("input", { type: "file", webkitdirectory: true, hidden: true, onchange: () => { if (pickDir.files.length) take(chosen(pickDir.files)); pickDir.value = ""; } }), take = (rows) => { f.hidden = whole2.hidden = true; many2.take(rows); };
    const whole2 = h("div", { class: "note" }, h("p", {}, h("b", {}, "A lot of music? "), "Drop a whole folder on the field below, or choose it here. Every folder in it with songs becomes an album. Songs that were sent before are skipped, so you can stop and go on later."), h("div", { class: "row" }, btn("Choose a folder", () => pickDir.click(), true, "up")), pickDir);
    const add = (more) => { if (busy) return; const wrong = more.filter((f) => !SONG.test(f.name) && !PIC.test(f.name)), big = more.filter((f) => f.size > (PIC.test(f.name) ? 15 : 500) * 1048576); if (wrong.length || big.length) toast(`Left out: ${[...wrong, ...big].slice(0, 3).map((f) => f.name).join(", ")}`);
      for (const f of more) if (!wrong.includes(f) && !big.includes(f) && f.size) { if (PIC.test(f.name)) cover = f; else if (!files.some((x) => x.name === f.name && x.size === f.size)) files.push(f); } files.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })); draw(); };
    const draw = () => list.replaceChildren(...[...(cover ? [cover] : []), ...files].map((f) => h("li", { class: "item" }, h("div", {}, h("b", {}, f.name), h("span", {}, f === cover ? "Cover, " : "", mb(f.size))), btn("Take out", () => { if (f === cover) cover = null; else files = files.filter((x) => x !== f); draw(); }, true))));
    const send = (ref, f, before, all) => new Promise((yes, no) => { const x = new XMLHttpRequest(); x.open("POST", "/api/up/file?" + new URLSearchParams({ album: ref, name: f.name })); x.setRequestHeader("X-Pixeljuke", "1"); x.setRequestHeader("Content-Type", "application/octet-stream");
      x.upload.onprogress = (e) => { bar.style.width = ((before + e.loaded) / all) * 100 + "%"; word.textContent = f.name; }; x.onload = () => { if (x.status === 200) return yes(); let t = "Something went wrong."; try { t = JSON.parse(x.responseText).error; } catch { /* keep the plain text */ } no(Error(`${f.name}: ${t}`)); }; x.onerror = () => no(Error(`${f.name}: the upload stopped.`)); x.send(f); });
    const f = form(async (d) => {
      if (!files.length && !(old && cover)) throw Error("Choose at least one song.");
      busy = true; drop.disabled = true; meter.hidden = false; const all = [...(cover ? [cover] : []), ...files], sum = all.reduce((n, x) => n + x.size, 0), bad = []; let done = 0;
      try { const ref = old ? old.ref : (await api("up/new", d)).id; for (const x of all) { try { await send(ref, x, done, sum); } catch (e) { bad.push(e.message); } done += x.size; } await api("music/scan", {});
        const m = (await api("music")).albums.find((a) => a.ref === ref && a.kind === "up"); if (m && d.group?.trim()) await api("music/group", { id: m.id, group: d.group }); if (bad.length) toast(bad.length === 1 ? bad[0] : `${bad.length} files did not work. First: ${bad[0]}`); if (here()) go(m ? "music/" + m.id : "music"); } finally { busy = false; drop.disabled = false; meter.hidden = true; }
    }, !old && h("div", { class: "fields" }, field("Name of the album", "title", "text", { maxlength: 120 }), h("label", {}, "Artist", h("input", { name: "by", type: "text", maxlength: 120 })), h("label", {}, "Console or group", ...group(""))), pick, drop, list, h("p", { class: "soft" }, "Upload only music that you may use. It stays on this server and nobody sees it without your password."), h("div", {}, h("button", { class: "btn", type: "submit" }, icon("up"), "Upload")));
    const meter = h("div", { class: "meter", hidden: true }, h("div", { class: "bar" }, bar), word); f.classList.add("upload"); f.append(meter);
    put(top(old ? "Add to " + old.name : "Upload music", null, btn("Back", () => go(old ? "music/" + id : "music"), true)), !old && many2.box, !old && whole2, f); if (!old && many2.busy) f.hidden = whole2.hidden = true;
  },
  async free(put, id, here) {
    const out = h("div"), words = ["chiptune", "8bit", "game", "synthwave", "ambient", "piano"]; let last = words[0], jobs = {}, items = [], poll;
    const chips = h("div", { class: "chips" }, words.map((w) => h("button", { type: "button", onclick: guard(() => find(w)) }, w)));
    const draw = () => out.replaceChildren(items.length ? h("ul", { class: "list" }, items.map((a) => {
      const j = jobs[a.id] || {}, busy = j.state === "waiting" || j.state === "loading", have = a.have || j.state === "done";
      return h("li", { class: "item" }, h("div", {}, h("b", {}, a.title), h("span", {}, [a.creator, a.year, a.licence.name, a.size && "up to " + mb(a.size)].filter(Boolean).join(", "), " ", h("a", { href: "https://archive.org/details/" + a.id, target: "_blank", rel: "noopener noreferrer" }, "Look at it")), j.state === "failed" && h("div", { class: "bad" }, j.why)),
        busy ? h("div", {}, h("span", {}, j.state === "waiting" ? "Waiting" : `${mb(j.done)} of ${mb(j.size)}`), (() => { const i = h("i"); i.style.width = (j.size ? Math.min(100, (j.done / j.size) * 100) : 0) + "%"; return h("div", { class: "bar" }, i); })())
          : have ? btn("In your music", () => go("music"), true) : btn("Get it", async () => { await api("free/get", { id: a.id }); await look(); }));
    })) : h("p", {}, "Nothing found with a licence for sharing. Try another word."));
    const look = async () => { clearTimeout(poll); if (!here()) return; jobs = Object.fromEntries((await api("free/jobs")).map((j) => [j.id, j])); if (!here()) return; draw(); if (Object.values(jobs).some((j) => j.state === "waiting" || j.state === "loading")) poll = setTimeout(guard(look), 1200); };
    const find = async (w) => { last = w; chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.textContent === w)); out.replaceChildren(h("p", { class: "soft" }, "Asking the Internet Archive.")); try { const d = await api("free/search?q=" + encodeURIComponent(w)); if (last !== w || !here()) return; items = d.items; await look(); } catch (e) { out.replaceChildren(h("p", { class: "bad" }, e.message)); } };
    const f = form(async (d) => find(d.q.trim()), h("input", { name: "q", type: "search", placeholder: "A style, artist or word", "aria-label": "Search free music", maxlength: 60 }), h("button", { class: "btn", type: "submit" }, "Search")); f.className = "find";
    put(top("Free music", "Albums from the Internet Archive that may be shared: CC0, CC BY and CC BY-SA only. The credits stay with the album.", btn("Upload your own", () => go("upload"), true, "up")), f, chips, out); await find("chiptune");
  },
  async radio(put, id, here) {
    let mine = await api("radio"), found = null, last;
    const kept = h("div"), out = h("div"), key = (s) => "r" + s.url;
    const tune = (s) => { if (cur()?.key === key(s) && (!audio.paused || joining)) return toggle(); start([{ key: key(s), src: s.url, title: s.name, from: "Radio", seed: s.name, live: true }], 0); if (s.uuid) api("radio/played", { uuid: s.uuid }).catch(() => {}); };
    const row = (s, ...more) => h("li", { class: "item", "data-play": key(s) }, h("div", {}, h("b", {}, s.name), h("span", {}, s.about, s.about && s.home ? ", " : "", s.home && h("a", { href: s.home, target: "_blank", rel: "noopener noreferrer" }, "station page"))), h("button", { class: "btn listen", type: "button", onclick: () => tune(s) }, icon("play"), h("span", {}, "Listen")), ...more);
    // Keep and Remove only redraw the two lists, so the search stays where it was.
    const change = async (path, body) => { await api(path, body); mine = await api("radio"); if (here()) draw(); };
    const draw = () => {
      kept.replaceChildren(mine.length ? h("ul", { class: "list" }, mine.map((s) => row(s, btn("Remove", () => change("radio/remove", { id: s.id }), true)))) : h("div", { class: "note" }, h("p", {}, "No stations yet. Find one below and press Keep.")));
      if (found) out.replaceChildren(found.length ? h("ul", { class: "list" }, found.map((s) => row(s, mine.some((m) => m.url === s.url) ? h("span", { class: "kept" }, "Kept") : btn("Keep", () => change("radio/save", s), true)))) : h("p", {}, "No station found. Try another word."));
      mark();
    };
    const words = ["video game music", "chiptune", "synthwave", "80s", "jazz"], chips = h("div", { class: "chips" }, words.map((w) => h("button", { type: "button", onclick: guard(() => find(w)) }, w)));
    const find = async (w) => { last = radioWord = w; found = null; chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.textContent === w)); out.replaceChildren(h("p", { class: "soft" }, "Looking for stations.")); try { const list = await api("radio/search?q=" + encodeURIComponent(w)); if (last !== w || !here()) return; found = list; draw(); } catch (e) { if (last === w) out.replaceChildren(h("p", { class: "bad" }, e.message)); } };
    const f = form(async (d) => find(d.q.trim() || "chiptune"), h("input", { name: "q", type: "search", placeholder: "A style or the name of a station", "aria-label": "Search stations", maxlength: 60 }), h("button", { class: "btn", type: "submit" }, "Search")); f.className = "find";
    const own = form(async (d, x) => { await change("radio/save", d); x.reset(); toast("Station added."); }, h("div", { class: "fields" }, field("Name", "name", "text", { maxlength: 90 }), field("Address of the stream", "url", "url", { placeholder: "https://", maxlength: 500 }), h("div", {}, h("button", { class: "btn", type: "submit" }, "Add station"))));
    draw();
    if (put(top("Radio", "Your browser plays each station directly from its own server."), h("h2", {}, "Your stations"), kept, h("h2", {}, "Find more stations"), h("p", { class: "soft" }, "Press Keep to add a station to your list. You can keep up to 200."), f, chips, out, h("p", { class: "soft after" }, "The list comes from Radio Browser, where anybody can add a station. Pixeljuke cannot check if a station has the rights to its music, so look at its page first."), h("h2", {}, "Add one by hand"), own)) find(radioWord);
  },
  async play(put, id, here) { return playPage(put, here); },
  async lore(put, id, here) { return lorePage(put, here); },
  async games(put, id, here) {
    const i = (about = await api("videos/info"));
    if (i.mode === "off") return put(top("Games"), h("div", { class: "note" }, h("p", {}, "Games are an extra. There are three ways to get them, and one is enough:"), h("ul", {}, h("li", {}, "RomM, a program that keeps your game collection."), h("li", {}, "A games folder with clips of your own."), h("li", {}, "Only a free key from IGDB: the best known games of the consoles you pick, with their trailers.")), btn("Set up games", () => go("settings"))));
    if (!i.videos && i.mode !== "lists") { put(top("Games", i.state.startsWith("error") ? (i.mode === "folder" ? "" : "RomM: ") + i.state.slice(7).trim() : `Reading your games: ${i.done.toLocaleString("en")} of ${i.total ? i.total.toLocaleString("en") : "?"}.`, btn("Read again", async () => { await api("romm/refresh", {}); }, true))); if (i.state === "loading") setTimeout(() => here() && show(), 2000); return; }
    await loadFavs();
    // Old links: a number is a game for the screen
    if (/^\d+$/.test(id) || id === "play") { history.replaceState(null, "", "#games"); await tv.start({ first: id === "play" ? "" : id }); if (!here()) return; id = ""; }
    kindNow = shelves().some(([k]) => k === id) ? id : onlyLists() ? "top" : ""; const tabs = h("div", { class: "tabs" }, shelves().map(([k, t]) => h("button", { type: "button", "aria-pressed": String(k === kindNow), onclick: () => go(k ? "games/" + k : "games") }, k === "fav" ? svg("0 0 9 8", HEART, "i") : icon({ missed: "find", top: "cup" }[k] || "shelf"), t)));
    if (["missed", "top"].includes(kindNow) && i.igdb === "off") return put(top(SHELVES.find(([k]) => k === kindNow)[2], null, tabs), h("div", { class: "note" }, h("p", {}, kindNow === "top" ? "The 100 best known games of each console, and which of them you have. The list comes from IGDB, with a free key of your own." : "Well known games for your consoles that are not in your collection, each with its trailer. The list comes from IGDB, with a free key of your own."), btn("Connect IGDB", () => go("settings"))));
    return shelf(put, here, tabs, i, kindNow);
  },
  async settings(put, id, here) {
    const r = (about = await api("videos/info")), state = { off: "", loading: `Reading games: ${r.done} of ${r.total || "?"}.`, ready: `${r.mode === "folder" ? "Read from your games folder" : "Connected to " + r.url}. ${many(r.videos, "game")} with a video.` }[r.state] ?? r.state.replace("error:", "Problem:");
    const connect = form(async (d) => { await api("romm/connect", d); location.hash = "games"; location.reload(); /* the page rules now name this RomM */ }, h("div", { class: "fields" }, field("Address of RomM", "url", "url", { placeholder: "http://192.168.1.20:8080" }, "The address you use in your browser."), field("Token", "token", "password", { autocomplete: "off" }, "Make one in RomM under Client API Tokens, with only roms.read. To keep favourites the same in RomM, also give it collections.read and collections.write."), h("div", {}, h("button", { class: "btn", type: "submit" }, "Connect"))));
    const again = btn("Read games again", async () => { await api("romm/refresh", {}); toast("Reading your games again."); }, true);
    const games = r.mode === "romm" ? [h("p", {}, state), h("div", { class: "row" }, again, btn("Disconnect", async () => { await api("romm/forget", {}); show(); }, true))]
      : r.mode === "folder" ? [h("p", {}, state), h("div", { class: "row" }, again), h("details", { class: "edit" }, h("summary", {}, "Use RomM in its place"), connect)]
        : [h("p", {}, "Games are an extra, and you do not need RomM for them. Without it, put clips in the games folder (see the README), or use only the key from IGDB below."), h("h3", {}, "Connect RomM"), connect];
    const pass = form(async (d, f) => { await api("password", { old: d.old, new: d.new }); f.reset(); toast("Password changed. Other devices are signed out."); }, h("div", { class: "fields" }, field("Password now", "old", "password", { autocomplete: "current-password" }), field("New password", "new", "password", { autocomplete: "new-password", minlength: 10 }, "At least 10 characters."), h("div", {}, h("button", { class: "btn", type: "submit" }, "Change password"))));
    put(top("Settings"), h("h2", {}, "Theme"), themeCards(), h("h2", {}, "Games"), ...games, h("h2", {}, "Play"), playSettings(), h("h2", {}, "Beside the video"), bigScreen(), h("h2", {}, "Music during games"), h("p", { class: "soft" }, "When you put on music while a game plays, the songs can come from the years of the game. Albums need a year in their tags."), chipPick("era", [["1", "Songs from the game's years"], ["0", "Any song"]], localStorage.era === "0" ? "0" : "1"), ...(r.mode === "romm" ? [h("h2", {}, "Favourites in RomM"), syncing(r)] : []), h("h2", {}, "Top 100 and missed games"), lists(r.igdb, r), h("h2", {}, "Walkthroughs from YouTube"), walks(r.walk), h("h2", {}, "Password"), pass, h("h2", {}, "This device"), h("p", { class: "soft" }, "TV mode: bigger type and a clear ring round what has focus, for a screen across the room."), chipPick("tvmode", [["0", "Normal"], ["1", "TV mode"]], localStorage.tvmode === "1" ? "1" : "0", tvMode), h("p", { class: "soft", id: "sleepsay" }, sleepSay()), chipPick("", [["0", "No sleep timer"], ["30", "30 minutes"], ["60", "1 hour"], ["90", "90 minutes"]], sleepAt ? "" : "0", (k) => { sleep(Number(k)); $("sleepsay").textContent = sleepSay(); }), btn("Sign out", async () => { await api("logout", {}); audio.pause(); tv.close(); door(); }, true), h("h2", {}, "About"), h("p", { class: "soft" }, `Pixeljuke ${version}. Free music comes from the Internet Archive, the station list from Radio Browser, the lists of games from IGDB, game videos from your own collection and from YouTube.`), credits());
  },
};
// A row of choices kept on this device. With no key it only calls done.
const chipPick = (key, list, now, done) => { const c = h("div", { class: "chips", role: "group" }, list.map(([k, t]) => h("button", { type: "button", "data-k": k, "aria-pressed": String(k === now), onclick: () => { if (key) localStorage[key] = k; c.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); done?.(k); } }, t))); return c; };
const sleepSay = () => (sleepAt ? `Sleep timer: everything stops at ${new Date(sleepAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.` : "Sleep timer: stop music and videos after a while. Only on this page.");
// Who made the console photos: their licences ask for the name
const credits = () => {
  const box = h("details", { class: "edit" }, h("summary", {}, "Console photos"));
  box.addEventListener("toggle", async () => {
    if (!box.open || box.dataset.done) return; box.dataset.done = "1";
    try {
      const rows = (await (await fetch("/consoles/credits.md")).text()).split("\n").filter((l) => l.startsWith("| ") && !l.startsWith("| File")).map((l) => l.split("|").map((x) => x.trim()));
      box.append(h("p", { class: "soft" }, "From Wikimedia Commons, cut out from their background and made smaller."), h("ul", { class: "credits" }, rows.map((r) => h("li", {}, `${r[2]}: ${r[3]}, ${r[4]}. `, h("a", { href: r[5], target: "_blank", rel: "noopener noreferrer" }, "Source")))),
        h("p", { class: "soft" }, "Arcade cabinets: one CC0 picture by publicdomainq, coloured six ways."));
    } catch { box.append(h("p", { class: "soft" }, "The list could not be read.")); }
  });
  return box;
};
// Play: what plays where, and the helper that takes the big consoles to RetroBat on a Windows computer
const playSettings = () => {
  const cmd = `powershell -ExecutionPolicy Bypass -File install.ps1 -Server ${location.origin}`;
  return h("div", { class: "bigset" },
    h("p", { class: "soft" }, "Games up to PlayStation, Nintendo 64, DS, Saturn and PSP play right in the browser. Saves (Save State, and the game's own saves) stay in Pixeljuke, so you carry on on any device."),
    h("p", { class: "soft" }, "GameCube, PS2, Dreamcast, Switch and the like need an emulator on the device. On a Windows computer, install RetroBat (retrobat.org) and the Pixeljuke helper: then \u201cPlay on this PC\u201d downloads the game once and opens it there. Get the helper from the tools/windows folder of Pixeljuke, and run in that folder:"),
    h("pre", { class: "cmd" }, cmd), btn("Copy", async () => { await navigator.clipboard?.writeText(cmd); toast("Copied."); }, true),
    h("p", { class: "soft" }, "On an Android phone, Argosy (RomM's own app) plays them. Away from home, Play works over Tailscale like the rest of Pixeljuke."));
};
// Settings of this device for the big screen: when the game info folds away, and the glow at the sides of a clip
const bigScreen = () => {
  const pick = (key, list, now, done) => { const c = h("div", { class: "chips", role: "group" }, list.map(([k, t]) => h("button", { type: "button", "data-k": k, "aria-pressed": String(k === now), onclick: () => { localStorage[key] = k; c.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === k)); done?.(); } }, t))); return c; };
  return h("div", { class: "bigset" }, h("p", { class: "soft" }, "The game info folds away after this time. Click its edge to bring it back. Saved on this device."), pick("fold", FOLDS, localStorage.fold || "30", () => { if (!$("side").hidden && !$("side").classList.contains("tucked")) tuckLater(); }),
    h("p", { class: "soft" }, "When a clip does not fill the screen, its colours glow at the sides."), pick("glow", [["1", "Glow"], ["0", "Plain black"]], localStorage.glow === "0" ? "0" : "1"));
};
const consoles = (list, now) => { const x = h("select", { "aria-label": "Console" }); fillConsoles(x, list, now); return x; };
const fillConsoles = (x, list, now) => { x.replaceChildren(h("option", { value: "" }, "All consoles"), ...Object.entries(list).map(([p, c]) => h("option", { value: p }, c ? `${p} (${c})` : p))); x.value = list[now] ? now : ""; };
// The shelf. Each kind has a console choice of its own
const shelf = async (put, here, tabs, info, kind) => {
  const loved = kind === "fav", world = kind === "missed" || kind === "top", P = kind ? kind + "Platform" : "platform", O = kind ? kind + "Sort" : "sort", plat = consoles(kind ? {} : info.platforms, gameAt[P]); let word = kind ? "" : gameAt.q;
  const grid = h("div", { class: "boxes" }), more = h("div", { class: "more" }), count = h("p", { class: "soft" }); let sheet = 0, my = 0;
  const ways = kind === "top" ? { best: "Best known" } : { ...(loved && { added: "Newest" }), best: world ? "Best known" : "Best rated", name: "A to Z", year: "By year" };
  const chips = h("div", { class: "chips" }, Object.entries(ways).map(([k, t]) => h("button", { type: "button", "data-k": k, onclick: guard(() => { gameAt[O] = k; return fresh(); }) }, t)));
  const load = async () => {
    const mine = my, d = await api("games?" + new URLSearchParams({ platform: gameAt[P], sort: gameAt[O], q: word, page: sheet + 1, only: kind })); if (mine !== my || !here()) return; sheet++;
    if (kind) { if (loved || plat.options.length < 2) fillConsoles(plat, d.platforms, gameAt[P]); if (gameAt[P] && !(gameAt[P] in d.platforms)) { gameAt[P] = ""; return fresh(); } knobs(); }
    count.textContent = world ? (d.state === "loading" ? "Reading the lists from IGDB. This takes about a minute." : d.state.startsWith("error") ? "IGDB: " + d.state.slice(7) : onlyLists() ? many(d.total, "game") : kind === "top" ? `You have ${d.yours} of ${d.total}.` : many(d.total, "game") + " you do not have.") : loved && !Object.keys(d.platforms).length ? "Press the heart on a game, and it shows up here." : many(d.total, "game");
    if (world && d.state === "loading") setTimeout(() => mine === my && here() && guard(fresh)(), 4000);
    grid.append(...d.items.map((g, n) => {
      const b = h("button", { type: "button", "aria-label": `${g.name}, ${g.platform}` }, box(g), kind === "top" ? h("i", { class: "rank" }, g.rank) : !kind && gameAt.sort === "best" && !word && h("i", { class: "rank" }, (sheet - 1) * 60 + n + 1)), t = h("div", { class: "game" }, b, h("b", {}, g.name), h("span", {}, [g.platform, g.year].filter(Boolean).join(", ")), kind === "top" && !onlyLists() && h("em", { class: g.have ? "own yes" : "own" }, g.have ? "You have it" : g.where ? "You have it for " + g.where : "Missing"), h("div", { class: "row tight" }, stars(g.score), g.id > 0 && heart("games", g.id, g.name)));
      card.tile(t, b, g); return t;
    }));
    more.replaceChildren(d.more ? btn("Show more", load, true) : "");
  };
  // The cross and the order button of the rack do the same as the fields here
  const knobs = () => { const names = [...plat.options].map((o) => o.value); dial({ list: names.map((n) => n || "All"), at: Math.max(0, names.indexOf(gameAt[P])), pick: guard((i) => { gameAt[P] = plat.value = names[i]; return soon(); }), ways: Object.entries(ways), way: gameAt[O], turn: guard((k) => { gameAt[O] = k; return fresh(); }) }); };
  let soonT; const soon = () => { knobs(); clearTimeout(soonT); soonT = setTimeout(guard(fresh), 260); };
  const fresh = async () => { if (!here()) return; my++; sheet = 0; card.shut(); knobs(); grid.replaceChildren(); more.replaceChildren(); chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.k === gameAt[O])); await load(); };
  plat.onchange = guard(() => { gameAt[P] = plat.value; return fresh(); }); let t; const find = h("input", { type: "search", value: word, placeholder: loved ? "Find a favourite" : "Find a game", "aria-label": "Find a game", maxlength: 60, oninput: () => { clearTimeout(t); t = setTimeout(guard(() => { word = find.value.trim(); if (!kind) gameAt.q = word; return fresh(); }), 250); } });
  const src = h("select", { "aria-label": "Which videos" }, SOURCES.map(([k, t]) => h("option", { value: k }, t))); src.value = from2();
  src.id = "src"; src.onchange = guard(() => source(src.value));
  const info2 = h("button", { type: "button", class: "btn plain", "aria-pressed": String(card.on), onclick: () => { info2.setAttribute("aria-pressed", card.flip()); info2.textContent = "Info cards: " + (card.on ? "on" : "off"); } }, "Info cards: " + (card.on ? "on" : "off"));
  if (put(top(kind ? shelves().find(([k]) => k === kind)[2] : "Games", loved ? "Press a box to watch it, and your other favourites after it." : kind === "top" ? "The best known games, from IGDB." : kind === "missed" ? "Well known games, from IGDB." : `${many(info.videos, "game")} with a video, ${many(info.favs, "favourite")}`, tabs), h("div", { class: "tools" }, find, plat, !onlyLists() && src, info2), kind !== "top" && chips, count, grid, more)) await fresh();
};
// Play: every game of RomM, to play here in the browser, or on a device when the browser can't run its console
const playAt = { platform: "", where: "", q: "" };
const playTile = (g) => {
  const b = h("a", { class: "pbox", href: "/player?id=" + g.id, "aria-label": `Play ${g.name}, ${g.platform}` }, box(g), h("i", { class: "pwhere " + g.where }, g.where === "browser" ? "Play here" : g.app));
  b.onclick = () => { if (tv.running) tv.toggle(); hushMusic(); };
  return h("div", { class: "game" }, b, h("b", {}, g.name), h("span", {}, [g.platform, g.year].filter(Boolean).join(", ")));
};
const playPage = async (put, here) => {
  if (about.mode !== "romm") { await learn(); }
  if (about.mode !== "romm") return put(top("Play", "Play uses the games in RomM. Connect RomM in Settings first.", btn("Settings", () => go("settings"), true, "gear")));
  const grid = h("div", { class: "boxes" }), more = h("div", { class: "more" }), count = h("p", { class: "soft" }), plat = h("select", { "aria-label": "Console" }); let sheet = 0, my = 0;
  const ways = [["", "All"], ["browser", "Plays here"], ["device", "Needs a device"]];
  const chips = h("div", { class: "chips" }, ways.map(([k, t]) => h("button", { type: "button", "data-k": k, onclick: guard(() => { playAt.where = k; return fresh(); }) }, t)));
  const load = async () => {
    const mine = my, d = await api("play/games?" + new URLSearchParams({ platform: playAt.platform, where: playAt.where, q: playAt.q, page: sheet + 1 })); if (mine !== my || !here()) return; sheet++;
    if (plat.options.length < 2) { plat.replaceChildren(h("option", { value: "" }, "All consoles"), ...Object.entries(d.platforms).map(([p, c]) => h("option", { value: p }, `${p} (${c})`))); plat.value = playAt.platform; }
    count.textContent = `${many(d.total, "game")}. ${d.browser.toLocaleString("en")} of your games play right here in the browser; the rest need an emulator on the PC or the phone.`;
    grid.append(...d.items.map(playTile)); more.replaceChildren(d.more ? btn("Show more", load, true) : "");
  };
  const fresh = async () => { if (!here()) return; my++; sheet = 0; grid.replaceChildren(); more.replaceChildren(); chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.k === playAt.where))); await load(); };
  plat.onchange = guard(() => { playAt.platform = plat.value; return fresh(); });
  let t; const find = h("input", { type: "search", value: playAt.q, placeholder: "Find a game", "aria-label": "Find a game", maxlength: 60, oninput: () => { clearTimeout(t); t = setTimeout(guard(() => { playAt.q = find.value.trim(); return fresh(); }), 300); } });
  const recent = await api("play/recent").catch(() => ({ items: [] })); if (!here()) return;
  const carry = recent.items.length ? h("section", { class: "carry" }, h("h2", {}, "Carry on playing"), h("div", { class: "boxes strip" }, recent.items.slice(0, 12).map(playTile))) : "";
  if (put(top("Play", "Your RomM games, played in the browser: keyboard, game controller, or touch buttons on a phone."), carry, h("div", { class: "tools" }, plat, find), chips, count, grid, more)) await fresh();
};
// Lore: every game, with its manual and guides. A game opens its own Lore page.
const loreAt = { platform: "", which: "", q: "" };
const loreTile = (g) => h("div", { class: "game" }, h("a", { class: "pbox", href: "/lore?id=" + g.id, "aria-label": `Lore of ${g.name}, ${g.platform}` }, box(g),
  g.kept ? h("i", { class: "pwhere browser" }, `${g.kept} kept`) : g.man ? h("i", { class: "pwhere" }, "Manual") : ""), h("b", {}, g.name), h("span", {}, [g.platform, g.year].filter(Boolean).join(", ")));
const lorePage = async (put, here) => {
  if (about.mode !== "romm") { await learn(); }
  if (about.mode !== "romm") return put(top("Lore", "Lore uses the games in RomM. Connect RomM in Settings first.", btn("Settings", () => go("settings"), true, "gear")));
  const grid = h("div", { class: "boxes" }), more = h("div", { class: "more" }), count = h("p", { class: "soft" }), plat = h("select", { "aria-label": "Console" }); let sheet = 0, my = 0;
  const ways = [["", "All"], ["manual", "With a manual"], ["kept", "Kept in Lore"]];
  const chips = h("div", { class: "chips" }, ways.map(([k, t]) => h("button", { type: "button", "data-k": k, onclick: guard(() => { loreAt.which = k; return fresh(); }) }, t)));
  const load = async () => {
    const mine = my, d = await api("lore/games?" + new URLSearchParams({ platform: loreAt.platform, which: loreAt.which, q: loreAt.q, page: sheet + 1 })); if (mine !== my || !here()) return; sheet++;
    if (plat.options.length < 2) { plat.replaceChildren(h("option", { value: "" }, "All consoles"), ...Object.entries(d.platforms).map(([p, c]) => h("option", { value: p }, `${p} (${c})`))); plat.value = loreAt.platform; }
    count.textContent = `${many(d.total, "game")}. ${d.manuals.toLocaleString("en")} of your games have their manual; ${many(d.kept, "game")} ${d.kept === 1 ? "has" : "have"} guides or files kept in Lore.`;
    grid.append(...d.items.map(loreTile)); more.replaceChildren(d.more ? btn("Show more", load, true) : "");
  };
  const fresh = async () => { if (!here()) return; my++; sheet = 0; grid.replaceChildren(); more.replaceChildren(); chips.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.k === loreAt.which))); await load(); };
  plat.onchange = guard(() => { loreAt.platform = plat.value; return fresh(); });
  let t; const find = h("input", { type: "search", value: loreAt.q, placeholder: "Find a game", "aria-label": "Find a game", maxlength: 60, oninput: () => { clearTimeout(t); t = setTimeout(guard(() => { loreAt.q = find.value.trim(); return fresh(); }), 300); } });
  if (put(top("Lore", "Manuals, walkthroughs, wiki pages and your own notes, for every game. Open a game to read."), h("div", { class: "tools" }, plat, find), chips, count, grid, more)) await fresh();
};
const songRow = (t, i, list) => h("li", t.disc && t.disc !== list[i - 1]?.disc ? { "data-disc": t.disc } : {}, h("button", { class: "song", "data-play": t.key, onclick: () => start(list, i) }, h("i", {}, i + 1), h("span", {}, t.title, t.by && h("small", {}, t.by))), heart("songs", t.key, t.title));
const loved = async (put) => {
  const list = (await api("music/songs")).map(songOf);
  put(h("div", { class: "head" }, h("div", { class: "pic loved" }, svg("-3 -3 15 14", HEART)), h("div", {}, h("h1", {}, "Favourite songs"), h("p", { class: "soft" }, many(list.length, "track")), h("div", { class: "row" }, list.length && btn("Play", () => start(list, 0), false, "play"), btn("All albums", () => go("music"), true)))), h("ol", { class: "list" }, list.map((t, i) => songRow(t, i, list))));
};
const groupForm = (a, make) => { const f = form(async (d) => { await api("music/group", { id: a.id, group: d.group, name: d.name }); toast("Saved."); show(); }, h("label", {}, "Name", h("input", { name: "name", type: "text", maxlength: 120, value: a.name })), h("label", {}, "Console or group", ...make(a.group)), h("button", { class: "btn plain", type: "submit" }, "Save")); f.className = "group"; return h("details", { class: "edit" }, h("summary", {}, "Change name or group"), f); };
// Names to choose from: your consoles in RomM and the groups you already use
const groupField = async () => {
  const [m, g] = await Promise.all([api("music"), api("videos/info")]), names = new Set([...m.albums.map((a) => a.group).filter(Boolean), ...Object.keys(g.platforms || {})]);
  return (value) => [h("input", { name: "group", type: "text", list: "groups", maxlength: 60, value: value || "", placeholder: "Game Boy, Dreamcast, Jazz" }), h("datalist", { id: "groups" }, [...names].sort().map((n) => h("option", { value: n })))];
};
const album = async (put, id) => {
  await loadFavs(); if (id === "songs") return loved(put);
  const a = await api("music/" + id), cover = art(a.id, a), list = songsOf(a), c = a.credits;
  const mine = a.kind === "up", field2 = await groupField(); let sure = false;
  put(h("div", { class: "head" }, h("div", { class: "pic" }, pic(cover, a.id, a.name)), h("div", {}, h("h1", {}, a.name), h("p", { class: "soft" }, [a.by, a.year, many(a.tracks.length, "track")].filter(Boolean).join(", ")), !a.cover && a.artof && h("p", { class: "soft" }, `No cover in the folder. The picture is from ${a.artof}.`), c && h("p", {}, "Licence: ", h("a", { href: c.licence.url, target: "_blank", rel: "noopener noreferrer" }, c.licence.name), ". ", h("a", { href: c.source, target: "_blank", rel: "noopener noreferrer" }, "Original page")), groupForm(a, field2),
    h("div", { class: "row" }, btn("Play", () => start(list, mix ? Math.floor(Math.random() * list.length) : 0), false, "play"), heart("albums", a.id, a.name, true), mine && btn("Add songs", () => go("upload/" + a.id), true, "up"), (c || mine) && h("button", { class: "btn plain", onclick: guard(async (e) => { if (!sure) { sure = true; e.currentTarget.textContent = "Press again to delete it"; return; } await api(mine ? "up/remove" : "free/remove", { id: a.ref }); go("music"); }) }, "Delete album"), btn("All albums", () => go("music"), true)))),
  h("ol", { class: "list" }, list.map((t, i) => songRow(t, i, list))));
  if (seekSong) { seekSong = false; requestAnimationFrame(() => { const e = document.querySelector("#main .song.on"); if (e) { e.scrollIntoView({ block: "center" }); flash(e.parentElement); } }); }
};
const flash = (e) => { e.classList.remove("here"); void e.offsetWidth; e.classList.add("here"); };
const card = cards({
  facts: async (id) => (id > 0 ? api("games/" + id) : {}), watch: guard(async (g) => { if (!g.clip && !g.tube) return toast("IGDB knows no video of this game."); await tv.start({ first: g.id, kind: page() === "games" ? kindNow : "" }); if (tv.on) grow(true); if ($("screen").getBoundingClientRect().bottom < 120) scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" }); }),
  heart: (g) => heart("games", g.id, g.name), spine, player: () => tube.querySelector("iframe"), cover: (x) => tv.cover(x), find: async (s) => (await api("games?" + new URLSearchParams({ q: s.name.slice(0, 60), platform: s.platform }))).items.find((g) => g.id === s.id),
});

/* ---------- start ---------- */
let version = "";
const open = async () => { $("door").hidden = true; $("door").replaceChildren(); $("app").hidden = false; await loadFavs(); show(); big.wake(); };
const door = async () => {
  const s = await api("state"); version = s.version; if (s.signed) return open();
  $("app").hidden = true; $("door").hidden = false;
  const f = s.setup ? form(async (d) => { await api("setup", d); open(); }, field("Setup code", "code", "text", { autocomplete: "off", maxlength: 20 }), field("New password", "password", "password", { minlength: 10, autocomplete: "new-password" }, "At least 10 characters."), h("button", { class: "btn", type: "submit" }, "Start"))
    : form(async (d) => { await api("login", d); open(); }, field("Password", "password", "password", { autocomplete: "current-password" }), h("button", { class: "btn", type: "submit" }, "Sign in"));
  f.classList.add("fields");
  $("door").replaceChildren(h("div", { class: "shop" }, h("div", {}, h("img", { src: "/icon.svg", alt: "" }), logo())), h("div", { class: "in" }, h("h1", {}, s.setup ? "Set up Pixeljuke" : "Welcome back"), s.setup && h("p", { class: "soft" }, "The setup code is in the program's window. With Docker: ", h("code", {}, "docker compose logs pixeljuke")), f)); f.querySelector("input").focus();
};
$("top").append(logo()); $("left").prepend(logo()); $("idle").append(logo(), "Put on some music"); $("app").classList.add("big"); words(); louder(); picture(); dial({}); grow(false); paint();
$("nav").append(...PAGES.map(([p, label, ic]) => h("button", { "data-page": p, "aria-label": label, onclick: () => go(p) }, icon(ic), h("span", {}, p === "music" ? "Library" : label))));
let quiet = false; addEventListener("hashchange", () => { if (!quiet) grow(false); quiet = false; show(); }); guard(door)();
