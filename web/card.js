// The card of a game: its box flies out of the shelf and opens. Rest the mouse on a box, press Enter, or tap.
import { calm, h, icon, pic } from "/ui.js";
const REST = 750; // so long the mouse rests on a box before its card opens
const some = (a, n = 2) => (a?.length ? a.slice(0, n).join(", ") + (a.length > n ? ` and ${a.length - n} more` : "") : "");
const size = (b) => (b >= 2 ** 30 ? (b / 2 ** 30).toFixed(1) + " GB" : b >= 2 ** 20 ? (b / 2 ** 20).toFixed(1) + " MB" : Math.ceil(b / 1024) + " KB");
const rows = (f) => [["Made by", some(f.dev)], ["Published by", some(f.pub)], ["Kind", some(f.kind, 3)], ["World", some(f.world, 3)], ["View", some(f.view)], ["Players", f.players === "1" ? "1, on your own" : f.players], ["Age", some(f.age)], ["Series", some(f.series, 1)], ["Also on", some(f.also, 3)], ["On your disk", f.size ? size(f.size) : ""]].filter((r) => r[1]);
const meter = (name, v, cls) => [h("div", { class: "r" }, h("span", {}, name), h("b", { "data-to": v }, calm ? v : 0)), h("div", { class: "seg " + cls, "aria-hidden": "true" }, Array.from({ length: 20 }, (_, x) => h("i", { class: x < Math.round(v / 5) && "on", style: `--n:${x}` })))];

