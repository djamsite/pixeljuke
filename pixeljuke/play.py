"""Play: the games of RomM in the browser, with the player RomM itself carries (EmulatorJS).

The browser never talks to RomM: the game file and the player's own files come through here,
so the RomM token stays on this server and the page needs nothing from another address."""

import os
import re
import secrets
import threading
import time
import urllib.parse

from .library import natural
from .net import NetError, fetch, fetch_json

# Files of the player, as RomM keeps them under /assets/emulatorjs/data/
EMU_PATH = re.compile(r"(?:[A-Za-z0-9_-][A-Za-z0-9_.-]{0,80}/){0,3}[A-Za-z0-9_-][A-Za-z0-9_.-]{0,100}")
EMU_KINDS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".wasm": "application/wasm",
             ".data": "application/octet-stream", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf"}
EMU_MOST = 256 << 20
# Where a console runs when the browser can't, for the badge on each game
NATIVE = {"ngc": "Dolphin", "wii": "Dolphin", "ps2": "PCSX2", "dc": "Flycast", "naomi": "Flycast", "3ds": "Azahar", "n3ds": "Azahar", "wiiu": "Cemu",
          "switch": "Eden or Ryubing", "neo-geo-cd": "RetroArch (NeoCD)", "openbor": "OpenBOR", "psp": "PPSSPP", "saturn": "RetroArch (Beetle Saturn)"}
RECENT = 24
# Saves stay here, so a game saved on the phone carries on on the PC. A state is the whole machine, a save the game's own memory card.
SAVES = {"state": 96 << 20, "sram": 4 << 20}
# BIOS files the player looks for first, when RomM has several for a console
BIOS = {"neogeoaes": ["neogeo.zip"], "mame": ["neogeo.zip"], "arcade": ["neogeo.zip"], "segacd": ["bios_CD_U.bin", "bios_CD_E.bin", "bios_CD_J.bin"],
        "saturn": ["saturn_bios.bin", "sega_101.bin", "mpr-17933.bin"], "psx": ["scph5501.bin", "scph1001.bin", "scph7001.bin", "scph101.bin"], "gba": ["gba_bios.bin"]}
# The computer helper hands games to RetroBat: its names for the consoles the browser can't run
RETROBAT = {"ngc": "gamecube", "wii": "wii", "ps2": "ps2", "dc": "dreamcast", "naomi": "naomi", "3ds": "3ds", "n3ds": "3ds", "wiiu": "wiiu", "switch": "switch",
            "neo-geo-cd": "neogeocd", "openbor": "openbor", "psp": "psp", "saturn": "saturn"}
TICKET = 1800


