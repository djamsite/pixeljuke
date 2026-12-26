"""Optional: games with a heart are kept in a collection of your own RomM, "Pixeljuke favourites". What you add or remove there comes here."""

import json
import re
import threading
import time
import urllib.parse

from .net import NetError, fetch_json

NAME = "Pixeljuke favourites"
RIGHTS = "This token may not do that. It needs roms.read, collections.read and collections.write."


class FavSync:
    def __init__(self, store, romm):
        self.store, self.romm = store, romm
        self.lock = threading.Lock()  # one round at a time
        self.wake, self.done = threading.Event(), threading.Event()
        self.last, self.problem = 0.0, ""

    # In the store: {"base": [ids RomM had when both sides were last the same], "own": id of the collection}. Nothing there means off.
    @property
    def on(self):
        return bool(self.store.get("favsync"))

    def _call(self, conf, method, path, body=None, kind="application/json"):
        home = urllib.parse.urlsplit(conf["url"])[:2]
        try:
            return fetch_json(conf["url"] + "/api/collections" + path, lambda u: urllib.parse.urlsplit(u)[:2] == home,
                              {"Authorization": f"Bearer {conf['token']}", "Accept": "application/json", **({"Content-Type": kind} if body is not None else {})}, 20, body=body, method=method)
        except NetError as e:
            raise NetError({401: RIGHTS, 403: RIGHTS, 404: "This RomM is too old for this.", 405: "This RomM is too old for this.", 409: f"RomM has another collection with the name {NAME}. Rename that one first."}.get(e.code, str(e))) from None

    def _list(self, conf):
        """Our collection in RomM. Public ones of other people are in the answer too, those are not ours."""
        rows = self._call(conf, "GET", "")
        if not isinstance(rows, list):
            raise NetError("This does not look like RomM.")
        # Known by its number, so it may get another name in RomM. RomM's own Favorites are never touched.
        own = (self.store.get("favsync") or {}).get("own")
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), int) and r.get("is_favorite") is not True and (r["id"] == own or r.get("name") == NAME)]
        rows = [r for r in rows if r["id"] == own] or rows
        for r in sorted(rows, key=lambda r: r.get("is_public") is not False):
            if r.get("is_public") is False:
                return r
            try:
                self._roms(conf, "POST", r["id"], [])  # changes nothing, and is refused when it is not ours
                return r
            except NetError:
                continue
        return None

    def _roms(self, conf, method, cid, ids):
        return self._call(conf, method, f"/{cid}/roms", json.dumps({"rom_ids": sorted(ids)}).encode())

    def _mine(self, conf):
        found = self._list(conf)
        if not found:
            found = self._call(conf, "POST", "?is_favorite=false&is_public=false", urllib.parse.urlencode({"name": NAME, "description": "Games with a heart in Pixeljuke"}).encode(), "application/x-www-form-urlencoded")
        if not isinstance(found, dict) or not isinstance(found.get("id"), int) or not isinstance(found.get("rom_ids", []), list):
            raise NetError("This does not look like RomM.")
        return found["id"], {i for i in found.get("rom_ids", []) if isinstance(i, int)}

    def start(self, token=None):
        conf = self.store.get("romm")
        if not conf:
            raise NetError("Connect RomM first.")
        if token is not None and token != "":
            token = token.strip() if isinstance(token, str) else ""
            if not re.fullmatch(r"[\x21-\x7e]{8,500}", token):
                raise NetError("This does not look like a token.")
            conf = {**conf, "token": token}
            self.romm.check(conf["url"], token)
        with self.lock:
            cid, _ = self._mine(conf)
            self._roms(conf, "POST", cid, [])  # finds out now if the token may write
            # An empty base: the first round joins both lists and takes nothing away.
            self.store.set(romm=conf, favsync=self.store.get("favsync") or {"base": []})
        if token:
            self.romm.again()
        self.round()
        if self.problem:
            raise NetError(self.problem)

    def stop(self):
        with self.lock:
            self.store.set(favsync=None)
            self.problem = ""

    def round(self):
        with self.lock:
            conf = self.store.get("romm")
            if not conf or not self.on:
                return
            try:
                self._round(conf)
                self.problem = ""
            except NetError as e:
                self.problem = str(e)
            self.last = time.monotonic()

    def _round(self, conf):
        cid, there = self._mine(conf)
        known = self.romm.ids()
        with self.store.lock:
            favs, sync = self.store.get("favs", {}), self.store.get("favsync")
            if not sync or self.store.get("romm") != conf:
                return  # switched off, or another RomM meanwhile
            base, here = set(sync["base"]), favs.get("games", [])
            if sync.get("own") != cid:
                base = set()  # a new collection, or the old one was deleted in RomM: join, lose nothing
            gone, new = base - there, sorted(there - base - set(here))
            here = [i for i in here if i not in gone] + new
            self.store.set(favs={**favs, "games": here}, favsync={"base": sorted(there), "own": cid})
        add, drop = (set(here) & known) - there, there - set(here)
        # The base moves only by what we did ourselves, so a heart made elsewhere meanwhile is seen next time.
        if add:
            self._roms(conf, "POST", cid, add)
            there = there | add
            self._base(conf, cid, there)
        if drop:
            self._roms(conf, "DELETE", cid, drop)
            self._base(conf, cid, there - drop)

    def _base(self, conf, cid, ids):
        with self.store.lock:
            if self.on and self.store.get("romm") == conf:
                self.store.set(favsync={"base": sorted(ids), "own": cid})

    def fresh(self):
        """Before the favourites are shown: ask RomM, but never let a slow one hold up the page."""
        if self.on and time.monotonic() - self.last > 15:
            self.done.clear()
            self.wake.set()
            self.done.wait(1.5)

    def loop(self):
        self.wake.set()  # the first round right at the start
        while True:
            self.wake.wait(300)
            self.wake.clear()
            try:
                self.round()
            except Exception as e:  # noqa: BLE001 - one bad round must not end the job
                self.problem = "Something went wrong."
                print(f"Favourites: {type(e).__name__}: {e}", flush=True)
            self.done.set()
