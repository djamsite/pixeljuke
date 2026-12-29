// Small helpers that every part of the page uses.
// Every text goes in as text, never as HTML: names of songs, stations and games come from strangers.
export const h = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "style") e.style.cssText = v; // the page rules forbid style="..." in the markup
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat().filter((x) => x != null && x !== false));
  return e;
};
const NS = "http://www.w3.org/2000/svg";
export const svg = (box, d, cls) => { const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", box); s.setAttribute("aria-hidden", "true"); if (cls) s.setAttribute("class", cls); p.setAttribute("d", d); s.append(p); return s; };
const ICON = {
  music: "M8 3h12v13h-1a3 3 0 1 1-1-5V7h-8v11H9a3 3 0 1 1-1-5z", book: "M3 4h7l2 2 2-2h7v15h-7l-2 2-2-2H3zm2 2v11h5l1 1V8L9 6zm14 0h-4l-2 2v10l1-1h5z", free: "M10 3h4v8h4l-6 6-6-6h4zM4 19h16v2H4z", radio: "M17 2l1 2-8 3h11v14H3V7zM7 11a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zm6 0v2h6v-2zm0 4v2h6v-2z",
  game: "M4 6h16v2h2v10h-5v-2h-2v-2H9v2H7v2H2V8h2zm2 3v2H4v2h2v2h2v-2h2v-2H8V9zm9 0v2h2V9zm3 3v2h2v-2z", up: "M10 15h4V9h4l-6-6-6 6h4zM4 18h16v3H4z", full: "M3 3h7v3H6v4H3zm11 0h7v7h-3V6h-4zM3 14h3v4h4v3H3zm15 0h3v7h-7v-3h4z", shelf: "M3 3h5v14H3zm7 0h5v14h-5zm7 2h4v12h-4zM2 19h20v2H2z", gear: "M4 5h9v3H4zm11-2h3v7h-3zm5 2h1v3h-1zM4 16h2v3H4zm4-2h3v7H8zm5 2h8v3h-8z",
  sync: "M12 4a8 8 0 0 1 6 2.700l2-2V11h-6.300l2.300-2.300A5 5 0 0 0 7.300 10.500l-2.900-.8A8 8 0 0 1 12 4zM4 13h6.300L8 15.300a5 5 0 0 0 8.700-1.800l2.900.8A8 8 0 0 1 6 17.300l-2 2z", grid: "M4 4h7v7H4zm9 0h7v7h-7zM4 13h7v7H4zm9 0h7v7h-7z",
  bars: "M3 13h4v8H3zm5-6h4v14H8zm5 3h4v11h-4zm5-7h3v18h-3z", swirl: "M4 4h16v13H8V8h8v5h-4v-2h2v-1h-4v5h8V6H6v14H4z", sunset: "M8 5h8v2h3v3h2v4H3v-4h2V7h3zM3 15h18v2H3zm3 3h12v2H6z", fire: "M11 2h3v4h2v3h2v3h2v7h-2v2h-3v-5h-2v-3h-2v3H9v5H6v-2H4v-7h2V9h2v2h2V6h1z",
  wave: "M2 10h3V6h5v4h2v6h3v-4h2V8h5v3h-3v4h-2v4h-5v-4h-2V9H8v4H2z", lava: "M9 3h5v2h2v5h-2v2H9v-2H7V5h2zM5 14h5v2h1v4H9v1H5v-1H4v-4h1zm10 1h4v1h1v3h-1v1h-4v-1h-1v-3h1z", critters: "M6 5h3v2h6V5h3v2h-1v2h2v2h2v6h-2v-4h-1v4h-3v2h-2v-2h-4v2H8v-2H5v-4H4v4H2v-6h2V9h2zM8 10v2h2v-2zm6 0v2h2v-2z",
  cup: "M6 3h12v2h3v5h-2v2h-3v2h-3v4h3v3H8v-3h3v-4H8v-2H5v-2H3V5h3zM5 7v1h1V7zm13 0v1h1V7z", find: "M5 3h8v2h2v2h2v6h-2v2h1v1h2v2h2v3h-3v-2h-2v-2h-1v-1h-1v-1H5v-2H3V5h2zM6 6v6h6V6z",
  small: "M7 3h3v7H3V7h4zm7 0h3v4h4v3h-7zM3 14h7v7H7v-4H3zm11 0h7v3h-4v4h-3z",
  rise: "M11 7h2v2h2v2h2v2h2v3H5v-3h2v-2h2V9h2z",
  screen: "M3 4h18v13H3zM5 6v9h14V6zM8 19h8v2H8z",
  loud: "M3 9h4l6-5v16l-6-5H3zm12-1h2v8h-2zm3-3h2v14h-2z", mute: "M3 9h4l6-5v16l-6-5H3zm12 0h2v2h2V9h2v2h-2v2h2v2h-2v-2h-2v2h-2v-2h2v-2h-2z", play: "M6 4v16l14-8z", pause: "M6 4h4v16H6zm8 0h4v16h-4z", next: "M5 4v16l10-8zM16 4h3v16h-3z", prev: "M19 4v16L9 12zM5 4h3v16H5z", mix: "M3 6h4l8 10h2v-3l5 4.500-5 4.500v-3h-3.500L5.500 9H3zm0 10h2.500l2-2.500 2 2.500L7 19H3zM13.500 6H17V3l5 4.500L17 12V9h-2l-2 2.500-2-2.500z",
};
// Star and heart in pixels, like the name
export const bits = (rows) => rows.map((r, y) => [...r].map((c, x) => (c === "#" ? `M${x} ${y}h1v1h-1z` : "")).join("")).join("");
export const STAR = bits([".....#.....", "....###....", "....###....", "###########", ".#########.", "..#######..", "..#######..", ".####.####.", ".###...###.", ".#.......#."]);
export const HEART = bits([".##...##.", "####.####", "#########", "#########", ".#######.", "..#####..", "...###...", "....#...."]);
export const HOLLOW = bits([".##...##.", "#..#.#..#", "#...#...#", "#.......#", ".#.....#.", "..#...#..", "...#.#...", "....#...."]);
export const icon = (n) => svg("0 0 24 24", ICON[n], "i");
// The name in pixels, five by five
const FONT = { P: "1111010001111101000010000", I: "111010010010111", X: "1000101010001000101010001", E: "1111110000111101000011111", L: "1000010000100001000011111", J: "0011100010000101001001100", U: "1000110001100011000101110", K: "1000110010111001001010001" };
const FADE = ["#fff3a8", "#ffe05c", "#ffb93a", "#ff8a3d", "#ff5f5f"], DEEP = "#2a1450";
export const logo = () => {
  const row = FADE.map(() => ""); let x = 0;
  for (const c of "PIXELJUKE") { const w = FONT[c].length / 5; [...FONT[c]].forEach((b, i) => { if (b === "1") row[Math.floor(i / w)] += `M${x + (i % w)} ${Math.floor(i / w)}h1v1h-1z`; }); x += w + 1; }
  const s = svg(`-.2 -.2 ${x} 6`, "", "logo"), all = row.join(""), add = (d, fill, more = {}) => { const p = document.createElementNS(NS, "path"); for (const [k, v] of Object.entries({ d, fill, ...more })) p.setAttribute(k, v); s.append(p); };
  s.replaceChildren(); for (const o of [0.6, 0.4, 0.2, 0]) add(all, DEEP, { transform: `translate(${o} ${o})`, stroke: DEEP, "stroke-width": 0.36 }); row.forEach((d, i) => add(d, FADE[i]));
  s.setAttribute("aria-hidden", "false"); s.setAttribute("role", "img"); s.setAttribute("aria-label", "Pixeljuke"); return s;
};
// A picture for what has none: a pixel pattern that is always the same for the same name
export const pattern = (seed) => {
  let n = 2166136261; for (const c of seed) n = Math.imul(n ^ c.codePointAt(0), 16777619) >>> 0;
  const rnd = () => ((n = (Math.imul(n, 1664525) + 1013904223) >>> 0) / 2 ** 32);
  const pairs = [["#ff8a3d", "#1d1440"], ["#ffd23f", "#ff4f79"], ["#ff4f79", "#fff6df"], ["#43367a", "#ffd23f"], ["#fff6df", "#ff8a3d"], ["#4fc3b0", "#1d1440"]], [a, b] = pairs[Math.floor(rnd() * pairs.length)];
  let d = ""; for (let y = 1; y < 9; y++) for (let x = 1; x < 5; x++) if (rnd() > 0.5) d += `M${x} ${y}h1v1h-1zM${9 - x} ${y}h1v1h-1z`;
  const s = svg("0 0 10 10", d), r = document.createElementNS(NS, "rect"); r.setAttribute("width", 10); r.setAttribute("height", 10); r.setAttribute("fill", a); s.lastChild.setAttribute("fill", b); s.setAttribute("shape-rendering", "crispEdges"); s.prepend(r); return s;
};
// A drawn cover with the name on it, for an album without a picture
export const sample = (name, seed) => {
  const s = pattern(seed), text = (x, y, size, t, w) => { const e = document.createElementNS(NS, "text"); for (const [k, v] of Object.entries({ x, y, "font-size": size, "font-weight": w, fill: "#fff6df" })) e.setAttribute(k, v); e.textContent = t; return e; };
  // The end of a long name says most: "Some Music Collection Vol. 7: Reincarnation"
  const [front, end] = name.length > 30 && /[:~] |, | - /.test(name) ? [name.replace(/\s*([:~]|,| -) [^:~]*$/, ""), name.match(/([:~]|,| -) ([^:~]*)$/)?.[2] || ""] : ["", name];
  const lines = [""]; for (const word of (end || name).split(" ")) { const l = lines.at(-1); if (l && (l + " " + word).length > 13) lines.push(word); else lines[lines.length - 1] = (l + " " + word).trim(); }
  const some = lines.slice(0, 3), long = Math.max(...some.map((l) => l.length)), size = Math.min(1.15, 14 / long), top = 9.4 - (some.length - 1) * size * 1.1, bar = document.createElementNS(NS, "rect");
  for (const [k, v] of Object.entries({ x: 0, y: top - size - (front ? 1 : 0.35), width: 10, height: 10, fill: "#0b0a10", "fill-opacity": 0.86 })) bar.setAttribute(k, v);
  s.append(bar); if (front) s.append(text(0.6, top - size - 0.15, 0.52, front.length > 34 ? front.slice(0, 33) + "\u2026" : front, 500)); some.forEach((l, i) => s.append(text(0.6, top + i * size * 1.1, size, l, 700))); return s;
};
export const pic = (src, seed, name) => { const none = () => (name ? sample(name, seed) : pattern(seed)); if (!src) return none(); const i = h("img", { src, alt: "", loading: "lazy", decoding: "async" }); i.onload = () => { const r = i.naturalWidth / i.naturalHeight; if (r > 2.2) return i.replaceWith(none()); /* a drawing of the sound, not a cover */ i.classList.toggle("whole", r < 0.8 || r > 1.25); }; i.onerror = () => i.replaceWith(none()); return i; };
export const clock = (s) => { if (!isFinite(s)) return "0:00"; s = Math.floor(s); const m = Math.floor(s / 60), x = String(s % 60).padStart(2, "0"); return m > 59 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}:${x}` : `${m}:${x}`; };
export const many = (n, one, more = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : more}`;
export const mb = (n) => (n < 1048576 ? `${Math.ceil(n / 1024)} KB` : n < 10 * 2 ** 30 ? `${Math.round(n / 1048576)} MB` : `${(n / 2 ** 30).toFixed(1)} GB`);
// Fixed drawings of our own, never text from outside. data-s becomes the style, which the page rules allow only this way.
export const raw = (html) => { const t = document.createElement("template"); t.innerHTML = html; t.content.querySelectorAll("[data-s]").forEach((e) => { e.style.cssText = e.dataset.s; e.removeAttribute("data-s"); }); return t.content; };
export const calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
export const btnRow = (...list) => h("div", { class: "row" }, list.filter(Boolean).map(([t, f, plain]) => h("button", { type: "button", class: "btn" + (plain ? " plain" : ""), onclick: f }, t)));
