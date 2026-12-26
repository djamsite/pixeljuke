// Moving pictures for the music, drawn in big pixels.
export const MODES = [["bars", "Bars"], ["swirl", "Swirl"], ["sunset", "Sunset"], ["fire", "Fire"], ["wave", "Wave"], ["lava", "Lava"], ["critters", "Critters"]];
const DARK = "#0a070e", NIGHT = "#15101f", ROOM = "#43367a", CREAM = "#fff6df";
let SUN, ORANGE, PINK, TEAL, WARM, tint = 0;
// The theme brings its own colours: from quiet to loud, and one for contrast
export const colours = (c) => { [SUN, ORANGE, PINK, TEAL] = c; WARM = [PINK, ORANGE, SUN, CREAM, TEAL]; tint++; };
colours(["#ffb03a", "#ff8a3d", "#ff4f79", "#4fc3b0"]);
const BANDS = 48, rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const ramp = (stops, n) => Array.from({ length: n }, (_, i) => { const p = (i / (n - 1)) * (stops.length - 1), k = Math.min(stops.length - 2, Math.floor(p)), a = rgb(stops[k]), b = rgb(stops[k + 1]); return a.map((x, j) => Math.round(x + (b[j] - x) * (p - k))); });

// Listens to a copy of the sound. The player itself keeps playing as before, also with the screen off.
export class Sound {
  constructor(audio) {
    this.audio = audio; this.f = new Float32Array(BANDS); this.w = new Float32Array(256); this.bass = 0; this.real = false; this.top = 0.35; this.quiet = 0;
    audio.addEventListener("playing", () => this.listen()); audio.addEventListener("emptied", () => this.drop());
    document.addEventListener("visibilitychange", () => { if (this.ctx) document.hidden ? this.ctx.suspend() : this.ctx.resume(); });
  }
  static can = "captureStream" in HTMLMediaElement.prototype && "AudioContext" in window;
  drop() { this.node?.disconnect(); this.node = null; this.real = false; this.quiet = 0; }
  listen() {
    if (!Sound.can || this.node) return;
    try {
      const s = this.audio.captureStream(); if (!s.getAudioTracks().length) return;
      this.ctx ??= new AudioContext(); if (!document.hidden) this.ctx.resume();
      if (!this.an) { this.an = this.ctx.createAnalyser(); this.an.fftSize = 2048; this.an.smoothingTimeConstant = 0.72; this.fb = new Uint8Array(1024); this.wb = new Uint8Array(2048); }
      this.node = this.ctx.createMediaStreamSource(s); this.node.connect(this.an); this.real = true; this.quiet = 0;
    } catch { this.drop(); } // a station that does not let pages hear it
  }
  read(t) {
    const on = !this.audio.paused && this.audio.readyState > 2, f = this.f, w = this.w; let peak = 0;
    if (on && this.real) {
      this.an.getByteFrequencyData(this.fb); this.an.getByteTimeDomainData(this.wb);
      const hz = this.ctx.sampleRate / 2048; let from = 40;
      for (let i = 0; i < BANDS; i++) { const to = 40 * 300 ** ((i + 1) / BANDS), a = Math.floor(from / hz), b = Math.max(a + 1, Math.ceil(to / hz)); let m = 0; for (let k = a; k < b && k < 1024; k++) m = Math.max(m, this.fb[k]); from = to; f[i] = (m / 255) ** 2.4; peak = Math.max(peak, f[i]); }
      // Quiet music fills the screen as well as loud music does
      this.top = Math.max(0.05, peak, this.top * 0.997); for (let i = 0; i < BANDS; i++) f[i] = Math.min(1, (f[i] / this.top) * (0.8 + i / 150));
      let z = 0; while (z < 1000 && !(this.wb[z] < 128 && this.wb[z + 1] >= 128)) z++; if (z === 1000) z = 0; let loud = 0.08; for (let i = 0; i < 256; i++) { w[i] = (this.wb[z + i * 4] - 128) / 128; loud = Math.max(loud, Math.abs(w[i])); } for (let i = 0; i < 256; i++) w[i] /= loud;
    } else if (on) {
      const beat = Math.max(0, Math.sin(t * 6.6)) ** 6;
      for (let i = 0; i < BANDS; i++) f[i] = Math.max(0, Math.min(1, 0.36 + 0.2 * Math.sin(t * 1.7 + i * 0.4) + 0.16 * Math.sin(t * 3.9 - i * 0.9) + 0.14 * Math.sin(t * 7.3 + i * i) + beat * Math.max(0, 0.45 - i / 30)));
      for (let i = 0; i < 256; i++) w[i] = 0.55 * Math.sin(i * 0.074 + t * 3) + 0.3 * Math.sin(i * 0.19 - t * 5) * Math.sin(t);
    } else { for (let i = 0; i < BANDS; i++) f[i] *= 0.86; for (let i = 0; i < 256; i++) w[i] *= 0.86; }
    let b = 0; for (let i = 0; i < 10; i++) b += f[i] / 10; this.bass += (b - this.bass) * 0.3; this.on = on; return this;
  }
}

