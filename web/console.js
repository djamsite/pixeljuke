// The controls of the rack: two sticks, a cross, one big button to turn and three to press.
import { calm, h, icon, raw } from "/ui.js";
import { colours } from "/visuals.js";

// Colours live in style.css under the same name. Here is what else changes.
export const THEMES = {
  cube: { n: "Indigo Cube", btn: "bean", pad: "cross", bar: "#5b52a3", c: ["#ffb03a", "#ff8a3d", "#ff4f79", "#4fc3b0"] },
  disc: { n: "Grey Disc 95", btn: "round", pad: "split", vol: "disc", bar: "#c3c4ca", c: ["#5fd9b8", "#8ae6ff", "#ff9ec4", "#ff7a70"] },
  night16: { n: "Night Disc 16", btn: "round", pad: "disc", vol: "disc", bar: "#26272b", c: ["#e8483b", "#ff8f5c", "#ffffff", "#8a93a8"] },
  swirl: { n: "White Swirl", btn: "round", pad: "cross", bar: "#f2f3f5", c: ["#3b86e6", "#ffa04d", "#f3c62c", "#e2463f"] },
  super16: { n: "Super Violet", btn: "round", pad: "cross", bar: "#d2cfd9", c: ["#8c74e0", "#b3a5e2", "#ff9ec4", "#7fd6c2"] },
  eight: { n: "Eight Bit Red", btn: "pill", pad: "cross", bar: "#dcd9d3", c: ["#cf2020", "#ff6d62", "#ffffff", "#8f8b85"] },
  pocket: { n: "Pocket Green", btn: "pill", pad: "cross", bar: "#d0cdc4", c: ["#ffb03a", "#ff8a3d", "#ff4f79", "#4fc3b0"] },
  smoke: { n: "Smoke 64", btn: "round", pad: "cross", bar: "#53545b", c: ["#3f78f0", "#28b75b", "#f3c21f", "#e24a45"] },
  wood: { n: "Wood 77", btn: "pill", pad: "disc", bar: "#2b2623", c: ["#ff9b3d", "#ff7a2e", "#ffd9a0", "#c7bcae"] },
};
const shapes = [], dark = (c, p) => `color-mix(in srgb,${c},#000 ${p}%)`;
export const theme = () => document.documentElement.dataset.face;
export const wear = (k) => {
  if (!THEMES[k]) k = "cube"; localStorage.theme = k; document.documentElement.dataset.face = k; colours(THEMES[k].c); shapes.forEach((f) => f(THEMES[k]));
  document.querySelector("meta[name=theme-color]").content = THEMES[k].bar; document.querySelectorAll("[data-t]").forEach((b) => b.setAttribute("aria-checked", b.dataset.t === k));
};
export const cards = () => h("div", { class: "th", role: "radiogroup", "aria-label": "Theme" }, Object.entries(THEMES).map(([k, t]) => h("button", { type: "button", class: "tc", role: "radio", "data-face": k, "data-t": k, "aria-checked": String(k === theme()), onclick: () => wear(k) }, h("span", { class: "minipad", "aria-hidden": "true" }, h("i"), h("i"), h("i"), h("i")), h("b", {}, t.n))));

const V = (x, c = "") => `<svg viewBox="-50 -50 100 100" class="${c}" aria-hidden="true">${x}</svg>`;
const OCT = Array.from({ length: 8 }, (_, i) => { const t = ((i + 0.5) * Math.PI) / 4; return (52 * Math.sin(t)).toFixed(1) + " " + (-52 * Math.cos(t)).toFixed(1); }).join("L");
const DEFS = `<svg width="0" height="0" class="defs" aria-hidden="true"><defs>${["pg", "pr", "ps", "py"].map((i) => `<radialGradient id="${i}" cx=".36" cy=".26" r=".82"><stop offset="0" data-s="stop-color:color-mix(in srgb,var(--${i}),#fff var(--gl))"/><stop offset=".45" data-s="stop-color:var(--${i})"/><stop offset="1" data-s="stop-color:${dark(`var(--${i})`, 28)}"/></radialGradient>`).join("")}<linearGradient id="dish" x1="0" y1="0" x2="1" y2="1"><stop offset="0" data-s="stop-color:${dark("var(--di)", 45)}"/><stop offset="1" data-s="stop-color:var(--di)"/></linearGradient><radialGradient id="well"><stop offset=".3" stop-color="#0b0b12"/><stop offset="1" data-s="stop-color:${dark("var(--di)", 55)}"/></radialGradient></defs></svg>`;

