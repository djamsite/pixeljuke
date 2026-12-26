"""Free music from the Internet Archive: only albums under CC0, CC BY or CC BY-SA, always with their credits."""

import json
import pathlib
import queue
import re
import shutil
import threading
import urllib.parse

from .config import AGENT  # noqa: F401 - sent by net.fetch
from .net import NetError, fetch, fetch_json

SITE = "https://archive.org"
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,120}")
LICENCE = re.compile(r"https?://(?:www\.)?creativecommons\.org/(?:licenses/(by|by-sa)/(\d\.\d)|publicdomain/(zero)/1\.0)(?:/|$)")
MOST_ALBUM, MOST_ALL, MOST_TRACKS = 600 << 20, 10 << 30, 150


def allowed(url):
    p = urllib.parse.urlsplit(url)
    host = p.hostname or ""
    return p.scheme == "https" and p.port in (None, 443) and (host == "archive.org" or host.endswith(".archive.org"))


def licence(url):
    m = LICENCE.match(url or "") if isinstance(url, str) else None
    if not m:
        return None
    if m[3]:
        return {"name": "CC0 1.0", "url": "https://creativecommons.org/publicdomain/zero/1.0/"}
    # Rebuilt by us, so a strange tail in the original never becomes a link.
    return {"name": f"CC {m[1].upper()} {m[2]}", "url": f"https://creativecommons.org/licenses/{m[1]}/{m[2]}/"}


def text(value, most=200):
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value[:4])
    return re.sub(r"\s+", " ", str(value or "")).strip()[:most]


def _size(f):
    try:
        return max(0, int(f.get("size", 0)))
    except (TypeError, ValueError):
        return 0


