"""Albums are folders. Files are only reachable by an id we made, never by a path from outside."""

import hashlib
import json
import os
import random
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from . import tags

AUDIO = {".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".flac": "audio/flac",
         ".m4a": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav"}
IMAGE = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
COVERS = ("cover", "folder", "front", "album")
DISC = re.compile(r"(?i)(cd|dis[ck])\s*\d+(\W.*)?")
BEST = (".flac", ".mp3", ".m4a", ".opus", ".ogg", ".oga", ".aac", ".wav")  # when a song is there in more kinds


def once(songs):
    """The same song as mp3 and as flac is one song."""
    best = {}
    for n in songs:
        stem, ext = os.path.splitext(n)
        if stem not in best or BEST.index(ext.lower()) < BEST.index(os.path.splitext(best[stem])[1].lower()):
            best[stem] = n
    return list(best.values())


def cover(names, songs):
    """The picture of the album, and if its name says so. Drawings of the sound, named after a song, are not it."""
    stems = {os.path.splitext(n)[0].lower() for n in songs}
    pics = {n: os.path.splitext(n)[0].lower() for n in sorted(names, key=natural) if os.path.splitext(n)[1].lower() in IMAGE}
    pics = {n: s for n, s in pics.items() if not s.endswith("_spectrogram") and s not in stems}
    for c in COVERS:
        for n, s in pics.items():
            if s == c:
                return n, True
    for c in COVERS[:3]:
        for n, s in pics.items():
            if re.search(rf"(?<![a-z]){c}(?![a-z])", s):
                return n, True
    # Then the first scan that is not the back or the disc. A small preview is the last choice.
    some = [n for n, s in pics.items() if not re.search(r"(?<![a-z])(back|discs?|cds?|inlay|inside|booklet|book|obi|tray|spine|matrix)(?![a-z])", s)] or list(pics)
    return next((n for n in some if not pics[n].endswith("_thumb")), some[0] if some else None), False


GENERIC = {"extra", "extras", "bonus", "soundtrack", "soundtracks", "ost", "music", "songs", "sounds", "audio", "flac", "mp3", "wav", "tracks"}
SMALL = {"a", "an", "and", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"}


def plain(name):
    return name.strip(" _-.").casefold() in GENERIC


def slug(name):
    n = len(re.findall(r"[-_.]", name))
    return " " not in name.strip() and (n > 1 or "_" in name or n == 1 and name == name.lower())


def tidy(name):
    """A folder name as people would write it: some-game-ost is Some Game OST."""
    code = slug(name)
    text = re.sub(r"\s+", " ", re.sub(r"[-_.]" if code else "_", " ", name)).strip()
    if " " not in text:  # SomeGameOST, somegameoriginalsoundtrack
        text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
        text = re.sub(r"(?i)(?<=\w\w)(original)?(soundtrack)$", lambda m: (" Original" if m[1] else "") + " Soundtrack", text)
        text = text[:1].upper() + text[1:] if len(text) > 12 else text
    if code and text == text.lower():
        text = " ".join("OST" if w == "ost" else w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(text.split(" ")))
    return (text or name).encode("utf-8", "replace").decode()


def common(values, share=0.6):
    """What most of them say, or nothing."""
    values = list(values)
    top = Counter(v for v in values if v).most_common(1)
    return top[0][0] if top and top[0][1] >= share * len(values) else ""


def words(name):
    return re.findall(r"\w+", name.casefold())


def shared(names):
    """The words that all these names start with."""
    parts, n = [name.split() for name in names], 0
    while all(len(p) > n and words(p[n]) == words(parts[0][n]) for p in parts):
        n += 1
    while n and not re.search(r"\w", parts[0][n - 1]) or n and words(parts[0][n - 1]) in (["vol"], ["volume"], ["disc"], ["original"]):
        n -= 1
    return " ".join(parts[0][:n]).rstrip(" -:,(") if n > 1 else ""


def order(name):
    return natural(re.sub(r"(?i)^(the|an?)\s+(?=\S)", "", name))


def _id(*parts):
    return hashlib.sha256("\0".join(parts).encode("utf-8", "surrogatepass")).hexdigest()[:20]


def natural(text):
    return [(0, int(p), "") if p.isdecimal() else (1, 0, p.casefold()) for p in re.split(r"(\d+)", text) if p]


def title(name):
    text = re.sub(r"\s+", " ", os.path.splitext(name)[0].replace("_", " ")).strip()
    short = re.sub(r"^(?:\d{1,2}[-.]\d{2,3}|\d{1,3})(?:\s*[-.)]\s*|\s+)(?=\S)", "", text)
    return (short or text).encode("utf-8", "replace").decode()


def _walk(root):
    """Every folder with its files. Asks the disk as little as possible: on a NAS each question takes time."""
    todo = [root]
    while todo:
        folder, names = todo.pop(), []
        try:
            with os.scandir(folder) as rows:
                for e in rows:
                    if e.name.startswith("."):
                        continue
                    if e.is_symlink():
                        # A link that leads out of the music folder is not music we were given.
                        if e.is_file() and os.path.realpath(e.path).startswith(root + os.sep):
                            names.append(e.name)
                    elif e.is_dir(follow_symlinks=False):
                        if not e.is_junction():
                            todo.append(e.path)
                    else:
                        names.append(e.name)
        except OSError:
            continue  # a folder we may not read does not hide the others
        yield folder, names


class Library:
    def __init__(self, notes=None, **roots):
        self.roots = tuple(roots.items())  # own: the music folder, free: from the Archive, up: sent in
        self.lock = threading.Lock()
        self.scanning = threading.Lock()
        self.wake = threading.Event()
        self.albums, self.files, self.ready = [], {}, False
        self.rows, self.deep, self.step, self.synced = [], False, None, 0
        self.notes = notes  # the file that remembers what the songs say, so each is read once
        try:
            self.tags = json.loads(notes.read_text(encoding="utf-8")) if notes else {}
        except (OSError, ValueError):
            self.tags = {}

    def scan(self, deep=False):
        """Look which songs are there. What new ones say about themselves is read after it, by learn()."""
        with self.scanning:
            rows = [(kind, os.path.realpath(root), folder, names) for kind, root in self.roots if root.is_dir() for folder, names in _walk(os.path.realpath(root))]
            self.rows, self.synced = rows, int(time.time())
            self.deep = self.deep or deep
            self._build()
            new = sum(f[0] not in self.tags for f in self._songs())
            if new or self.deep:
                self.step = (0, len(self._songs()) if self.deep else new)
                self.wake.set()

    def _songs(self):
        with self.lock:
            return [(i, f[0]) for i, f in self.files.items() if f[1].startswith("audio/")]

    def learn(self):
        """Read what the songs say. With deep also the ones that were changed since. A scan may run beside it."""
        deep, self.deep = self.deep, False
        seen, todo = Counter(), []
        for i, p in self._songs():
            if deep or i not in self.tags:
                seen[os.path.dirname(p)] += 1
                todo.append((seen[os.path.dirname(p)], i, p))
        todo = [x[1:] for x in sorted(todo, key=lambda x: x[0])]  # one of each album first, so the names are there soon
        done, last, changed = 0, time.monotonic(), 0
        self.step = (0, len(todo)) if todo else None

        def one(job):
            i, path = job
            try:
                st = os.stat(path)
            except OSError:
                return i, None
            stamp, old = [int(st.st_mtime), st.st_size], self.tags.get(i)
            return i, old if old and old.get("at") == stamp else {**tags.read(path), "at": stamp}

        with ThreadPoolExecutor(8) as pool:
            for i, got in pool.map(one, todo):
                if got is not None and got is not self.tags.get(i):
                    self.tags[i] = got
                    changed += 1
                done += 1
                self.step = (done, len(todo))
                if changed and time.monotonic() - last > 4:
                    with self.scanning:
                        self._build()
                    last = time.monotonic()
        if changed:
            with self.scanning:
                self._build()
            self._save()
        self.step = None

    def _save(self):
        if not self.notes:
            return
        here = {i for i, _ in self._songs()}
        if len(here) > len(self.tags) / 2:  # fewer: the disk may be away for a moment, so forget nothing
            self.tags = {i: t for i, t in self.tags.items() if i in here}
        part = self.notes.with_suffix(".part")
        try:
            self.notes.parent.mkdir(parents=True, exist_ok=True)
            part.write_text(json.dumps(self.tags, ensure_ascii=False), encoding="utf-8")
            os.replace(part, self.notes)
        except OSError as e:
            print(f"Names of songs could not be kept: {e.strerror}", flush=True)

    def _build(self):
        albums, files, boxes, pics = [], {}, {}, {}
        for kind, root, folder, names in self.rows:
            songs = sorted((n for n in names if os.path.splitext(n)[1].lower() in AUDIO), key=natural)
            pic, sure = cover(names, songs)
            above = pics.get(os.path.dirname(folder), (None, False)) if folder != root else (None, False)
            pic = (os.path.join(folder, pic), sure) if pic else (None, False)
            if folder != root:
                pics[folder] = pic if pic[1] or (pic[0] and not above[1]) else above  # a box with a folder for each disc
            if not songs:
                continue
            rel = os.path.relpath(folder, root).replace(os.sep, "/")
            way, disc = rel.split("/"), None
            if kind == "own":
                songs = once(songs)
                # The discs of one box are one album
                if len(way) > 1 and DISC.fullmatch(way[-1]):
                    disc = way.pop()
            boxes.setdefault((kind, "/".join(way)), []).append((disc, rel, folder, songs, pic, above))
        for (kind, rel), parts in boxes.items():
            a = self._album(kind, rel, sorted(parts, key=lambda p: natural(p[0] or "")), files)
            if a:
                albums.append(a)
        self._name([a for a in albums if a["kind"] == "own"])
        for a in albums:
            a.pop("said", None)
        albums.sort(key=lambda a: order(a["name"]))
        with self.lock:
            self.albums, self.files, self.ready = albums, files, True

    def _album(self, kind, rel, parts, files):
        aid, tracks, said, inside, loose = _id(kind, rel), [], [], None, False
        for disc, place, folder, songs, _, _ in parts:
            part = []
            for n in songs:
                tid = _id(kind, place, n)
                path, t = os.path.join(folder, n), self.tags.get(tid) or {}
                files[tid] = (path, AUDIO[os.path.splitext(n)[1].lower()])
                part.append(({"id": tid, "title": re.sub(r"^\d{1,3}\s+-\s+(?=\S)", "", t["title"]) if t.get("title") else title(n)}, t, n))
                if not inside and t.get("pic"):
                    inside = (path, t["pic"][2], t["pic"][0], t["pic"][1])
            numbers = [(t.get("disc", 0), t.get("no")) for _, t, _ in part]
            if kind == "own" and all(n for _, n in numbers) and len(set(numbers)) == len(numbers):
                part.sort(key=lambda x: (x[1].get("disc", 0), x[1]["no"]))
            for x, t, _ in part:
                label = disc or (f"Disc {t['disc']}" if t.get("disc") else "")
                loose = loose or not label
                tracks.append({**x, "disc": label.replace("_", " ").encode("utf-8", "replace").decode(), "by": t.get("by", "")})
                said.append(t)
        names, every = [n for p in parts for n in p[3]], said
        said = [t for t in said if t]  # the others were not read yet
        real = lambda k: ["" if words(t.get(k, "")) in (["unknown"], ["unknown", "artist"]) else t.get(k, "") for t in said]  # noqa: E731
        by = common(real("band")) or common(real("by")) or ("Various artists" if any(real("by")) else "")
        by = "Various artists" if by.casefold() in ("va", "v.a.", "various", "various artists") else by
        out = {"id": aid, "kind": kind, "name": "", "by": by, "year": common((t.get("year") for t in said), 0.5) or None, "group": "", "ref": rel if kind != "own" else "", "tracks": tracks, "added": 0}
        try:
            out["added"] = int(max(os.path.getmtime(p[2]) for p in parts))
        except OSError:
            pass
        own = [p[4] for p in parts if p[4][0]]
        box = [p[5] for p in parts if p[5][0] and (p[5][1] or p[0])]  # any picture will do for the discs of a box, not for albums that only lie in it
        sure = next((p[0] for p in own + box if p[1]), None)
        pic = (sure and (sure,)) or inside or next(((p[0],) for p in own + box), None)
        if pic:
            files["c" + aid] = pic if len(pic) > 1 else (pic[0], IMAGE[os.path.splitext(pic[0])[1].lower()])
        # Changes with the picture, so a browser does not keep the old one
        out["cover"] = _id(*map(str, pic))[:8] if pic else ""
        said_name = common(re.sub(r"(?i)[\s\[(\-,:]*\b(cd|dis[ck])\s*\d+\b.*$", "", t.get("album", "")).strip() for t in said)
        out["said"] = "" if said_name.casefold() in ("single", "singles", "unknown", "unknown album") else said_name
        if kind != "own":
            try:
                with open(os.path.join(parts[0][2], "info.json" if kind == "up" else "credits.json"), encoding="utf-8") as f:
                    c = json.load(f)
                if kind == "up":
                    # A name that you typed stays. One that came from a folder may get better.
                    out.update(name=(c.get("src") and out["said"]) or c["title"], by=c["creator"] or by, group=c.get("group", ""))
                    for t, tag, n in zip(tracks, every, names):
                        t["title"] = tag.get("title") or c["tracks"].get(n, t["title"])
                else:
                    out.update(name=c["title"], by=c["creator"], credits=c)
                    for t, name in zip(tracks, c.get("tracks", [])):
                        t["title"] = name
            except (OSError, ValueError, KeyError):
                if kind == "free":
                    return None  # no licence on record, so it is not shown
                out["name"] = tidy(rel.split("/")[-1])
        else:
            out["way"] = rel.split("/")
        if loose or len({t["disc"] for t in tracks}) < 2:
            for t in tracks:
                del t["disc"]
        for t in tracks:
            if not t["by"] or t["by"] == out["by"]:
                del t["by"]
        return out

    def _name(self, albums):
        """Names and groups. Both need to know the other albums."""
        many = Counter(a["said"].casefold() for a in albums)
        for a in albums:
            way, last = a["way"], a["way"][-1]
            while len(way) > 1 and plain(way[-1]):
                way.pop()
            base = "Loose tracks" if way == ["."] else tidy(way[-1])
            if base.isdigit() and len(way) > 1:
                base = f"{tidy(way[-2])}, {base}"
            # The same name on more folders does not say which one it is. Then the folder does.
            a["name"] = a["said"] if a["said"] and many[a["said"].casefold()] == 1 else base
            above = way[:-1]
            while above and plain(above[-1]):
                above.pop()
            a["group"], a["way"] = above[-1] if above else "", tidy(last)
        twice, groups = Counter(a["name"].casefold() for a in albums), {}
        for a in albums:
            last = a.pop("way")
            if twice[a["name"].casefold()] > 1 and last != a["name"]:
                a["name"] += ", " + last
            if a["group"]:
                groups.setdefault(a["group"], []).append(a)
        for g, some in groups.items():
            code = slug(g) or " " not in g and len(g) > 16
            name = tidy(g)
            if len(some) == 1 and (code and g == g.lower() or len(set(words(name)) & set(words(some[0]["name"]))) > 1):
                name = ""  # it only says again what the album says
            elif code and len(some) > 1:
                name = shared([a["name"] for a in some]) or name
            for a in some:
                a["group"] = name

    def snapshot(self):
        with self.lock:
            return {"ready": self.ready, "step": self.step, "synced": self.synced, "albums": [{**{k: v for k, v in a.items() if k != "tracks"}, "count": len(a["tracks"])} for a in self.albums]}

    def album(self, aid):
        with self.lock:
            return next((a for a in self.albums if a["id"] == aid), None)

    def songs(self, ids):
        """These songs with their album, in the order of ids."""
        with self.lock:
            found = {t["id"]: {**t, "album": a["id"], "from": f"{t.get('by') or a['by']} - {a['name']}" if t.get("by") or a["by"] else a["name"], "cover": a["cover"]} for a in self.albums for t in a["tracks"]}
        return [found[i] for i in ids if i in found]

    def random(self, most=100, years=None):
        """Any songs from the whole library, every song with the same chance. years: only songs of albums from those years."""
        with self.lock:
            ids = [t["id"] for a in self.albums if not years or years[0] <= (a.get("year") or 0) <= years[1] for t in a["tracks"]]
        return self.songs(random.sample(ids, min(most, len(ids))))

    def file(self, fid):
        with self.lock:
            return self.files.get(fid)

    def loop(self, every=600):
        while True:
            self.wake.clear()
            try:
                self.scan()
                self.wake.clear()
                self.learn()
            except OSError as e:
                print(f"Music folder: {e.strerror}", flush=True)
            self.wake.wait(every)