// One push is one step, holding on gives more. The stick never keeps an angle: lamps and names show the choice.
const hold = (el, pos, step) => {
  let t, dir = "", down = false, k;
  const go = (d) => { if (d === dir) return; dir = d; clearTimeout(t); if (!d) return; step(d === "+" ? 1 : -1); const again = () => { step(d === "+" ? 1 : -1); t = setTimeout(again, 230); }; t = setTimeout(again, 480); };
  const at = (e) => { const b = el.getBoundingClientRect(); return [(e.clientX - b.x - b.width / 2) / (b.width / 2), (e.clientY - b.y - b.height / 2) / (b.height / 2)]; };
  const put = (x, y) => { el.style.setProperty("--x", x); el.style.setProperty("--y", y); };
  el.addEventListener("pointerdown", (e) => { if (e.button) return; down = true; el.setPointerCapture(e.pointerId); el.classList.add("held"); go(pos(...at(e), put)); });
  el.addEventListener("pointermove", (e) => { if (down) go(pos(...at(e), put)); });
  for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(n, () => { if (!down) return; down = false; el.classList.remove("held"); go(""); pos(0, 0, put); });
  el.addEventListener("keydown", (e) => { const v = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!v) return; e.preventDefault(); e.stopPropagation(); const d = pos(...v, put); if (d) step(d === "+" ? 1 : -1); clearTimeout(k); k = setTimeout(() => pos(0, 0, put), 130); });
  put(0, 0);
};
const knob = (cls, label, size) => { const el = h("button", { type: "button", class: cls, role: "slider", "aria-label": label }); el.style.width = el.style.height = size + "px"; return el; };
const stick = (label, size, col, rr, rings, axis, step) => {
  const el = knob("stk", label, size), M = size * 0.17, low = dark(`var(--${col})`, 36);
  el.append(raw(V(`<path d="M${OCT}Z" data-s="fill:var(--gate);stroke:${dark("var(--gate)", 35)}" stroke-width="1.5" stroke-linejoin="round"/><path d="M${OCT}Z" transform="scale(.88)" fill="url(#well)"/>`) + V(`<circle r="${rr * 0.95}" fill="#000" opacity=".45"/>`, "sh") + V(`<circle r="${rr * 0.62}" fill="#3a3b48"/>`, "stem")
    + V(`<circle r="${rr}" cy="3.5" data-s="fill:${low}"/><circle r="${rr}" fill="url(#${col})"/>${rings.map((q) => `<circle r="${q}" fill="none" data-s="stroke:${low}" stroke-width="2.2"/><circle r="${q}" cy="1.3" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width=".9"/>`).join("")}`, "cap")));
  hold(el, (x, y, put) => { const d = Math.hypot(x, y), q = d > 1 ? 1 / d : 1, up = axis === "y" || (axis === "xy" && Math.abs(y) >= Math.abs(x)), a = up ? y : x, b = up ? x : y; put(x * q * M, y * q * M); return Math.abs(a) < 0.42 || Math.abs(a) < Math.abs(b) * 0.7 ? "" : a < 0 ? "-" : "+"; }, step); return el;
};
const X0 = "M-13 -42Q-13 -45 -10 -45H10Q13 -45 13 -42V-13H42Q45 -13 45 -10V10Q45 13 42 13H13V42Q13 45 10 45H-10Q-13 45 -13 42V13H-42Q-45 13 -45 10V-10Q-45 -13 -42 -13H-13Z", ARM = "M-13 -42Q-13 -45 -10 -45H10Q13 -45 13 -42V-19L0 -6L-13 -19Z";
const LOW = `data-s="fill:${dark("var(--dp)", 50)}"`, TOP = `data-s="fill:var(--dp);stroke:color-mix(in srgb,var(--dp),#fff 45%)"`, four = (st, y) => [0, 90, 180, 270].map((g) => `<path d="${ARM}" transform="translate(0 ${y}) rotate(${g})" ${st}/>`).join("");
const PADS = {
  cross: `<path d="${X0}" transform="translate(0 4)" ${LOW}/><path d="${X0}" ${TOP}/><circle r="9" fill="#0000001c"/>`, split: four(LOW, 4) + four(TOP, 0),
  disc: `<circle r="46" cy="4" ${LOW}/><circle r="46" ${TOP}/><path d="${X0}" transform="scale(.9)" fill="#fff" opacity=".1"/><path d="${X0}" transform="scale(.9)" fill="none" stroke="#000" stroke-opacity=".5" stroke-width="1.5"/>`,
};
const cross = (label, size, step) => {
  const el = knob("dp", label, size); let ar = [];
  shapes.push((t) => { el.replaceChildren(raw(V('<circle r="56" fill="url(#dish)"/>') + V(PADS[t.pad] + '<path class="ar" d="M37 0l-10 -7v14z"/><path class="ar" d="M-37 0l10 -7v14z"/><path class="ar" d="M0 -37l-7 10h14z"/><path class="ar" d="M0 37l-7 -10h14z"/>', "pl"))); ar = el.querySelectorAll(".ar"); });
  hold(el, (px, py, put) => { const side = Math.abs(px) > Math.abs(py), off = Math.max(Math.abs(px), Math.abs(py)) < 0.18, x = off || !side ? 0 : Math.sign(px), y = off || side ? 0 : Math.sign(py); put(x, y); ar.forEach((a, i) => a.classList.toggle("on", [x > 0, x < 0, y < 0, y > 0][i])); return x + y > 0 ? "+" : x + y < 0 ? "-" : ""; }, step); return el;
};
// The buttons around the big one sit on one circle
const spot = (t, R) => [168 + R * Math.sin(t / 57.2958), 166 - R * Math.cos(t / 57.2958)].map((v) => v.toFixed(1)).join(" "), arc = (a, b, R) => `M${spot(a, R)}A${R} ${R} 0 0 1 ${spot(b, R)}`;
const SIGN = { 1: '<path d="M-9 -7H9M-9 0H4M-9 7H-1" stroke-width="3"/>', 2: '<path d="M-10 -5H-5L4 6H8M-10 6H-5L4 -5H8M5 -9L9 -5L5 -1M5 2L9 6L5 10" stroke-width="2.6" stroke-linejoin="round"/>' };
const bean = (label, a, b, n, go) => {
  const el = h("button", { type: "button", class: "pb bean", "aria-label": label, onclick: go });
  shapes.push((t) => {
    const m = (a + b) / 2, [p, q, W] = { bean: [a, b, 30], pill: [m - 9, m + 9, 30], round: [m - 0.05, m + 0.05, 46] }[t.btn], d = arc(p, q, 122), [x, y] = spot(m, 122).split(" ").map(Number), c = `var(--b${n})`;
    el.replaceChildren(raw(`<svg viewBox="0 0 326 322" fill="none" stroke-linecap="round" aria-hidden="true"><path class="rim" d="${d}" data-s="stroke:${dark("var(--di)", 35)}" stroke-width="${W + 8}"/><path d="${d}" transform="translate(0 5)" data-s="stroke:${dark(c, 50)}" stroke-width="${W}"/><g class="mv"><path d="${d}" data-s="stroke:${c}" stroke-width="${W}"/>${t.btn === "round" ? `<ellipse cx="${x - 7}" cy="${y - 13}" rx="11" ry="5" transform="rotate(-24 ${x - 7} ${y - 13})" fill="#fff" opacity=".28"/>` : `<path d="${arc(p + 1, q - 1, 133)}" stroke="#fff" stroke-opacity=".45" stroke-width="3"/>`}<g transform="translate(${x} ${y})" data-s="stroke:var(--i${n})">${SIGN[n]}</g></g></svg>`));
  });
  return el;
};