class FreeMusic:
    def __init__(self, folder: pathlib.Path, library):
        self.folder, self.library = folder, library
        self.lock = threading.Lock()
        self.jobs, self.todo = {}, queue.Queue(maxsize=20)

    def search(self, words, page=1):
        words = re.findall(r"\w+", words.lower())[:6] or ["chiptune"]
        q = ("mediatype:audio AND collection:netlabels AND (" + " AND ".join(words) + ") AND (licenseurl:*licenses\\/by\\/* OR "
             "licenseurl:*licenses\\/by-sa\\/* OR licenseurl:*publicdomain\\/zero*)")
        args = [("q", q), *(("fl[]", f) for f in ("identifier", "title", "creator", "licenseurl", "year", "item_size")),
                ("sort[]", "downloads desc"), ("rows", "24"), ("page", str(max(1, min(page, 50)))), ("output", "json")]
        answer = fetch_json(f"{SITE}/advancedsearch.php?" + urllib.parse.urlencode(args), allowed).get("response") or {}
        have = self.have()
        out = []
        for d in answer.get("docs", []):
            lic = licence(d.get("licenseurl"))
            if lic and IDENT.fullmatch(d.get("identifier", "")):
                out.append({"id": d["identifier"], "title": text(d.get("title")) or d["identifier"], "creator": text(d.get("creator")) or "Unknown artist",
                            "year": text(d.get("year"), 4), "licence": lic, "size": _size({"size": d.get("item_size")}), "have": d["identifier"] in have})
        return {"total": answer.get("numFound", 0), "items": out}

    def have(self):
        return {p.name for p in self.folder.iterdir() if p.is_dir() and not p.name.startswith(".")} if self.folder.is_dir() else set()

    def status(self):
        with self.lock:
            return [dict(j) for j in self.jobs.values()]

    def _set(self, ident, **changes):
        with self.lock:
            self.jobs[ident] = {**self.jobs.get(ident, {"id": ident}), **changes}

    def get(self, ident):
        if not isinstance(ident, str) or not IDENT.fullmatch(ident):
            raise NetError("That is not an album.")
        with self.lock:
            if self.jobs.get(ident, {}).get("state") in ("waiting", "loading"):
                return
            try:
                self.todo.put_nowait(ident)
            except queue.Full:
                raise NetError("Too many downloads are waiting.") from None
            self.jobs[ident] = {"id": ident, "state": "waiting", "done": 0, "size": 0}

    def remove(self, ident):
        if isinstance(ident, str) and IDENT.fullmatch(ident) and ident in self.have():
            shutil.rmtree(self.folder / ident)
            with self.lock:
                self.jobs.pop(ident, None)
            self.library.scan()
            return True
        return False

    def loop(self):
        if self.folder.is_dir():
            for p in self.folder.glob(".part-*"):  # left by a stop in the middle
                shutil.rmtree(p, ignore_errors=True)
        while True:
            ident = self.todo.get()
            try:
                self._download(ident)
                self.library.scan()
                self._set(ident, state="done")
            except NetError as e:
                self._set(ident, state="failed", why=str(e))
            except Exception as e:  # noqa: BLE001 - the queue must go on
                print(f"Free music {ident}: {type(e).__name__}: {e}", flush=True)
                self._set(ident, state="failed", why="Could not save the album.")

    def _download(self, ident):
        if ident in self.have():
            return
        info = fetch_json(f"{SITE}/metadata/{ident}", allowed)
        meta = info.get("metadata") or {}
        lic = licence(meta.get("licenseurl"))
        if not lic:
            raise NetError("This album has no licence that allows sharing.")
        files = [f for f in info.get("files", []) if isinstance(f.get("name"), str) and f.get("private") != "true"]
        for ext in (".mp3", ".ogg", ".flac"):
            songs = [f for f in files if f["name"].lower().endswith(ext) and not re.search(r"_(64kb|sample)\.mp3$", f["name"].lower())]
            if songs:
                break
        if not songs:
            raise NetError("There is nothing to play in it.")
        songs = songs[:MOST_TRACKS]
        size = sum(map(_size, songs))
        used = sum(p.stat().st_size for p in self.folder.rglob("*") if p.is_file()) if self.folder.is_dir() else 0
        if size > MOST_ALBUM or used + size > MOST_ALL:
            raise NetError("It is too big.")
        self.folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.folder).free < size + (500 << 20):
            raise NetError("The disk is almost full.")
        self._set(ident, state="loading", size=size, title=text(meta.get("title")) or ident)
        part = self.folder / f".part-{ident}"
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir()
        try:
            done, names = 0, []
            for n, f in enumerate(songs, 1):
                done = self._file(ident, f, part / f"{n:03d}{ext}", done)
                names.append(text(f.get("title")) or re.sub(r"^\d{1,3}[\s._-]+", "", pathlib.PurePosixPath(f["name"]).stem).replace("_", " "))
            pics = [f for f in files if f["name"].lower().endswith((".jpg", ".jpeg", ".png")) and "thumb" not in f["name"].lower() and 0 < _size(f) < 6 << 20]
            pics.sort(key=lambda f: (not re.search("cover|front|folder", f["name"].lower()), "spectrogram" in f["name"].lower()))
            if pics and "spectrogram" not in pics[0]["name"].lower():
                try:
                    self._file(ident, pics[0], part / ("cover" + pathlib.PurePosixPath(pics[0]["name"]).suffix.lower()), done)
                except NetError:
                    pass  # music without a picture is fine
            (part / "credits.json").write_text(json.dumps({"title": text(meta.get("title")) or ident, "creator": text(meta.get("creator")) or "Unknown artist",
                                               "licence": lic, "source": f"{SITE}/details/{ident}", "tracks": names}, ensure_ascii=False), encoding="utf-8")
            part.rename(self.folder / ident)
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise

    def _file(self, ident, f, path, done):
        most = _size(f) + (1 << 20)
        got = 0
        try:
            with fetch(f"{SITE}/download/{ident}/{urllib.parse.quote(f['name'])}", allowed, timeout=60) as r, open(path, "wb") as out:
                while chunk := r.read(1 << 18):
                    got += len(chunk)
                    if got > most:
                        raise NetError("A file is bigger than announced.")
                    out.write(chunk)
                    self._set(ident, done=done + got)
        except OSError:
            raise NetError("The download stopped.") from None
        if _size(f) and got < _size(f):
            raise NetError("The download stopped.")
        return done + got
