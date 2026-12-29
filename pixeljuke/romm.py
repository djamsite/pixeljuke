"""Optional: game videos from your own RomM, or from a folder. This part only reads."""

import json
import os
import random
import re
import threading
import time
import urllib.parse

from . import folder
from .freemusic import text
from .library import natural
from .net import NetError, fetch_json, web_url

YOUTUBE = re.compile(r"[A-Za-z0-9_-]{11}")


def _path(value):
    """A path on RomM as RomM gave it, or None when it tries to leave its folder."""
    if not isinstance(value, str) or not value or ".." in value or "\\" in value or len(value) > 600:
        return None
    return urllib.parse.quote(value.split("?")[0].lstrip("/"))


def _names(d, key, most):
    """Names from a list that holds plain words or little objects."""
    rows = d.get(key) if isinstance(d, dict) else None
    out = [text(x.get("name") if isinstance(x, dict) else x, 60) for x in (rows if isinstance(rows, list) else [])]
    return [x for x in dict.fromkeys(out) if x][:most]


def _number(value, low, high):
    try:
        return round(min(high, max(low, float(value or 0))))
    except (TypeError, ValueError, OverflowError):
        return 0


class Romm:
    def __init__(self, store, cache, games=None):
        self.store, self.cache, self.games = store, cache, games
        self.files = {}  # clips and pictures from the folder
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.items, self.state, self.done, self.total = [], "off", 0, 0
        self.known = {}  # facts of games that somebody looked at
        self.have = {}  # every game of every console, also those without a video: its names and its numbers at IGDB
        self.all = cache.with_name("romm-all.json")
        self.lib, self.libfile, self.version = [], cache.with_name("romm-play.json"), ""  # every game, for Play
        if store.get("romm"):
            try:
                self.lib = json.loads(self.libfile.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            try:
                self.items, self.state = json.loads(cache.read_text(encoding="utf-8")), "ready"
            except (OSError, ValueError):
                self.state = "loading"
            try:
                self.have = json.loads(self.all.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        elif self.filled:
            self.state = "loading"

    @property
    def filled(self):
        try:
            if not self.games:
                return False
            with os.scandir(self.games) as rows:
                return any(e.is_dir() and not e.name.startswith(".") for e in rows)
        except OSError:
            return False

    @property
    def mode(self):
        return "romm" if self.store.get("romm") else "folder" if self.state != "off" else "off"

    @property
    def url(self):
        return (self.store.get("romm") or {}).get("url", "")

    @staticmethod
    def _beat(url):
        """The consoles RomM can run in the browser, each with its players (the best first), and RomM's version.
        Its heartbeat needs no token."""
        home = urllib.parse.urlsplit(url)[:2]
        try:
            d = fetch_json(f"{url}/api/heartbeat", lambda u: urllib.parse.urlsplit(u)[:2] == home, {"Accept": "application/json"}, 15, 1 << 20)
            emu, ver = d.get("EMULATION") or {}, text((d.get("SYSTEM") or {}).get("VERSION"), 30)
            if emu.get("DISABLE_EMULATOR_JS"):
                return {}, ver
            return {k: [c for c in v if isinstance(c, str) and re.fullmatch(r"[a-z0-9_]{1,40}", c)] for k, v in (emu.get("EJS_CORES") or {}).items() if isinstance(k, str) and isinstance(v, list)}, ver
        except (NetError, AttributeError):
            return {}, ""

    @staticmethod
    def _lite(r):
        """One game for the Play page: also those without a video."""
        if not isinstance(r.get("id"), int) or r.get("missing_from_fs"):
            return None
        meta = r.get("metadatum") or {}
        try:
            year = time.gmtime(int(meta["first_release_date"]) / 1000).tm_year
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            year = None
        try:
            score = round(min(100.0, max(0.0, float(meta.get("average_rating") or 0))))
            votes = int((r.get("igdb_metadata") or {}).get("total_rating_count") or 0)
        except (TypeError, ValueError):
            score = votes = 0
        return {"id": r["id"], "votes": votes, "name": text(r.get("name") or r.get("fs_name_no_ext")), "platform": text(r.get("platform_display_name"), 60) or "Other",
                "slug": text(r.get("platform_slug"), 60), "year": year, "score": score, "small": _path(r.get("path_cover_small")), "cover": _path(r.get("path_cover_large")),
                "size": r.get("fs_size_bytes") if isinstance(r.get("fs_size_bytes"), int) else 0, "fs": text(r.get("fs_name"), 300), "man": bool(r.get("has_manual") or r.get("path_manual"))}

    def _ask(self, url, token, offset, limit):
        # Only this one server gets the token, also when it answers with a redirect.
        home = urllib.parse.urlsplit(url)
        same = lambda u: urllib.parse.urlsplit(u)[:2] == home[:2]  # noqa: E731
        q = urllib.parse.urlencode({"limit": limit, "offset": offset, "order_by": "name"})
        d = fetch_json(f"{url}/api/roms?{q}", same, {"Authorization": f"Bearer {token}", "Accept": "application/json"}, 60, 64 << 20)
        if not isinstance(d, dict) or not isinstance(d.get("items"), list):
            raise NetError("This does not look like RomM.")
        return d

    def check(self, url, token):
        self._ask(url, token, 0, 1)

    def again(self):
        """A new token: forget the trouble of the old one and read the games again."""
        with self.lock:
            self.state = "ready" if self.items else "loading"
        self.wake.set()

    def ids(self):
        with self.lock:
            return {g["id"] for g in self.items}

    def connect(self, url, token):
        url = (web_url(url.strip()) or "").rstrip("/") if isinstance(url, str) else ""
        token = token.strip() if isinstance(token, str) else ""
        if not url or not re.fullmatch(r"[\x21-\x7e]{8,500}", token):
            raise NetError("Give the address of RomM and a token.")
        self._ask(url, token, 0, 1)
        with self.lock:
            self.items, self.state, self.done, self.total = [], "loading", 0, 0
            self.known, self.have = {}, {}
        self.store.set(romm={"url": url, "token": token}, favsync=None)
        self.wake.set()

    def forget(self):
        self.store.set(romm=None, favsync=None)
        with self.lock:
            self.items, self.state, self.known, self.have, self.files, self.lib = [], "loading" if self.filled else "off", {}, {}, {}, []
        self.libfile.unlink(missing_ok=True)
        self.cache.unlink(missing_ok=True)
        self.all.unlink(missing_ok=True)
        self.wake.set()

    def refresh(self):
        conf = self.store.get("romm")
        if not conf:
            return self._folder()
        found, have, every, offset = [], {}, [], 0
        try:
            while True:
                d = self._ask(conf["url"], conf["token"], offset, 100)
                found += [g for g in map(self._game, d["items"]) if g]
                every += [g for g in map(self._lite, d["items"]) if g]
                for g in d["items"]:
                    mine = have.setdefault(text(g.get("platform_display_name"), 60) or "Other", {"names": [], "ids": []})
                    mine["names"].append(text(g.get("name") or g.get("fs_name_no_ext")))
                    if isinstance(g.get("igdb_id"), int):
                        mine["ids"].append(g["igdb_id"])
                offset += len(d["items"])
                with self.lock:
                    self.done, self.total = offset, d.get("total", 0)
                if not d["items"] or offset >= d.get("total", 0):
                    break
        except NetError as e:
            if self.store.get("romm") == conf:  # a token that was just replaced may fail
                with self.lock:
                    self.state = f"error: {e}"
            return
        if self.store.get("romm") != conf:
            return  # changed or switched off meanwhile
        cores, self.version = self._beat(conf["url"])
        for g in found:
            g["play"] = g.pop("slug", "") in cores
        for g in every:
            g["core"] = (cores.get(g["slug"]) or [None])[0]
        with self.lock:
            self.items, self.state, self.known, self.have, self.lib = found, "ready", {}, have, every
        self.libfile.write_text(json.dumps(every, ensure_ascii=False), encoding="utf-8")
        self.cache.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
        self.all.write_text(json.dumps(have, ensure_ascii=False), encoding="utf-8")

    def _folder(self):
        full = self.filled
        items, have, files = folder.read(self.games) if full else ([], {}, {})
        with self.lock:
            if self.store.get("romm"):
                return  # connected meanwhile
            if items != self.items:
                self.items = items
            if have != self.have:
                self.have = have
            self.files, self.known, self.done, self.total = files, {}, len(items), len(items)
            self.state = "ready" if items else "error: There are no clips in the games folder." if full else "off"

    def file(self, name):
        with self.lock:
            return None if self.store.get("romm") else self.files.get(name)

    @staticmethod
    def _game(r):
        video, tube = _path(r.get("path_video")), r.get("youtube_video_id")
        tube = tube if isinstance(tube, str) and YOUTUBE.fullmatch(tube) else None
        if not isinstance(r.get("id"), int) or not (video or tube):
            return None
        meta = r.get("metadatum") or {}
        try:
            year = time.gmtime(int(meta["first_release_date"]) / 1000).tm_year
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            year = None
        try:
            score = round(min(100.0, max(0.0, float(meta.get("average_rating") or 0))))
            votes = int((r.get("igdb_metadata") or {}).get("total_rating_count") or 0)
        except (TypeError, ValueError):
            score = votes = 0
        return {"id": r["id"], "score": score, "votes": votes, "players": text(meta.get("player_count"), 12), "small": _path(r.get("path_cover_small")), "name": text(r.get("name") or r.get("fs_name_no_ext")), "platform": text(r.get("platform_display_name"), 60) or "Other",
                "year": year, "genres": [text(g, 40) for g in (meta.get("genres") or [])[:3]], "about": text(r.get("summary"), 500),
                "video": video, "tube": tube, "cover": _path(r.get("path_cover_large")), "slug": text(r.get("platform_slug"), 60)}

    def info(self):
        with self.lock:
            count = {}
            for g in self.items:
                count[g["platform"]] = count.get(g["platform"], 0) + 1
            return {"mode": self.mode, "state": self.state, "done": self.done, "total": self.total, "url": self.url, "videos": len(self.items), "platforms": dict(sorted(count.items()))}

    def _out(self, g, source=""):
        if g.get("own"):  # from the folder, so from this server
            here = lambda p: f"/{p}" if p else None  # noqa: E731
            return {**g, "video": here(g["video"]) if source != "youtube" else None, "clip": here(g["video"]), "cover": here(g["cover"]), "small": here(g["small"]), "link": None}
        full = lambda p: f"{self.url}/{p}" if p else None  # noqa: E731
        return {**g, "video": f"{self.url}/assets/romm/resources/{g['video']}" if g["video"] and source != "youtube" else None,
                "clip": f"{self.url}/assets/romm/resources/{g['video']}" if g["video"] else None, "cover": full(g["cover"]), "small": full(g.get("small") or g["cover"]), "link": f"{self.url}/rom/{g['id']}",
                "play": f"{self.url}/rom/{g['id']}/ejs" if g.get("play") else None}

    @staticmethod
    def _rank(g):
        # A 100 from one single vote should not beat a 92 from hundreds.
        v = g.get("votes", 0) + 1
        return (g.get("score", 0) * v + 60 * 8) / (v + 8) if g.get("score") else 0

    def dead(self):
        return self.store.get("dead", [])

    def gone(self, tube):
        """YouTube no longer shows this trailer: do not offer it again until the games are read anew."""
        if isinstance(tube, str) and YOUTUBE.fullmatch(tube):
            with self.store.lock:
                if tube not in self.dead():
                    self.store.set(dead=[*self.dead(), tube][-5000:])

    def shelf(self, platform, sort, words, favs, page, only=False, size=60):
        words = words.casefold().split()
        with self.lock:
            items = [g for g in self.items if (not platform or g["platform"] == platform) and all(w in g["name"].casefold() for w in words)]
            count = {}
            if only:
                place = {i: n for n, i in enumerate(favs)}
                for g in self.items:
                    if g["id"] in place:
                        count[g["platform"]] = count.get(g["platform"], 0) + 1
                items = [g for g in items if g["id"] in place]
        if only and sort == "added":
            items.sort(key=lambda g: -place[g["id"]])
        elif sort == "name":
            items.sort(key=lambda g: natural(g["name"]))
        elif sort == "year":
            items.sort(key=lambda g: (g["year"] or 9999, natural(g["name"])))
        else:
            items.sort(key=self._rank, reverse=True)
        seen, out = set(), []
        for g in items:  # the same game from two regions is one box
            key = (g["name"].casefold(), g["platform"])
            if only or key not in seen:
                seen.add(key)
                out.append(g)
        return {"total": len(out), "more": len(out) > page * size, "platforms": dict(sorted(count.items())), "items": [self._out(g) for g in out[(page - 1) * size:page * size]]}

    def facts(self, gid):
        """Everything for the card of one game. Only the fields named here go to the browser:
        RomM's own answer also holds addresses with passwords of the services it uses."""
        conf = self.store.get("romm")
        with self.lock:
            items, have = self.items, self.known.get(gid)
        game = next((g for g in items if g["id"] == gid), None)
        if game and game.get("own"):
            return {"id": gid, "platform": game["platform"], "about": game["about"], "kind": game["genres"], "players": game["players"]}
        if not conf or not game:
            return None
        if have:
            return have
        home = urllib.parse.urlsplit(conf["url"])[:2]
        r = fetch_json(f"{conf['url']}/api/roms/{gid}", lambda u: urllib.parse.urlsplit(u)[:2] == home,
                       {"Authorization": f"Bearer {conf['token']}", "Accept": "application/json"}, 15, 8 << 20)
        if not isinstance(r, dict):
            raise NetError("RomM gave an answer we cannot read.")
        meta, igdb, ss = (r.get(k) if isinstance(r.get(k), dict) else {} for k in ("metadatum", "igdb_metadata", "ss_metadata"))

        def file(p):
            p = _path(p)
            return p and f"{conf['url']}/{p if p.startswith('assets/') else 'assets/romm/resources/' + p}"

        try:
            date = time.strftime("%Y-%m-%d", time.gmtime(int(meta["first_release_date"]) / 1000))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            date = None
        ages = {a.get("category"): text(a.get("rating"), 8) for a in (igdb.get("age_ratings") or []) if isinstance(a, dict)}
        best = {}
        for g in items:
            if g["platform"] == game["platform"]:
                key = g["name"].casefold()
                best[key] = max(best.get(key, 0), self._rank(g))
        mine = best[game["name"].casefold()]
        by_name = {}
        for g in items:
            key = g["name"].casefold()
            if key not in by_name or self._rank(g) > self._rank(by_name[key]):
                by_name[key] = g
        like = [by_name[n.casefold()] for n in _names(igdb, "similar_games", 20) if n.casefold() in by_name and n.casefold() != game["name"].casefold()]
        shots = r.get("merged_screenshots")
        out = {"id": gid, "platform": text(r.get("platform_display_name"), 60), "date": date, "about": text(r.get("summary"), 1200),
               "dev": _names(meta, "developers", 4), "pub": _names(meta, "publishers", 4), "kind": _names(meta, "genres", 4),
               "world": _names(igdb, "themes", 4), "view": _names(igdb, "player_perspectives", 2), "players": text(meta.get("player_count"), 12),
               "age": [f"{k} {ages[k]}" for k in ("PEGI", "ESRB") if ages.get(k)], "series": (_names(meta, "franchises", 1) or _names(meta, "collections", 1)),
               "also": [p for p in _names(igdb, "platforms", 12) if p != r.get("platform_display_name")], "votes": _number(igdb.get("total_rating_count"), 0, 10**8),
               "critics": _number(igdb.get("aggregated_rating"), 0, 100), "size": _number(r.get("fs_size_bytes"), 0, 10**14), "art": file(ss.get("fanart_path")),
               "shots": [s for s in map(file, shots[:6] if isinstance(shots, list) else []) if s], "manual": file(r.get("path_manual")),
               "rank": 1 + sum(v > mine for v in best.values()) if mine else 0, "of": len(best),
               "like": [{k: v for k, v in self._out(g).items() if k in ("id", "name", "platform", "small")} for g in like[:5]]}
        with self.lock:
            if len(self.known) > 500:
                self.known.clear()
            self.known[gid] = out
        return out

    def game(self, gid):
        with self.lock:
            return next((g for g in self.items if g["id"] == gid), None)

    def pick(self, platform, source, most=100, only=None, first=None, every=False, years=None):
        """source: own = only clips, youtube = only YouTube, best = YouTube when it has something, else the clip, first = the clip when there is one, else YouTube."""
        dead = set(self.dead())
        good = lambda g: g["tube"] and g["tube"] not in dead  # noqa: E731
        with self.lock:
            items = [g for g in self.items if (not platform or g["platform"] == platform) and (only is None or g["id"] in only) and (not years or years[0] <= (g.get("year") or 0) <= years[1]) and (g["video"] if source == "own" else good(g) if source == "youtube" and not every else g["video"] or good(g) if source in ("best", "first") else True)]
            start = [g for g in self.items if g["id"] == first] if first else []
        fit = lambda g: self._out(g, "youtube" if source in ("youtube", "best") and good(g) else "")  # noqa: E731
        out = [fit(g) for g in random.sample(items, min(most, len(items))) if g["id"] != first]
        # The chosen game comes first, with whatever video it has.
        return [fit(g) for g in start] + out

    def loop(self):
        while True:
            self.refresh()
            self.wake.wait(6 * 3600 if self.store.get("romm") else 600)
            self.wake.clear()
