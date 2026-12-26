"""Finds a video of somebody playing a game, with YouTube's own search. Needs the user's own free key.
Google allows about 100 searches a day, so every answer is kept, and asked again after four weeks as its rules want."""

import html
import json
import re
import threading
import time
import unicodedata
import urllib.parse

from .freemusic import text
from .net import NetError, fetch_json

HOST = "www.googleapis.com"
KEEP = 28 * 86400
VIDEO = re.compile(r"[\w-]{11}")
PLAY = re.compile(r"\b(longplay|long play|walkthrough|playthrough|full game|gameplay|play through|let'?s play|no commentary)\b", re.I)
SHARP = re.compile(r"\b(1080p?|1440p|2160p|4k|60 ?fps)\b", re.I)
OTHER = re.compile(r"\b(trailer|teaser|review|reaction|top \d+|ost|soundtrack|music|unboxing|commercial|tier list|how to|podcast|history of|evolution|vs|versus|mod|rom ?hack|speedrun|tas|shorts?)\b", re.I)
SMALL = {"the", "of", "a", "an", "and", "in", "to", "for", "no", "de", "la", "edition", "version"}
ROMAN = {"ii": "2", "iii": "3", "iv": "4", "vi": "6", "vii": "7", "viii": "8", "ix": "9"}


def words(name):
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("'", "")
    return [ROMAN.get(w, w) for w in re.findall(r"[a-z0-9]+", plain) if w not in SMALL]


def seconds(length):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", length or "")
    return sum(int(n or 0) * f for n, f in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0


def points(title, name, platform):
    """How well a video fits, or None when it shows something else."""
    have, want = words(title), words(name)
    if not want or sum(w in have for w in want) < len(want) * 0.75 or any(w.isdigit() and w not in have for w in want):
        return None
    # "Game 2" is another game than "Game". Years, parts and sizes do not count.
    rest = re.sub(r"(?i)\b(part|episode|ep|#|pt|level|world|stage)\.? ?#?\d+", " ", title)
    if any(w in "23456789x" and len(w) == 1 and w not in want for w in words(rest)[: len(want) + 2]):
        return None
    clean = " ".join(w for w in words(title) if w not in want)
    if OTHER.search(clean) and not PLAY.search(title):
        return None
    score = 0 if not PLAY.search(title) else 6
    score += 4 if re.search(r"(?i)long ?play|full game|walkthrough|playthrough", title) else 0
    score += 3 if SHARP.search(title) else 0
    score += 2 if set(words(platform)) & set(have) else 0
    score -= 4 if OTHER.search(clean) else 0
    return score


class Walk:
    def __init__(self, store, cache):
        self.store, self.cache, self.lock = store, cache, threading.Lock()
        self.rest = 0  # no more searches until then
        try:
            self.known = json.loads(cache.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.known = {}

    @property
    def on(self):
        return bool(self.store.get("youtube"))

    def _ask(self, what, key, **q):
        # The key goes in a header, so it never stands in an address.
        return fetch_json(f"https://{HOST}/youtube/v3/{what}?{urllib.parse.urlencode(q)}", lambda u: u.startswith(f"https://{HOST}/"), {"X-Goog-Api-Key": key, "Accept": "application/json"}, 15, 4 << 20)

    def connect(self, key):
        key = key.strip() if isinstance(key, str) else ""
        if not re.fullmatch(r"[\w-]{20,120}", key):
            raise NetError("This does not look like a YouTube key.")
        try:
            self._ask("videos", key, part="id", id="jNQXAC9IVRw")
        except NetError as e:
            raise NetError(f"YouTube did not accept the key. {e} Is the YouTube Data API v3 switched on for it?") from None
        self.rest = 0
        self.store.set(youtube=key)

    def forget(self):
        self.store.set(youtube=None)
        with self.lock:
            self.known = {}
        self.cache.unlink(missing_ok=True)

    def _search(self, name, platform):
        key = self.store.get("youtube")
        ask = {"part": "snippet", "type": "video", "videoEmbeddable": "true", "maxResults": 20, "q": f"{name} {platform} longplay walkthrough gameplay"}
        # Sharp ones first. Only when there are none, an old and softer one.
        return self._best(self._ask("search", key, videoDefinition="high", **ask), key, name, platform) or self._best(self._ask("search", key, **ask), key, name, platform)

    def _best(self, d, key, name, platform):
        found = {}
        for i in d.get("items") or []:
            vid, title = (i.get("id") or {}).get("videoId"), text(html.unescape(str((i.get("snippet") or {}).get("title") or "")), 200)
            p = points(title, name, platform) if isinstance(vid, str) and VIDEO.fullmatch(vid) else None
            if p is not None:
                found[vid] = p
        if not found:
            return []
        d = self._ask("videos", key, part="contentDetails,status", id=",".join(found))
        good = []
        for i in d.get("items") or []:
            c = i.get("contentDetails") or {}
            if i.get("id") in found and (i.get("status") or {}).get("embeddable") and seconds(c.get("duration")) >= 240:
                good.append(i["id"])
        order = list(found)
        return sorted(good, key=lambda v: (-found[v], order.index(v)))[:5]

    def find(self, game, dead):
        """The video to show, or None: then the trailer has to do."""
        if not self.on:
            return None
        gid, now = str(game["id"]), time.time()
        with self.lock:  # one search at a time, so two windows do not pay twice
            have = self.known.get(gid)
            if not have or now - have["at"] > KEEP:
                if now < self.rest:
                    have = None  # what is too old must not be shown any longer
                else:
                    try:
                        have = {"at": int(now), "ids": self._search(game["name"], game["platform"])}
                    except NetError as e:
                        print(f"YouTube search: {e}", flush=True)
                        self.rest = now + (3600 if re.search("4(03|29)", str(e)) else 60)
                        return None
                    self.known = {k: v for k, v in self.known.items() if now - v["at"] <= KEEP}
                    self.known[gid] = have
                    self.cache.parent.mkdir(parents=True, exist_ok=True)
                    self.cache.write_text(json.dumps(self.known), encoding="utf-8")
            return next((v for v in have["ids"] if v not in dead), None) if have else None