const N = 31, tell = (el, text, i, n) => { el.setAttribute("aria-valuemin", 0); el.setAttribute("aria-valuemax", Math.max(0, n - 1)); el.setAttribute("aria-valuenow", Math.max(0, i)); el.setAttribute("aria-valuetext", text); };
const lamps = (el, i, n) => { const m = n > 12 ? 0 : n; if (el.children.length !== m) el.replaceChildren(...Array.from({ length: m }, () => h("i"))); [...el.children].forEach((x, y) => x.classList.toggle("on", y === i)); if (!m) el.textContent = ""; if (n > 12) el.textContent = `${i + 1} of ${n}`; };

// Builds everything once. `on` says what happens, the answer has one function to show each value.
export const controls = (left, right, names, icons, on) => {
  document.body.prepend(raw(DEFS));
  const src = stick("Source", 94, "ps", 32, [24, 17, 10], "y", on.source);
  // Five windows, like Picture: with more names they roll past, the chosen one in the middle
  let srcAt = 0; const many = names.length > 5, srcNear = (d) => (srcAt + d + names.length) % names.length;
  const rows = (many ? [-2, -1, 0, 1, 2] : names.map((_, i) => i)).map((d, i) => h("button", { type: "button", role: "radio", class: "r" + (many ? 2 - Math.abs(d) : Math.min(i, names.length - 1 - i)), onclick: () => on.sourceAt(many ? srcNear(d) : i) }, ...(many ? [] : [icon(icons[i]), names[i]])));
  // A line from the stick to each name
  const lines = (on) => raw(`<svg class="ways" viewBox="0 0 212 170" aria-hidden="true">${["M74 41L79 22", "M91 58L97 52", "M98 85H105", "M91 112L97 118", "M74 129L79 148"].map((d, i) => `<path d="${d}"${i === on ? ' class="on"' : ""}/>`).join("")}</svg>`), srcL = lines(), ways = [...srcL.querySelectorAll("path")];
  const con = cross("Console", 86, on.console), conN = h("div", { class: "nm" }, "Console"), conV = h("div", { class: "vl" }), conL = h("div", { class: "lamps" });
  // Picture has more names than windows: five show, they roll past and the chosen one stays in the middle
  let pics = [], picAt = 0; const pict = stick("Picture", 94, "py", 28, [17], "xy", on.picture), near = (d) => (picAt + d + pics.length) % pics.length;
  const slots = [-2, -1, 0, 1, 2].map((d) => h("button", { type: "button", role: "radio", class: "r" + (2 - Math.abs(d)), "aria-checked": String(!d), onclick: () => on.pictureAt(near(d)) })), picO = h("div", { class: "ol flip", role: "radiogroup", "aria-label": "Picture" }, lines(2), slots);
  const ticks = Array.from({ length: N }, (_, i) => { const t = h("i", { class: "vt" }); t.style.transform = `rotate(${-135 + i * 9}deg) translateY(-90px)`; return t; });
  const vol = h("button", { type: "button", class: "vol", role: "slider", "aria-label": "Volume. Press for silence" }), volN = h("span"), ordN = h("span"), sndN = h("span"), clu = h("div", { class: "clu" }); let v = 0, silent = false;
  shapes.push((t) => {
    const g = t.vol === "disc" ? '<g class="rt"><path d="M0 -38V-22" stroke="#fff" stroke-width="8.5" stroke-linecap="round"/><path d="M0 -38V-22" stroke="#c22a28" stroke-width="5.5" stroke-linecap="round"/></g>'
      : `<circle r="44" fill="url(#pg)"/><circle r="39" fill="none" stroke="#fff" stroke-opacity=".16" stroke-width="1.5"/><ellipse cx="-13" cy="-23" rx="18" ry="9" transform="rotate(-24)" fill="#fff" opacity=".3"/><g class="rt"><path d="M0 -37V-20" data-s="stroke:${dark("var(--pg)", 55)}" stroke-width="8" stroke-linecap="round"/><path d="M0 -37V-20" stroke="#fff" stroke-width="5" stroke-linecap="round"/></g>`;
    vol.replaceChildren(raw(V(`<circle r="50" fill="url(#dish)"/>${t.vol === "disc" ? "" : `<circle r="46" cy="5" fill="#0008"/><circle r="44" cy="4.5" data-s="fill:${dark("var(--pg)", 55)}"/>`}`) + `<div class="top3">${t.vol === "disc" ? '<div class="cd"></div>' : ""}${V(g)}</div>`));
  });
  // Turns with the finger, from wherever it was grabbed. A press without turning is silence.
  let last, moved = false, down = false, x0, y0; const at = (e) => { const b = vol.getBoundingClientRect(); return Math.atan2(e.clientX - b.x - b.width / 2, b.y + b.height / 2 - e.clientY) * 57.2958; };
  vol.onpointerdown = (e) => { if (e.button) return; down = true; moved = false; x0 = e.clientX; y0 = e.clientY; vol.classList.add("in"); vol.classList.remove("byKey"); vol.setPointerCapture(e.pointerId); };
  vol.onpointermove = (e) => { if (!down || (!moved && Math.hypot(e.clientX - x0, e.clientY - y0) < 5)) return; if (!moved) { moved = true; vol.classList.remove("in"); last = at(e); return; } const q = at(e); let d = q - last; if (d > 180) d -= 360; if (d < -180) d += 360; last = q; on.volume(Math.max(0, Math.min(30, v + d / 9))); };
  vol.onpointerup = vol.onpointercancel = () => { down = false; vol.classList.remove("in"); }; vol.onclick = () => { if (moved) return void (moved = false); on.silence(!silent); };
  vol.onkeydown = (e) => { const s = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (!s) return; e.preventDefault(); e.stopPropagation(); vol.classList.add("byKey"); on.volume(Math.max(0, Math.min(30, Math.round(v) + s))); };
  const ord = bean("Order", -30, 16, 1, on.order), rnd = bean("Random", 62, 104, 2, on.random), snd = h("button", { type: "button", class: "pb snd", onclick: on.sound });
  snd.append(raw(`<svg viewBox="-50 -50 100 100" aria-hidden="true"><circle r="50" fill="url(#dish)"/><circle r="40" cy="6" data-s="fill:${dark("var(--pr)", 45)}"/><g class="mv"><circle r="40" fill="url(#pr)"/><ellipse cx="-12" cy="-21" rx="17" ry="8" transform="rotate(-24)" fill="#fff" opacity=".32"/><g transform="scale(1.4)" data-s="fill:var(--i3)"><path d="M-11 -4H-6L0 -9V9L-6 4H-11Z"/><path d="M4 -5Q8 0 4 5M8 -9Q15 0 8 9" fill="none" data-s="stroke:var(--i3)" stroke-width="2.3" stroke-linecap="round"/></g></g></svg>`));
  const lab = (cls, ...k) => h("div", { class: "lab " + cls }, ...k), ordL = lab("l1", "Order ", ordN);
  clu.append(...ticks, ord, rnd, snd, vol, ordL, lab("l2", "Random"), lab("l3", "Sound ", sndN), lab("l4", "Volume ", volN));
  left.append(h("div", { class: "dn" }, h("div", { class: "info l" }, conN, conV, conL), con), h("div", { class: "up" }, src, h("div", { class: "ol", role: "radiogroup", "aria-label": "Source" }, srcL, rows)));
  right.append(h("div", { class: "dn" }, picO, h("div", { class: "post" }, pict, h("div", { class: "nm" }, "Picture"))), clu);
  wear(localStorage.theme);
  return {
    source(i) {
      if (many) {
        const step = (i - srcAt + names.length) % names.length; srcAt = Math.max(0, i);
        rows.forEach((b, x) => { const n = srcNear(x - 2); b.replaceChildren(icon(icons[n]), names[n]); b.setAttribute("aria-checked", x === 2); b.setAttribute("aria-label", names[n]); ways[x]?.classList.toggle("on", x === 2); if (step && !calm) b.animate([{ transform: `translateY(${step <= names.length / 2 ? 14 : -14}px)`, opacity: 0.4 }, {}], 170); });
      } else rows.forEach((b, x) => { b.setAttribute("aria-checked", x === i); ways[x]?.classList.toggle("on", x === i); });
      tell(src, names[i] ?? "", i, names.length);
    },
    console(word, list, i) { conN.textContent = word; con.disabled = list.length < 2; con.parentNode.classList.toggle("idle", con.disabled); conV.textContent = con.disabled ? "Not used here" : list[i]; lamps(conL, i, con.disabled ? 0 : list.length); con.setAttribute("aria-label", word); tell(con, list[i] ?? "", i, list.length); },
    order(text) { ord.disabled = !text; ordL.classList.toggle("idle", !text); ordN.textContent = text || ""; ord.setAttribute("aria-label", text ? "Order: " + text : "Order"); },
    picture(list, i) {
      const step = pics.length ? (i - picAt + list.length) % list.length : 0; pics = list; picAt = i; tell(pict, list[i][1], i, list.length);
      slots.forEach((b, x) => { const [k, t] = list[near(x - 2)]; b.replaceChildren(icon(k), t); if (step && !calm) b.animate([{ transform: `translateY(${step <= list.length / 2 ? 14 : -14}px)`, opacity: 0.4 }, {}], 170); });
    },
    sound(text) { sndN.textContent = text; snd.setAttribute("aria-label", "Sound from: " + text); },
    volume(x, mute) { v = x; silent = mute; const n = Math.round(x); vol.style.setProperty("--a", x * 9 - 135 + "deg"); ticks.forEach((t, i) => t.classList.toggle("on", i <= n && n > 0)); clu.classList.toggle("mute", mute); volN.textContent = mute ? "Off" : n; tell(vol, mute ? "Silent" : String(n), n, N); },
  };
};
