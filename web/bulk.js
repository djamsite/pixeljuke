// Whole folders at once: every folder with songs becomes an album. Sent again, only what is missing goes.
import { btnRow, clock, h, many, mb } from "/ui.js";

export const SONG = /\.(mp3|ogg|oga|opus|flac|m4a|aac|wav)$/i, PIC = /\.(jpe?g|png|webp)$/i;
const TOP = /^(my )?(music|songs|albums|mp3s?|downloads|soundtracks)$/i, DISC = /^(cd|dis[ck])\s*\d+(\W.*)?$/i, BEST = ["flac", "mp3", "m4a", "opus", "ogg", "oga", "aac", "wav"], stem = (f) => f.name.replace(/\.[^.]*$/, ""), rank = (f) => BEST.indexOf(f.name.split(".").pop().toLowerCase()), MB = 1048576, natural = (a, b) => a.localeCompare(b, undefined, { numeric: true });

// What was dropped. The browser forgets it after this moment, so the entries are taken out at once.
export const dropped = (data) => {
  const all = [...data.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean); if (!all.some((e) => e.isDirectory)) return null;
  const read = async (e, path, out) => {
    if (e.name.startsWith(".")) return out; if (e.isFile) { if (SONG.test(e.name) || PIC.test(e.name)) out.push([path, await new Promise((y, n) => e.file(y, n))]); else out.other = (out.other || 0) + 1; return out; }
    const r = e.createReader(); for (;;) { const some = await new Promise((y, n) => r.readEntries(y, n)); if (!some.length) return out; for (const x of some) await read(x, [...path, e.name], out); }
  };
  return (async () => { const out = []; for (const e of all) await read(e, [], out); return out; })();
};
export const chosen = (files) => { const ok = [...files].filter((f) => SONG.test(f.name) || PIC.test(f.name)), out = ok.map((f) => [f.webkitRelativePath.split("/").slice(0, -1), f]); out.other = files.length - ok.length; return out; };

export const plan = (rows) => {
  const by = new Map(); let left = rows.other || 0;
  for (const [path, f] of rows) { const k = path.join("/"); if (!by.has(k)) by.set(k, { path, songs: [], pics: [] }); if (!f.size || f.size > (PIC.test(f.name) ? 15 : 500) * MB) left++; else by.get(k)[SONG.test(f.name) ? "songs" : "pics"].push(f); }
  const albums = [];
  for (const { path, songs: all, pics: every } of by.values()) {
    const best = new Map(); for (const f of all) { const old = best.get(stem(f)); if (!old || rank(f) < rank(old)) best.set(stem(f), f); } const songs = [...best.values()]; left += all.length - songs.length; // the same song as mp3 and flac is one song
    const pics = every.filter((f) => !best.has(stem(f)) && !/_spectrogram\.\w+$/i.test(f.name)); // drawings of the sound are no cover
    if (!songs.length) { left += pics.length; continue; } songs.sort((a, b) => natural(a.name, b.name));
    const p = [...path]; let name = p.pop() || "Loose tracks"; if (DISC.test(name) && p.length) name = `${p.pop()}, ${name}`; const group = p.pop() || "";
    const cover = ["cover", "folder", "front", "album"].map((c) => pics.find((f) => f.name.toLowerCase().startsWith(c + "."))).find(Boolean) || (pics.length === 1 ? pics[0] : null);
    // An album holds 2000 songs, so a folder with more becomes more albums
    for (let i = 0; i < songs.length; i += 2000) { const part = songs.slice(i, i + 2000), no = i ? ` (${i / 2000 + 1})` : ""; albums.push({ title: name.replaceAll("_", " ") + no, group: !p.length && TOP.test(group) ? "" : group.replaceAll("_", " "), src: path.join("/") + no, files: [...(cover ? [cover] : []), ...part], count: part.length }); }
  }
  albums.sort((a, b) => natural(a.src, b.src)); const files = albums.flatMap((a) => a.files);
  return { albums, songs: albums.reduce((n, a) => n + a.count, 0), size: files.reduce((n, f) => n + f.size, 0), left };
};

