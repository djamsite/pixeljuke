"""Optional: the best known games of each console, from IGDB, beside what you own.
Needs the user's own free key. It gives two lists: the top 100, and what your collection misses."""

import json
import random
import re
import threading
import time
import urllib.parse
from collections import Counter

from .folder import CONSOLES
from .freemusic import text
from .library import natural
from .net import NetError, fetch_json
from .romm import YOUTUBE
from .walk import words

API, DOOR, PICTURES = "https://api.igdb.com/v4/", "https://id.twitch.tv/oauth2/token", "https://images.igdb.com"
DAY = 86400
DEEP = 400  # so many games of each console
TOP = 100
FIELDS = "name,summary,first_release_date,genres.name,cover.image_id,videos.video_id,total_rating,total_rating_count,url"


def key(name):
    """The same for 'The Big Game II (USA) [!]' and 'Big Game 2'."""
    return " ".join(words(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name)))


class Igdb:
    def __init__(self, store, cache, romm):
        self.store, self.cache, self.romm = store, cache, romm
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.token, self.until, self.last = "", 0, 0
        self.known, self.mine = (None, None), {}
        self.games, self.at, self.state = {}, 0, "off"
        if self.on:
            self.state = "loading"
            try:
                d = json.loads(cache.read_text(encoding="utf-8"))
                self.games, self.at, self.state = d["games"], d["at"], "ready"
            except (OSError, ValueError, KeyError, TypeError):
                pass

    @property
    def on(self):
        return bool(self.store.get("igdb"))

    @property
    def have(self):
        """Your games. Without any, the consoles you picked in Settings."""
        return self.romm.have or ({c: {"names": [], "ids": []} for c in self.store.get("consoles", [])} if self.romm.mode == "off" else {})

    def pick_consoles(self, names):
        good = [c for c in CONSOLES.values() if isinstance(names, list) and c in names]
        if not good:
            raise NetError("Choose at least one console.")
        self.store.set(consoles=good)
        with self.lock:
            self.games, self.at = {}, 0
            self.state = "loading" if self.on else "off"
        self.wake.set()

    # ---- asking IGDB
    def _enter(self, conf):
        body = urllib.parse.urlencode({"client_id": conf["id"], "client_secret": conf["secret"], "grant_type": "client_credentials"}).encode()
        d = fetch_json(DOOR, lambda u: u == DOOR, timeout=20, most=1 << 20, body=body, method="POST")
        if not isinstance(d, dict) or not isinstance(d.get("access_token"), str):
            raise NetError("Twitch gave no access.")
        self.token, self.until = d["access_token"], time.time() + min(int(d.get("expires_in") or 3600), 50 * DAY) - 300

    def _ask(self, what, query):
        conf = self.store.get("igdb")
        if not conf:
            raise NetError("IGDB is switched off.")
        if time.time() > self.until:
            self._enter(conf)
        time.sleep(max(0, self.last + 0.3 - time.time()))  # IGDB allows four questions a second
        self.last = time.time()
        d = fetch_json(API + what, lambda u: u.startswith(API), {"Client-ID": conf["id"], "Authorization": f"Bearer {self.token}", "Accept": "application/json"}, 40, body=query.encode(), method="POST")
        return [x for x in d if isinstance(x, dict)] if isinstance(d, list) else []

    def connect(self, cid, secret):
        cid, secret = (x.strip() if isinstance(x, str) else "" for x in (cid, secret))
        if not re.fullmatch(r"\w{20,60}", cid) or not re.fullmatch(r"\w{20,60}", secret):
            raise NetError("Give the Client ID and the Client Secret from Twitch.")
        try:
            self._enter({"id": cid, "secret": secret})
        except NetError as e:
            raise NetError(f"Twitch did not accept these two. {e}") from None
        self.store.set(igdb={"id": cid, "secret": secret})
        with self.lock:
            self.state = "loading"
        self.wake.set()

    def forget(self):
        self.store.set(igdb=None)
        with self.lock:
            self.games, self.at, self.state = {}, 0, "off"
        self.token, self.until = "", 0
        self.cache.unlink(missing_ok=True)

    # ---- reading the lists
    def _consoles(self, have):
        """Which console of IGDB is which console of RomM: by name, or else by the games on it."""
        same = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())  # noqa: E731
        names = {same(p.get("name") or ""): p["id"] for p in self._ask("platforms", "fields name; limit 500;") if isinstance(p.get("id"), int)}
        out = {c: names[same(c)] for c in have if same(c) in names}
        for c in have:
            ids = [i for i in have[c]["ids"] if isinstance(i, int)][:100]
            if c in out or len(ids) < 3:
                continue
            n = Counter(p for g in self._ask("games", f"fields platforms; where id = ({','.join(map(str, ids))}); limit 100;") for p in g.get("platforms") or [] if isinstance(p, int))
            best = next((x for x in n.most_common() if x[0] not in out.values()), None)
            if best and best[1] >= len(ids) / 2:
                out[c] = best[0]
        return out

    @staticmethod
    def _game(g, console):
        if not isinstance(g.get("id"), int) or not (name := text(g.get("name"))):
            return None
        tube = next((v["video_id"] for v in g.get("videos") or [] if isinstance(v, dict) and isinstance(v.get("video_id"), str) and YOUTUBE.fullmatch(v["video_id"])), None)
        pic = (g.get("cover") or {}).get("image_id") if isinstance(g.get("cover"), dict) else None
        cover = f"{PICTURES}/igdb/image/upload/t_cover_big/{pic}.jpg" if isinstance(pic, str) and re.fullmatch(r"\w{1,40}", pic) else None
        link = g.get("url") if isinstance(g.get("url"), str) and g["url"].startswith("https://www.igdb.com/") else "https://www.igdb.com/"
        try:
            year = time.gmtime(int(g["first_release_date"])).tm_year
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            year = None
        # The number below zero says: this one is not in RomM
        return {"id": -g["id"], "name": name, "platform": console, "year": year, "genres": [text(x.get("name"), 40) for x in (g.get("genres") or [])[:3] if isinstance(x, dict)],
                "about": text(g.get("summary"), 500), "score": round(min(100, max(0, g.get("total_rating") or 0))), "votes": int(g.get("total_rating_count") or 0), "players": "",
                "video": None, "clip": None, "tube": tube, "cover": cover, "small": cover, "link": link}

    def refresh(self):
        have, conf, found = self.have, self.store.get("igdb"), {}
        if not conf or not have:
            return False
        try:
            for console, number in self._consoles(have).items():
                # 0 is a game of its own; 8 to 11 are remakes, remasters, bigger editions and ports
                rows = self._ask("games", f"fields {FIELDS}; where platforms = ({number}) & total_rating_count >= 3 & game_type = (0,8,9,10,11); sort total_rating_count desc; limit {DEEP};")
                seen, out = set(), []
                for g in filter(None, (self._game(r, console) for r in rows)):
                    if (k := key(g["name"])) and k not in seen:
                        seen.add(k)
                        out.append(g)
                if out:
                    found[console] = out
        except (NetError, TypeError, ValueError) as e:
            self.until = 0  # a new key next time
            with self.lock:
                if self.store.get("igdb") == conf and not self.games:
                    self.state = f"error: {e if isinstance(e, NetError) else 'IGDB gave an answer we cannot read.'}"
            return False
        with self.lock:
            if self.store.get("igdb") != conf:
                return False
            self.games, self.at, self.state = found, int(time.time()), "ready"
            self.cache.write_text(json.dumps({"at": self.at, "games": found}, ensure_ascii=False), encoding="utf-8")
        return True

    def loop(self):
        while True:
            fresh = time.time() - self.at < DAY or self.refresh()
            self.wake.wait(3600 if fresh or not self.on else 900 if self.have else 30)
            self.wake.clear()

    # ---- the two lists
    def _owned(self):
        """name or number -> the consoles you have it on; and the games that RomM can show."""
        have, items = self.romm.have, self.romm.items
        if self.known[0] is not have or self.known[1] is not items:
            where, show = {}, {}
            for console, d in have.items():
                for name in d["names"]:
                    for part in {name, *name.split(" / ")}:
                        if k := key(part):
                            where.setdefault(k, set()).add(console)
                for i in d["ids"]:
                    where.setdefault(i, set()).add(console)
            for g in sorted(items, key=self.romm._rank):
                show[key(g["name"]), g["platform"]] = g
            self.mine, self.known = (where, show), (have, items)
        return self.mine

    def rows(self, kind, platform):
        where, show = self._owned()
        with self.lock:
            games = self.games
        some = [g for c in ([platform] if platform else games) for g in games.get(c, [])]
        out, seen = [], set()
        for g in sorted(some, key=lambda g: -g["votes"]):
            k = key(g["name"])
            on = where.get(k, set()) | where.get(-g["id"], set())
            if k in seen or (kind == "missed" and (on or not g["tube"])):
                continue
            seen.add(k)
            if kind == "missed":
                out.append({**g, "have": False})
                continue
            mine = show.get((k, g["platform"]))
            row = {**self.romm._out(mine), "tube": mine["tube"] or g["tube"]} if mine else g
            out.append({**row, "rank": len(out) + 1, "have": g["platform"] in on, "where": "" if g["platform"] in on else ", ".join(sorted(on)[:2])})
            if len(out) == TOP:
                break
        return out

    def shelf(self, kind, platform, sort, find, page, size=60):
        rows, find = self.rows(kind, platform), find.casefold().split()
        rows = [g for g in rows if all(w in g["name"].casefold() for w in find)]
        if kind == "missed" and sort in ("name", "year"):
            rows.sort(key=lambda g: ((g["year"] or 9999) if sort == "year" else 0, natural(g["name"])))
        with self.lock:
            state, consoles = self.state, sorted(self.games)
        return {"state": state, "total": len(rows), "more": len(rows) > page * size, "yours": sum(g["have"] for g in rows), "platforms": dict.fromkeys(consoles, 0), "items": rows[(page - 1) * size:page * size]}

    def pick(self, kind, platform, source, first=None, most=100):
        dead, out = set(self.romm.dead()), []
        for g in self.rows(kind, platform):
            tube = g["tube"] if g["tube"] not in dead else None
            if g["id"] == first or tube or (g["clip"] and source != "youtube"):
                # The clip stays away when YouTube is wanted and has something
                out.append({**g, "tube": tube, "video": None if tube and source in ("youtube", "best") else g["clip"]})
        at = next((n for n, g in enumerate(out) if g["id"] == first), None)
        if kind == "top":  # in order, from the chosen one on
            return out[at or 0:] + out[:at or 0]
        start = [out.pop(at)] if at is not None else []
        return start + random.sample(out, min(most, len(out)))