const sprite = (n) => { const c = document.createElement("canvas"); c.width = c.height = 9; const x = c.getContext("2d"), r = () => ((n = (Math.imul(n, 1664525) + 1013904223) >>> 0) / 2 ** 32); r(); x.fillStyle = WARM[Math.floor(r() * 5)]; for (let j = 1; j < 8; j++) for (let i = 0; i < 5; i++) if (r() > 0.42) { x.fillRect(i, j, 1, 1); x.fillRect(8 - i, j, 1, 1); } x.clearRect(2, 3, 1, 1); x.clearRect(6, 3, 1, 1); return c; };
const DRAW = {
  bars(x, W, H, s, m, t, small) {
    x.fillStyle = small ? NIGHT : DARK; x.fillRect(0, 0, W, H); const bw = small ? 5 : Math.max(5, Math.floor(W / 44)), n = Math.floor(W / bw), seg = small ? 3 : 5, base = small ? H : Math.floor(H * 0.74), rows = Math.floor(base / seg); m.p ??= []; const left = Math.floor((W - n * bw + 1) / 2);
    for (let i = 0; i < n; i++) {
      const at = (i / n) * (BANDS - 1), k = Math.floor(at), v = s.f[k] + (s.f[Math.min(BANDS - 1, k + 1)] - s.f[k]) * (at - k), h = Math.round(v * (rows - 1)); m.p[i] = Math.max(h, (m.p[i] ?? 0) - (small ? 0.12 : 0.22));
      for (let r = 0; r < h; r++) { const q = r / rows; x.fillStyle = q > 0.72 ? PINK : q > 0.42 ? ORANGE : SUN; x.fillRect(left + i * bw, base - (r + 1) * seg, bw - 1, seg - 1); if (!small && r * 3 < H - base) { x.globalAlpha = 0.22; x.fillRect(left + i * bw, base + 3 + r * 3, bw - 1, 2); x.globalAlpha = 1; } }
      x.fillStyle = small && !m.p[i] ? ROOM : CREAM; x.fillRect(left + i * bw, base - Math.floor(m.p[i] + 1) * seg, bw - 1, small ? 1 : 2);
    }
  },
  // The last picture, turned and a bit bigger, with a new ring on top
  swirl(x, W, H, s, m, t) {
    m.b ??= document.createElement("canvas"); if (m.b.width !== W || m.b.height !== H) { m.b.width = W; m.b.height = H; } const b = m.b.getContext("2d"); b.clearRect(0, 0, W, H); b.drawImage(x.canvas, 0, 0);
    x.fillStyle = DARK; x.fillRect(0, 0, W, H); x.save(); x.translate(W / 2, H / 2); x.rotate(Math.sin(t * 0.21) * 0.035); const z = 1.022 + s.bass * 0.03; x.scale(z, z); x.globalAlpha = 0.955; x.drawImage(m.b, -W / 2, -H / 2); x.restore();
    const ring = (r, turn, c, a) => { x.strokeStyle = c; x.lineWidth = 2; x.beginPath(); for (let i = 0; i <= 128; i++) { const v = s.w[(i < 64 ? i : 128 - i) * 3], q = (i / 128) * Math.PI * 2 + turn, d = r * (1 + v * a); x.lineTo(W / 2 + Math.cos(q) * d, H / 2 + Math.sin(q) * d); } x.stroke(); };
    const k = Math.floor(t / 1.6); if (!s.on) return; ring(H * (0.13 + s.bass * 0.16), t * 0.6, WARM[k % 5], 0.45); ring(H * (0.05 + s.bass * 0.07), -t, WARM[(k + 2) % 5], 0.8);
    for (let i = 0; i < 6; i++) { const q = t * 0.9 + (i * Math.PI) / 3, d = H * (0.2 + s.f[i * 7] * 0.24); x.fillStyle = WARM[(k + i) % 5]; x.fillRect(W / 2 + Math.cos(q) * d - 1, H / 2 + Math.sin(q) * d - 1, 3, 3); }
  },
  sunset(x, W, H, s, m, t) {
    const y = Math.floor(H * 0.6), cx = Math.floor(W / 2); x.fillStyle = DARK; x.fillRect(0, 0, W, H); m.s ??= Array.from({ length: 70 }, () => [Math.random(), Math.random(), Math.floor(Math.random() * BANDS)]);
    for (const [a, b, k] of m.s) { x.fillStyle = s.f[k] > 0.55 ? CREAM : ROOM; x.fillRect(Math.floor(a * W), Math.floor(b * y), 1, 1); }
    const r = Math.floor(H * (0.3 + s.bass * 0.07)), sy = y - Math.floor(H * 0.1); for (let i = -r; i < r && sy + i < y; i++) { const q = (i + r) / (2 * r); if (q > 0.45 && (i + 1000) % 7 < (q - 0.45) * 8) continue; const h = Math.floor(Math.sqrt(r * r - i * i)); x.fillStyle = q < 0.3 ? SUN : q < 0.55 ? ORANGE : PINK; x.fillRect(cx - h, sy + i, h * 2, 1); }
    const n = 32, w = W / n; for (let i = 0; i < n; i++) { const k = Math.floor(Math.abs(i - (n - 1) / 2)), h = Math.floor(s.f[Math.min(BANDS - 1, k * 3)] * H * 0.3 * (0.35 + k / 18)); x.fillStyle = NIGHT; x.fillRect(Math.floor(i * w), y - h, Math.ceil(w), h); x.fillStyle = TEAL; x.fillRect(Math.floor(i * w), y - h, Math.ceil(w), 1); }
    x.fillStyle = NIGHT; x.fillRect(0, y, W, H - y); x.fillStyle = PINK; x.fillRect(0, y, W, 1); m.g = ((m.g ?? 0) + (s.on ? 0.012 + s.bass * 0.05 : 0)) % 1;
    for (let i = 0; i < 9; i++) { const q = ((i + m.g) / 9) ** 2.6; x.fillRect(0, y + Math.floor(q * (H - y)), W, 1); } x.strokeStyle = PINK; x.lineWidth = 1; x.beginPath(); for (let i = -14; i <= 14; i++) { x.moveTo(cx + i * W * 0.035, y); x.lineTo(cx + i * W * 0.22, H); } x.stroke();
  },
  pixels(x, W, H, m, w, h, paint) { if (!m.c || m.c.width !== w || m.c.height !== h) { m.c = document.createElement("canvas"); m.c.width = w; m.c.height = h; m.x = m.c.getContext("2d"); m.i = m.x.createImageData(w, h); m.i.data.fill(255); m.h = null; } paint(m.i.data); m.x.putImageData(m.i, 0, 0); x.imageSmoothingEnabled = false; x.drawImage(m.c, 0, 0, W, H); },
  fire(x, W, H, s, m) {
    const w = Math.ceil(W / 2), h = Math.ceil(H / 2); m.r ??= ramp([DARK, "#3a1250", "#a3245f", PINK, ORANGE, SUN, CREAM], 256);
    this.pixels(x, W, H, m, w, h, (d) => {
      m.h ??= new Float32Array(w * (h + 2)); const a = m.h;
      for (let i = 0; i < w; i++) { const v = s.f[Math.floor((Math.abs(i - w / 2) / (w / 2)) * (BANDS - 8))]; a[(h + 1) * w + i] = a[h * w + i] = v * 330 * (0.55 + Math.random() * 0.45); }
      for (let y = 0; y < h; y++) for (let i = 0; i < w; i++) { const b = (y + 1) * w, v = (a[b + Math.max(0, i - 1)] + a[b + i] * 2 + a[b + Math.min(w - 1, i + 1)] + a[b + w + i]) / 5 - 1.5 - Math.random() * 1.8, k = y * w + i; a[k] = Math.max(0, v); const c = m.r[Math.min(255, Math.floor(a[k]))]; d[k * 4] = c[0]; d[k * 4 + 1] = c[1]; d[k * 4 + 2] = c[2]; }
    });
  },
  wave(x, W, H, s, m, t) {
    x.globalAlpha = 0.16; x.fillStyle = DARK; x.fillRect(0, 0, W, H); x.globalAlpha = 1; if (!s.on) return;
    [[ROOM, 0.42, 40], [PINK, 0.34, 20], [SUN, 0.26, 0]].forEach(([c, a, o], n) => { x.strokeStyle = c; x.lineWidth = 2; x.beginPath(); for (let i = 0; i < 200; i++) x.lineTo((i / 199) * W, H / 2 + s.w[i + o] * H * a * (0.5 + s.bass) + Math.sin(t * 0.8 + n * 2 + i / 40) * H * 0.07); x.stroke(); });
  },
  lava(x, W, H, s, m) {
    const w = Math.ceil(W / 3), h = Math.ceil(H / 3); m.r ??= ramp([DARK, NIGHT, "#5b2a86", PINK, ORANGE, SUN, ORANGE, PINK, "#5b2a86", DARK], 20); m.t = (m.t ?? 0) + (s.on ? 0.012 + s.bass * 0.05 : 0.002); const t = m.t, z = 1 + s.bass * 0.5;
    this.pixels(x, W, H, m, w, h, (d) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) { const a = (i - w / 2) / 14 / z, b = (j - h / 2) / 14 / z, v = Math.sin(a + t * 1.7) + Math.sin(b * 1.4 - t) + Math.sin(a * 0.7 + b + t * 0.8) + Math.sin(Math.hypot(a + Math.sin(t * 0.5) * 2, b + Math.cos(t * 0.4) * 1.5) * 1.6 - t * 2), c = m.r[Math.min(19, Math.max(0, Math.floor(((v + 4) / 8) * 20)))], k = (j * w + i) * 4; d[k] = c[0]; d[k + 1] = c[1]; d[k + 2] = c[2]; } });
  },
  critters(x, W, H, s, m, t) {
    x.fillStyle = DARK; x.fillRect(0, 0, W, H); x.imageSmoothingEnabled = false; const z = Math.max(2, Math.floor(H / 62)), size = 9 * z, gap = size + 4 * z, n = Math.floor((W - 4) / gap), left = Math.floor((W - n * gap + 4 * z) / 2); m.c ??= Array.from({ length: 90 }, (_, i) => sprite(i * 977 + 5));
    for (let r = 0; r < 3; r++) for (let i = 0; i < n; i++) { const v = s.f[Math.min(BANDS - 1, Math.floor((i / n) * 30) + r * 6)], floor = Math.floor(H * (0.36 + r * 0.29)), up = Math.floor(v * H * 0.15), flat = v > 0.6 ? z : 0; x.drawImage(m.c[(r * n + i) % 90], left + i * gap, floor - size - up + flat, size, size - flat); x.fillStyle = up > 3 ? PINK : ROOM; x.fillRect(left + i * gap + z, floor + 2, size - 2 * z, z); }
  },
};

// Draws on canvas while there is sound, and rests when there is none
export const show = (canvas, sound, { small = false, mode = () => "bars" } = {}) => {
  const x = canvas.getContext("2d"); let m = {}, was = "", tone = 0, last = 0, idle = 0, id = 0;
  const frame = (ms) => {
    id = 0; if (!canvas.isConnected) return; if (ms - last < 24) return void (id = requestAnimationFrame(frame)); last = ms;
    const box = canvas.getBoundingClientRect(); if (!box.width || !box.height) return; const H = small ? Math.round(box.height / 2) : 180, W = small ? Math.round(box.width / 2) : Math.min(480, Math.round((180 * box.width) / box.height));
    const now = mode(); if (canvas.width !== W || canvas.height !== H || now !== was || tone !== tint) { if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; } m = {}; was = now; tone = tint; x.fillStyle = DARK; x.fillRect(0, 0, W, H); }
    DRAW[now](x, W, H, sound.read(ms / 1000), m, ms / 1000, small); idle = sound.on ? 0 : idle + 1; if (idle < 90) id = requestAnimationFrame(frame);
  };
  return { wake() { idle = 0; if (!id) id = requestAnimationFrame(frame); } };
};