// One job for the whole page. It goes on when you look at another page of Pixeljuke.
export const job = { on: false, plan: null, done: 0, sent: 0, skipped: 0, albums: 0, bad: [], now: "", stop: false, live: new Map(), t0: 0, end: "", tick: null };
const send = (ref, f, k) => new Promise((yes, no) => {
  const x = new XMLHttpRequest(), fail = (t, code) => { job.live.delete(k); no(Object.assign(Error(t), { code })); }; x.open("POST", "/api/up/file?" + new URLSearchParams({ album: ref, name: f.name })); x.setRequestHeader("X-Pixeljuke", "1"); x.setRequestHeader("Content-Type", "application/octet-stream");
  x.upload.onprogress = (e) => { job.live.set(k, e.loaded); if (job.stop) x.abort(); }; x.onabort = () => fail("Stopped.", -1); x.onerror = () => fail("the connection broke", 0);
  x.onload = () => { if (x.status === 200) { job.live.delete(k); return yes(); } let t = "something went wrong"; try { t = JSON.parse(x.responseText).error; } catch { /* keep the plain text */ } fail(t, x.status); }; x.send(f);
});
export const run = async (p, api, ready) => {
  const tick = () => job.tick?.(); // the panel that is on the page now
  Object.assign(job, { on: true, plan: p, done: 0, sent: 0, skipped: 0, albums: 0, bad: [], now: "", stop: false, t0: performance.now(), end: "" }); job.live.clear();
  const list = [...p.albums]; let row = 0, last = 0; const timer = setInterval(tick, 400), leave = (e) => e.preventDefault(); addEventListener("beforeunload", leave);
  const worker = async (k) => {
    for (let a; !job.stop && (a = list.shift());) {
      job.now = a.title; let to; try { to = await api("up/new", { title: a.title, group: a.group, src: a.src, files: a.files.slice(0, 20).map((f) => [f.name.slice(0, 255), f.size]) }); } catch (e) { job.bad.push(`${a.title}: ${e.message}`); if (++row >= 5) job.stop = "Too many problems one after another. "; continue; }
      for (const f of a.files) {
        if (job.stop) return; if (to.have[f.name.slice(0, 255)] === f.size) { job.done += f.size; job.skipped += f.size; continue; }
        for (let n = 0; ; n++) try { await send(to.id, f, k); job.done += f.size; job.sent++; row = 0; break; } catch (e) {
          if (e.code === -1) return; if (e.code === 401) { job.stop = "You are signed out. "; return; } if (/no room/.test(e.message)) { job.stop = e.message + " "; return; }
          if (e.code === 0 && n < 3) { await new Promise((r) => setTimeout(r, 2000 * (n + 1))); continue; } job.bad.push(`${f.name}: ${e.message}`); job.done += f.size; if (++row >= 5) job.stop = "Too many problems one after another. "; break;
        }
      }
      job.albums++; if (performance.now() - last > 20000) { last = performance.now(); api("music/scan", {}).catch(() => {}); }
    }
  };
  await Promise.all([0, 1, 2].map(worker)); clearInterval(timer); removeEventListener("beforeunload", leave); await api("music/scan", {}).catch(() => {});
  job.end = (job.stop ? (typeof job.stop === "string" ? job.stop : "Stopped. ") + "Choose the same folder again later, and only the rest is sent. " : "Done. ") + `${many(job.sent, "file")} sent` + (job.skipped ? `, ${mb(job.skipped)} was here already.` : ".") + (job.bad.length ? ` ${many(job.bad.length, "problem")}. First: ${job.bad[0]}` : ""); job.on = false; tick(); ready();
};

// The panel: what is in the folder, then how far it is
export const panel = (api, ready, again) => {
  const box = h("div", { class: "bulk", role: "region", "aria-label": "Folders" }); let p = null, going = null;
  const draw = () => {
    if (job.on) {
      const got = job.done + [...job.live.values()].reduce((a, b) => a + b, 0), s = (performance.now() - job.t0) / 1000, speed = (got - job.skipped) / s, rest = speed > 0 && s > 5 ? (job.plan.size - got) / speed : 0;
      if (!going) { const i = h("i"), word = h("span", { class: "soft" }), now = h("p", {}), row = btnRow(["Stop", () => { job.stop = true; draw(); }, true]); going = { i, word, now, key: row.firstChild }; box.replaceChildren(h("h2", {}, "Sending your music"), h("div", { class: "meter" }, h("div", { class: "bar" }, i), word), now, h("p", { class: "soft" }, "You can use the other pages. Keep this browser tab open."), row); }
      going.i.style.width = Math.min(100, (got / job.plan.size) * 100) + "%"; going.now.textContent = job.now; going.key.disabled = !!job.stop; going.key.textContent = job.stop ? "Stopping" : "Stop"; going.word.textContent = `${mb(got)} of ${mb(job.plan.size)}, album ${Math.min(job.albums + 1, job.plan.albums.length)} of ${job.plan.albums.length}` + (rest ? `, about ${clock(rest)} left` : ""); return;
    }
    going = null;
    if (job.end) return box.replaceChildren(h("h2", {}, "Sending your music"), h("p", { role: "status" }, job.end), btnRow(["See the albums", () => { job.end = ""; ready(true); }], ["Send another folder", () => { job.end = ""; again(); }, true]));
    if (!p) return box.replaceChildren();
    const most = 60, rows = p.albums.slice(0, most).map((a) => h("li", {}, h("b", {}, a.title), h("span", { class: "soft" }, [a.group, many(a.count, "song")].filter(Boolean).join(", "))));
    box.replaceChildren(h("h2", {}, p.songs ? `${many(p.albums.length, "album")}, ${many(p.songs, "song")}, ${mb(p.size)}` : "No songs in this folder"), p.left ? h("p", { class: "soft" }, `${many(p.left, "file")} left out: not music, empty, too big, or the same song in another kind of file.`) : "", p.songs ? h("ul", { class: "finds" }, rows, p.albums.length > most && h("li", { class: "soft" }, `and ${p.albums.length - most} more`)) : "",
      btnRow(p.songs && ["Send all", () => { run(p, api, ready); draw(); }], ["Choose another folder", again, true]));
  };
  job.tick = draw; draw(); return { box, get busy() { return job.on || !!job.end; }, async take(rows) { p = null; box.replaceChildren(h("p", {}, "Reading the folder.")); try { p = plan(await rows); } catch { box.replaceChildren(h("p", { class: "bad" }, "This folder could not be read.")); return; } draw(); } };
};