class Play:
    def __init__(self, romm, store, folder):
        self.romm, self.store, self.folder = romm, store, folder
        self.lock = threading.Lock()  # one download of a player file at a time
        self.names = {}  # the file name of each game RomM told us about
        self.bios, self.pbp = {}, {}  # firmware RomM offered, by its number: (file name, game)
        self.tickets = {}  # one-time links for the computer helper: ticket -> (game, until)
        self.saves = folder.with_name("saves")

    # ----- the library -----
    def _url(self):
        conf = self.romm.store.get("romm")
        if not conf:
            raise NetError("Connect RomM first: Play uses its games.")
        return conf

    def _out(self, g):
        base = self.romm.url
        full = lambda p: f"{base}/{p}" if p else None  # noqa: E731
        return {"id": g["id"], "name": g["name"], "platform": g["platform"], "year": g["year"], "score": g["score"], "size": g["size"],
                "small": full(g.get("small") or g.get("cover")), "cover": full(g.get("cover")), "where": "browser" if g.get("core") else "device",
                "app": NATIVE.get(g.get("slug") or "", "an emulator on your device"), "link": f"{base}/rom/{g['id']}"}

    def shelf(self, platform, words, page, where, size=60):
        words = words.casefold().split()
        with self.romm.lock:
            lib = self.romm.lib
        count = {}
        for g in lib:
            count[g["platform"]] = count.get(g["platform"], 0) + 1
        rows = [g for g in lib if (not platform or g["platform"] == platform) and all(w in g["name"].casefold() for w in words)
                and (where != "browser" or g.get("core")) and (where != "device" or not g.get("core"))]
        rows.sort(key=lambda g: (-self.romm._rank(g), natural(g["name"])) if not words else natural(g["name"]))
        return {"total": len(rows), "more": len(rows) > page * size, "platforms": dict(sorted(count.items())), "browser": sum(1 for g in lib if g.get("core")),
                "items": [self._out(g) for g in rows[(page - 1) * size:page * size]]}

    def recent(self):
        with self.romm.lock:
            by = {g["id"]: g for g in self.romm.lib}
        return {"items": [{**self._out(by[r["id"]]), "at": r["at"]} for r in self.store.get("played_games", []) if r.get("id") in by]}

    def played(self, gid):
        if not isinstance(gid, int) or isinstance(gid, bool) or not self._find(gid):
            raise NetError("That game is not in RomM.")
        with self.store.lock:
            rows = [r for r in self.store.get("played_games", []) if r.get("id") != gid]
            self.store.set(played_games=[{"id": gid, "at": int(time.time())}, *rows][:RECENT])
        return {"ok": True}

    def _find(self, gid):
        with self.romm.lock:
            return next((g for g in self.romm.lib if g["id"] == gid), None)

    def game(self, gid):
        """What the player needs: which player, and the file to fetch."""
        g, conf = self._find(gid), self._url()
        if not g:
            return None
        home = urllib.parse.urlsplit(conf["url"])[:2]
        r = fetch_json(f"{conf['url']}/api/roms/{gid}", lambda u: urllib.parse.urlsplit(u)[:2] == home,
                       {"Authorization": f"Bearer {conf['token']}", "Accept": "application/json"}, 15, 8 << 20)
        name = r.get("fs_name") if isinstance(r, dict) else None
        if not isinstance(name, str) or not name or "/" in name or "\\" in name or len(name) > 300:
            raise NetError("RomM gave no file for this game.")
        files = r.get("files") if isinstance(r.get("files"), list) else []
        # A game of many files comes from RomM as one zip
        many = bool(r.get("has_multiple_files")) or len(files) > 1
        self.names[gid] = name
        file = name + ".zip" if many and not name.lower().endswith(".zip") else name
        core, slug = g.get("core"), g.get("slug") or ""
        # A PlayStation game packed for the PSP (an EBOOT .pbp): the PSP player can't run those, the PlayStation one can
        if core == "ppsspp" and name.lower().endswith(".pbp") and not many and self._ps1(gid):
            core, slug = "pcsx_rearmed", "psx"
        bios = self._bios(conf, r.get("platform_id"), slug, gid) if core else None
        return {**self._out(g), "core": core, "file": file, "rom": f"/media/rom/{gid}/{urllib.parse.quote(file)}", "bios": bios,
                "saves": self.saved(gid), "system": RETROBAT.get(g.get("slug") or "")}

    def _ps1(self, gid):
        """Whether a .pbp holds a PlayStation disc: its PSAR part then starts with PSISOIMG or PSTITLEIMG."""
        if gid not in self.pbp:
            def part(a, b):
                r = self.content(gid, f"bytes={a}-{b}")
                try:
                    return r.read(b - a + 1) if r else b""
                finally:
                    r and r.close()
            try:
                head = part(0, 39)
                at = int.from_bytes(head[36:40], "little") if head[:4] == b"\0PBP" and len(head) == 40 else 0
                self.pbp[gid] = bool(at) and part(at, at + 11).startswith((b"PSISOIMG", b"PSTITLEIMG"))
            except (NetError, OSError):
                return False
        return self.pbp[gid]

    def _bios(self, conf, pid, slug, gid):
        """The BIOS file for the console, when RomM has one and the token may read it. Otherwise the player goes without."""
        if not isinstance(pid, int):
            return None
        home = urllib.parse.urlsplit(conf["url"])[:2]
        try:
            rows = fetch_json(f"{conf['url']}/api/firmware?platform_id={pid}", lambda u: urllib.parse.urlsplit(u)[:2] == home,
                              {"Authorization": f"Bearer {conf['token']}", "Accept": "application/json"}, 15, 4 << 20)
        except NetError:
            return None
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), int) and isinstance(r.get("file_name"), str)] if isinstance(rows, list) else []
        want = BIOS.get(slug, [])
        pick = next((r for w in want for r in rows if r["file_name"].lower() == w.lower()), None) or (rows[0] if len(rows) == 1 else None)
        if not pick or "/" in pick["file_name"] or "\\" in pick["file_name"]:
            return None
        self.bios[pick["id"]] = pick["file_name"]
        return f"/media/bios/{pick['id']}/{urllib.parse.quote(pick['file_name'])}"

    def bios_file(self, fid):
        conf = self._url()
        name = self.bios.get(fid)
        if not name:
            return None
        home = urllib.parse.urlsplit(conf["url"])[:2]
        return fetch(f"{conf['url']}/api/firmware/{fid}/content/{urllib.parse.quote(name)}", lambda u: urllib.parse.urlsplit(u)[:2] == home,
                     {"Authorization": f"Bearer {conf['token']}"}, 60)

    # ----- saves -----
    def _save(self, gid, kind):
        return self.saves / str(gid) / f"{kind}.bin"

    def saved(self, gid):
        out = {}
        for kind in SAVES:
            try:
                out[kind] = int(self._save(gid, kind).stat().st_mtime)
            except OSError:
                out[kind] = None
        return out

    def keep(self, gid, kind, length, body):
        if kind not in SAVES or not self._find(gid):
            raise NetError("That game is not in RomM.")
        if not 0 < length <= SAVES[kind]:
            raise NetError("That save is too big.")
        where = self._save(gid, kind)
        where.parent.mkdir(parents=True, exist_ok=True)
        part = where.with_name(f"{kind}.{secrets.token_hex(4)}.part")
        try:
            with open(part, "wb") as f:
                left = length
                while left > 0 and (chunk := body.read(min(1 << 16, left))):
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                raise NetError("The save did not arrive whole.")
            os.replace(part, where)
        finally:
            part.unlink(missing_ok=True)
        return {"ok": True, "at": int(where.stat().st_mtime)}

    def save_file(self, gid, kind):
        where = self._save(gid, kind)
        return where if kind in SAVES and where.is_file() else None

    # ----- one-time links for the computer helper -----
    def ticket(self, gid):
        g = self._find(gid) if isinstance(gid, int) and not isinstance(gid, bool) else None
        if not g:
            raise NetError("That game is not in RomM.")
        if not self.names.get(gid):
            self.game(gid)
        now = time.time()
        self.tickets = {t: v for t, v in self.tickets.items() if v[1] > now}
        t = secrets.token_urlsafe(24)
        self.tickets[t] = (gid, now + TICKET)
        return {"ticket": t, "system": RETROBAT.get(g.get("slug") or "", g.get("slug") or ""), "file": self.names[gid]}

    def by_ticket(self, t):
        v = self.tickets.get(t)
        return v[0] if v and v[1] > time.time() else None

    def content(self, gid, rng):
        """The game file from RomM, opened. Range asks go on, so a big disc can start before it's all here."""
        conf = self._url()
        if not self._find(gid):
            return None
        home = urllib.parse.urlsplit(conf["url"])[:2]
        name = self.names.get(gid) or (self.game(gid) or {}) and self.names.get(gid)
        if not name:
            return None
        head = {"Authorization": f"Bearer {conf['token']}"}
        if rng and re.fullmatch(r"bytes=\d{0,18}-\d{0,18}", rng):
            head["Range"] = rng
        return fetch(f"{conf['url']}/api/roms/{gid}/content/{urllib.parse.quote(name)}", lambda u: urllib.parse.urlsplit(u)[:2] == home, head, 60)

    # ----- the player's own files, kept here after the first use -----
    def emu(self, path):
        if not EMU_PATH.fullmatch(path) or ".." in path:
            return None
        kind = EMU_KINDS.get(os.path.splitext(path)[1].lower())
        if not kind:
            return None
        conf = self._url()
        where = self.folder / re.sub(r"[^A-Za-z0-9_.-]", "_", self.romm.version or "x") / path
        if not where.is_file():
            with self.lock:
                if not where.is_file():
                    try:
                        self._fetch(conf["url"], path, where)
                    except NetError as e:
                        if getattr(e, "code", 0) == 404:
                            return None
                        raise
        return where, kind

    def _fetch(self, url, path, where):
        home = urllib.parse.urlsplit(url)[:2]
        where.parent.mkdir(parents=True, exist_ok=True)
        part = where.with_name(where.name + ".part")
        try:
            with fetch(f"{url}/assets/emulatorjs/data/{path}", lambda u: urllib.parse.urlsplit(u)[:2] == home, {}, 60) as r, open(part, "wb") as f:
                got = 0
                while chunk := r.read(1 << 16):
                    got += len(chunk)
                    if got > EMU_MOST:
                        raise NetError("That player file is too big.")
                    f.write(chunk)
            os.replace(part, where)
        finally:
            part.unlink(missing_ok=True)