export const cards = ({ facts, watch, heart, spine, find, player, cover }) => {
  let el = null, tile = null, next = null, wait, bye, turn = 0, on = localStorage.cards !== "0", touch = false; const cache = new Map();
  const ask = (g) => { if (!cache.has(g.id)) { if (cache.size > 300) cache.clear(); const p = facts(g.id).catch(() => { cache.delete(g.id); return {}; }); cache.set(g.id, p); } return cache.get(g.id); };
  const shut = (back, keep) => { if (!keep) { next = null; clearTimeout(wait); } /* keep: the mouse already rests on another box */ clearTimeout(bye); turn++; if (!el) return; const t = tile; el.querySelectorAll("video").forEach((v) => { v.pause(); v.removeAttribute("src"); v.load(); }); el.remove(); el = tile = null; cover(false); t?.classList.remove("out"); if (back) t?.querySelector("button")?.focus(); };
  const open = async (g, from, t, keys) => {
    if (el && t && t === tile) return; shut(); /* t is the box on the shelf; a card opened from elsewhere has none */ const my = ++turn, f = await Promise.race([ask(g), new Promise((r) => setTimeout(r, 1500, {}))]); if (my !== turn || (t && !t.isConnected)) return; tile = t;
    const day = f.date && new Date(f.date + "T00:00:00Z"), old = day && new Date().getFullYear() - day.getUTCFullYear(), play = () => { shut(); watch(g); };
    const tv = h("div", { class: "tv" }), plain = () => tv.prepend(f.shots?.[0] ? h("img", { src: f.shots[0], alt: "" }) : pic(g.cover, g.name));
    if (g.clip) { const v = h("video", { src: g.clip, loop: true, playsinline: true }); v.muted = true; v.onerror = () => { if (v.isConnected && el) { v.remove(); plain(); } }; tv.append(v); if (!calm) v.play().catch(() => {}); else v.controls = true; } else plain();
    const show = (b, u) => { tv.querySelector(".shot")?.remove(); shots.querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); if (u) tv.append(h("img", { class: "shot", src: u, alt: "" })); };
    const shots = h("div", { class: "shots" }, (f.shots || []).map((u, x) => { const i = h("img", { src: u, alt: "" }), b = h("button", { type: "button", "aria-label": `Picture ${x + 1}`, "aria-pressed": "false" }, i); b.onpointerenter = b.onfocus = b.onclick = () => show(b, u); i.onerror = () => b.remove(); return b; })); shots.onpointerleave = () => show();
    const art = f.art && h("img", { class: "art1", src: f.art, alt: "" }); if (art) art.onerror = () => art.remove();
    const go = h("button", { type: "button", class: "btn", onclick: play }, icon("play"), "Play on the big screen"), out = (href, text) => href && h("a", { class: "btn plain", href, target: "_blank", rel: "noopener noreferrer" }, text);
    const inner = h("div", { class: "in" }, pic(g.cover || g.small, g.name), h("div", { class: "sp" }, g.name), h("div", { class: "sp rr" }), h("div", { class: "bk" }, g.name), h("div", { class: "sh1" })); inner.style.setProperty("--c", spine(g.platform));
    const box = h("button", { type: "button", class: "bx", tabindex: -1, "aria-hidden": "true", onclick: play }, inner, h("i", { class: "fl" }));
    const about = f.about || g.about, like = (f.like || []).map((s) => { const b = h("button", { type: "button", title: `${s.name}, ${s.platform}`, "aria-label": s.name, onclick: async () => { const r = b.getBoundingClientRect(); const n = await find(s); if (n) open(n, r, null, true); } }, pic(s.small, s.name)); return b; });
    const bdy = h("div", { class: "bdy" }, h("div", { class: "hero" }, art, h("div", {}, h("h2", {}, g.name), h("div", { class: "sub" }, [f.platform || g.platform, day ? day.toLocaleDateString("en-IE", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }) : g.year].filter(Boolean).join(", ")),
      (old > 0 || f.votes > 0) && h("div", { class: "sub" }, [old > 0 && `${old} ${old === 1 ? "year" : "years"} old`, f.votes > 0 && `scored by ${f.votes.toLocaleString("en-IE")} ${f.votes === 1 ? "player" : "players"}`].filter(Boolean).join(", ")), f.rank > 0 && f.rank <= 100 && f.of > 4 && h("div", { class: "rk" }, `Number ${f.rank} of your ${f.of.toLocaleString("en-IE")} on this console`)),
    h("div", { class: "sc" }, g.score ? meter("Score", g.score, "") : null, f.critics ? meter("Critics", f.critics, "two") : null)),
    h("div", { class: "mid" }, h("div", { class: "st" }, tv, shots, like.length ? h("div", { class: "sim" }, h("span", {}, "Like this, on your shelf"), like) : null), h("div", {}, about && h("p", { class: "ab st" }, about), h("dl", {}, rows(f).map(([a, b]) => h("div", { class: "st" }, h("dt", {}, a), h("dd", {}, b)))))),
    h("div", { class: "ft" }, go, g.play ? window.pjPlay?.(g, "btn") : null, g.id > 0 ? h("a", { class: "btn plain", href: "/lore?id=" + g.id }, "Lore") : out(f.manual, "Manual"), out(g.link, g.id > 0 ? "Open in RomM" : "Look it up on IGDB"), g.id > 0 && heart(g)));
    el = h("div", { id: "pop", role: "dialog", "aria-label": g.name }, bdy, box, h("button", { type: "button", class: "bye", "aria-label": "Close", onclick: () => shut(true) }, "×")); document.getElementById("rack").append(el);
    const small = innerWidth <= 760, W = el.offsetWidth, yt = player()?.getBoundingClientRect(); let low = 46;
    // YouTube wants nothing on top of its player: the card stays below it, or the player rests until the card is gone
    if (yt && yt.bottom > 0) { if (!small && innerHeight - yt.bottom > 420) { low = yt.bottom + 44; bdy.style.maxHeight = innerHeight - low - 14 + "px"; } else cover(true); }
    const H = el.offsetHeight, within = (v, a, b) => Math.max(a, Math.min(v, Math.max(a, b))), cx = from.x + from.width / 2, cy = from.y + from.height / 2;
    const X = small ? 8 : within(cx - 120, 16, document.documentElement.clientWidth - W - 16), Y = small ? 8 : within(cy - 82, low, innerHeight - H - 14); el.style.left = X + "px"; el.style.top = Y + "px"; t?.classList.add("out");
    if (!calm) {
      const to = box.getBoundingClientRect(), dx = cx - to.x - to.width / 2, dy = cy - to.y - to.height / 2, me = el, t0 = performance.now() + 260; bdy.style.transformOrigin = `${cx - X}px ${cy - Y}px`; bdy.classList.add("opening"); setTimeout(() => bdy.classList.remove("opening"), 900);
      bdy.animate([{ transform: "scale(.16)", opacity: 0 }, { transform: "scale(1)", opacity: 1 }], { duration: 300, easing: "cubic-bezier(.2,1.12,.3,1)" });
      box.animate([{ transform: `translate(${dx}px,${dy}px) scale(${from.height / to.height})` }, { transform: `translate(${dx * 0.3}px,${dy * 0.3 - 24}px) scale(1.12)`, offset: 0.6 }, { transform: "none" }], { duration: 620, easing: "cubic-bezier(.3,.7,.3,1)" });
      inner.animate([{ transform: "rotateY(-336deg)" }, { transform: "rotateY(24deg)" }], { duration: 680, easing: "cubic-bezier(.25,.7,.25,1)" });
      el.querySelectorAll(".st").forEach((s, x) => s.animate([{ opacity: 0, transform: "translateY(14px)" }, { opacity: 1, transform: "none" }], { duration: 240, delay: 130 + x * 32, fill: "backwards", easing: "ease-out" }));
      const up = (now) => { const k = Math.max(0, Math.min(1, (now - t0) / 450)); me.querySelectorAll("[data-to]").forEach((b) => (b.textContent = Math.round(b.dataset.to * k))); if (k < 1 && el === me) requestAnimationFrame(up); }; requestAnimationFrame(up);
      el.onpointermove = (e) => { if (e.pointerType === "touch") return; me.style.setProperty("--mx", (((e.clientX - X) / W) * 2 - 1).toFixed(3)); me.style.setProperty("--my", (((e.clientY - Y) / H) * 2 - 1).toFixed(3)); };
    }
    el.onpointerenter = () => clearTimeout(bye); el.onpointerleave = (e) => { if (e.pointerType !== "touch" && !el?.querySelector(":focus-visible")) bye = setTimeout(() => shut(false, true), 220); }; if (keys) go.focus({ preventScroll: true });
  };
  const rect = (t) => (t.querySelector(".b3") || t).getBoundingClientRect();
  addEventListener("keydown", (e) => { if (e.key === "Escape" && el) shut(true); }); addEventListener("scroll", (e) => { if (el && e.target !== document && el.contains(e.target)) return; if (el && innerWidth > 760) return shut(); clearTimeout(wait); if (next) wait = setTimeout(next, REST); /* the list stopped under the mouse */ }, { passive: true, capture: true }); addEventListener("pointerdown", (e) => { if (el && !el.contains(e.target)) shut(); });
  return {
    shut, open: (g, from) => open(g, from.getBoundingClientRect(), null, true), get on() { return on; }, flip() { on = !on; localStorage.cards = on ? "1" : "0"; shut(); return on; },
    // Gives a box on the shelf its card. A click plays the game, as before.
    tile(t, b, g) {
      b.addEventListener("pointerdown", (e) => (touch = e.pointerType === "touch"));
      b.addEventListener("pointerenter", (e) => { if (!on || e.pointerType === "touch") return; clearTimeout(wait); ask(g); next = () => { next = null; open(g, rect(t), t); }; wait = setTimeout(next, REST); });
      b.addEventListener("pointerleave", () => { next = null; clearTimeout(wait); if (!el) turn++; });
      b.addEventListener("click", (e) => { next = null; clearTimeout(wait); if (on && (touch || e.detail === 0)) open(g, rect(t), t, !touch); else { shut(); watch(g); } touch = false; });
    },
  };
};
