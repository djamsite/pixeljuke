"""The web server: who may ask what."""

import http.cookies
import ipaddress
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config
from .auth import DAYS, Auth, Denied
from .boxart import BoxArt
from .favsync import FavSync
from .folder import CONSOLES
from .freemusic import FreeMusic, text
from .library import Library, order
from .net import NetError
from .igdb import PICTURES, Igdb
from .radio import Radio
from .romm import Romm
from .lore import Lore
from .play import Play
from .walk import Walk
from .store import Store
from .uploads import MOST_SONG, Uploads

PAGES = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
         **{f"/{n}.js": (f"{n}.js", "text/javascript; charset=utf-8") for n in ("ui", "visuals", "console", "card", "bulk")},
         **{f"/fonts/{n}.woff2": (f"fonts/{n}.woff2", "font/woff2") for n in ("saira-latin-500-normal", "saira-latin-600-normal", "doto-latin-900-normal")},
         "/style.css": ("style.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml"),
         "/icon-192.png": ("icon-192.png", "image/png"), "/icon-512.png": ("icon-512.png", "image/png"),
         "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
         "/consoles/credits.md": ("consoles/CREDITS.md", "text/plain; charset=utf-8"),
         # Play: the player has its own page, with its own rules for scripts
         "/lore": ("lore.html", "text/html; charset=utf-8"), "/lore.js": ("lore.js", "text/javascript; charset=utf-8"), "/lore.css": ("lore.css", "text/css; charset=utf-8"),
         "/player": ("player.html", "text/html; charset=utf-8"), "/player.js": ("player.js", "text/javascript; charset=utf-8"), "/player.css": ("player.css", "text/css; charset=utf-8"),
         # Photos of the consoles, beside the game on the big screen
         **{f"/consoles/{p.name}": (f"consoles/{p.name}", "image/webp") for p in sorted((config.WEB / "consoles").glob("*.webp"))}}
COOKIE = "pixeljuke"
# The player (EmulatorJS, from RomM) builds its scripts in the browser and runs WebAssembly: only on its own page.
# Still nothing from another address.
# Lore shows its pages and files in a frame of its own; a page kept from a wiki may show the wiki's pictures, nothing more
FRAMES_LORE = "'self'"
LORE_FILE_CSP = ("default-src 'none'; img-src 'self' data: https://strategywiki.org https://*.strategywiki.org https://cdn.wikimg.net https://upload.wikimedia.org; "
                 "style-src 'unsafe-inline'; frame-ancestors 'self'")
PLAYER_CSP = ("default-src 'none'; script-src 'self' blob: 'wasm-unsafe-eval' 'unsafe-eval'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
              "font-src 'self' data:; connect-src 'self' blob: data:; media-src 'self' blob:; base-uri 'none'; form-action 'self'; frame-ancestors 'none';")


def _years(q):
    """from and to, two years such as 1985 and 1994, or None for any year."""
    a, b = (int(q[k]) if re.fullmatch(r"\d{4}", q.get(k, "")) else None for k in ("from", "to"))
    return (a or 1900, b or 2999) if a or b else None


class App:
    def __init__(self, data=None, music=None, games=None):
        data = data or config.DATA
        self.store = Store(data / "pixeljuke.json")
        self.auth = Auth(self.store)
        self.library = Library(notes=data / "songs.json", own=music or config.MUSIC, free=data / "free", up=data / "uploads")
        self.free = FreeMusic(data / "free", self.library)
        self.uploads = Uploads(data / "uploads", self.library)
        self.radio = Radio(self.store)
        self.romm = Romm(self.store, data / "romm.json", games or config.GAMES)
        self.igdb = Igdb(self.store, data / "igdb.json", self.romm)
        self.boxart = BoxArt(self.library, self.romm)
        self.favsync = FavSync(self.store, self.romm)
        self.walk = Walk(self.store, data / "youtube.json")
        self.play = Play(self.romm, self.store, data / "emu")
        self.lore = Lore(self.romm, data / "lore")

    def start(self):
        self.uploads.tidy()
        for job in (self.library.loop, self.free.loop, self.romm.loop, self.igdb.loop, self.favsync.loop, self.play.loop):
            threading.Thread(target=job, daemon=True).start()

    # What a signed-in person may read ...
    def read(self, path, q):
        if path == "/api/music":
            plays, favs = self.store.get("plays", {}), self.favs("albums")
            music, groups, names = self.library.snapshot(), self.store.get("groups", {}), self.store.get("names", {})
            art = self.boxart.all()
            music["folder"] = str(self.library.roots[0][1])
            for a in music["albums"]:
                a.update(plays=plays.get(a["id"], 0), fav=a["id"] in favs, group=groups.get(a["id"], a["group"]), name=names.get(a["id"], a["name"]), **art.get(a["id"], {}))
            music["albums"].sort(key=lambda a: order(a["name"]))
            return music
        if path == "/api/music/songs":
            return self.dressed(self.library.songs(self.favs("songs")[::-1]))
        if path == "/api/music/random":
            return self.dressed(self.library.random(years=_years(q)))
        if path == "/api/favs":
            self.favsync.fresh()
            return {k: self.favs(k) for k in ("albums", "songs", "games")}
        if m := re.fullmatch(r"/api/music/([0-9a-f]{20})", path):
            a = self.library.album(m[1])
            return a and {**a, **self.boxart.all().get(a["id"], {}), "group": self.store.get("groups", {}).get(a["id"], a["group"]), "name": self.store.get("names", {}).get(a["id"], a["name"])}
        if path == "/api/free/search":
            return self.free.search(q.get("q", ""), int(q["page"]) if q.get("page", "").isdecimal() else 1)
        if path == "/api/free/jobs":
            return self.free.status()
        if path == "/api/radio":
            return self.radio.list()
        if path == "/api/radio/search":
            return self.radio.search(q.get("q", ""))
        if path == "/api/videos/info":
            i = self.romm.info()
            if i["mode"] == "off" and self.igdb.on and self.store.get("consoles"):
                i["mode"] = "lists"  # no games of your own, only the lists of IGDB
            return {**i, "choices": list(CONSOLES.values()), "consoles": self.store.get("consoles", []), "walk": self.walk.on, "igdb": self.igdb.state, "favs": len(self.romm.ids() & set(self.favs("games"))), "favsync": self.favsync.on, "favproblem": self.favsync.problem}
        if path == "/api/videos":
            first = int(q["first"]) if re.fullmatch(r"-?\d{1,12}", q.get("first", "")) else None
            if q.get("only") in ("top", "missed"):
                return self.igdb.pick(q["only"], q.get("platform", ""), q.get("source", ""), first)
            return self.romm.pick(q.get("platform", ""), q.get("source", ""), only=set(self.favs("games")) if q.get("only") == "fav" else None, first=first, every=self.walk.on, years=_years(q))
        if m := re.fullmatch(r"/api/games/(\d{1,12})", path):
            return self.romm.facts(int(m[1]))
        if m := re.fullmatch(r"/api/games/(\d{1,12})/walk", path):
            game = self.romm.game(int(m[1]))
            return game and {"tube": self.walk.find(game, set(self.romm.dead())), "full": self.walk.on and self.walk.rest > time.time()}
        if path == "/api/play/games":
            page = int(q["page"]) if re.fullmatch(r"[1-9]\d{0,4}", q.get("page", "")) else 1
            return self.play.shelf(q.get("platform", "")[:60], q.get("q", "")[:60], page, q.get("where", ""))
        if path == "/api/play/recent":
            return self.play.recent()
        if path == "/api/play/game":
            return self.play.game(int(q["id"])) if re.fullmatch(r"[1-9]\d{0,11}", q.get("id", "")) else None
        if path == "/api/lore/games":
            page = int(q["page"]) if re.fullmatch(r"[1-9]\d{0,4}", q.get("page", "")) else 1
            return self.lore.shelf(q.get("platform", ""), q.get("q", "")[:60], page, q.get("which", ""))
        if path in ("/api/lore/game", "/api/lore/found", "/api/lore/comic"):
            if not re.fullmatch(r"[1-9]\d{0,11}", q.get("id", "")):
                return None
            gid = int(q["id"])
            return self.lore.game(gid) if path == "/api/lore/game" else self.lore.found(gid) if path == "/api/lore/found" else self.lore.comic(gid, q.get("item", ""))
        if path == "/api/games":
            page = int(q["page"]) if re.fullmatch(r"[1-9]\d{0,4}", q.get("page", "")) else 1
            if q.get("only") in ("top", "missed"):
                return self.igdb.shelf(q["only"], q.get("platform", ""), q.get("sort", ""), q.get("q", "")[:60], page)
            return self.romm.shelf(q.get("platform", ""), q.get("sort", ""), q.get("q", "")[:60], self.favs("games"), page, only=q.get("only") == "fav")
        return None

    def dressed(self, songs):
        art = self.boxart.all()
        return [{**s, **art.get(s["album"], {})} for s in songs]

    def favs(self, kind):
        return self.store.get("favs", {}).get(kind, [])

    def fav(self, kind, what, on):
        good = isinstance(what, int) and not isinstance(what, bool) and what > 0 if kind == "games" else kind in ("albums", "songs") and isinstance(what, str) and re.fullmatch(r"[0-9a-f]{20}", what)
        if not good:
            raise NetError("That cannot be a favourite.")
        with self.store.lock:
            have = [x for x in self.favs(kind) if x != what] + ([what] if on is True else [])
            if on is True and len(have) > 5000:
                raise NetError("5000 favourites is the most.")
            self.store.set(favs={**self.store.get("favs", {}), kind: have})
        if kind == "games":
            self.favsync.wake.set()

    def group(self, aid, name, title):
        if not isinstance(aid, str) or not self.library.album(aid):
            raise NetError("This album is not here any more.")
        with self.store.lock:
            self.store.set(groups={**self.store.get("groups", {}), aid: text(name, 60)})
            if isinstance(title, str):
                names = {k: v for k, v in self.store.get("names", {}).items() if k != aid}
                if (new := text(title, 120)) and new != self.library.album(aid)["name"]:
                    names[aid] = new
                self.store.set(names=names)  # an empty name brings the first one back

    def played(self, aid):
        if self.library.album(aid):
            with self.store.lock:
                plays = self.store.get("plays", {})
                self.store.set(plays={**plays, aid: plays.get(aid, 0) + 1})

    # ... and change.
    def change(self, path, b):
        if path.startswith("/api/lore/"):
            gid = b.get("id") if isinstance(b.get("id"), int) and 0 < b["id"] < 10**12 else 0
            if path == "/api/lore/keep":
                return self.lore.keep_wiki(gid, b.get("site"), b.get("title"))
            if path == "/api/lore/link":
                return self.lore.add_link(gid, b.get("url"), b.get("title"))
            if path == "/api/lore/remove":
                return self.lore.remove(gid, b.get("item"))
        if path == "/api/play/played":
            return self.play.played(b.get("id"))
        if path == "/api/play/ticket":
            return self.play.ticket(b.get("id"))
        if path == "/api/music/scan":
            self.library.scan(deep=b.get("deep") is True)
        elif path == "/api/music/played":
            self.played(b.get("id"))
        elif path == "/api/music/group":
            self.group(b.get("id"), b.get("group"), b.get("name"))
        elif path == "/api/fav":
            self.fav(b.get("kind"), b.get("id"), b.get("on"))
        elif path == "/api/up/new":
            return self.uploads.new(b.get("title"), b.get("by"), b.get("group"), b.get("src"), b.get("files"))
        elif path == "/api/up/remove":
            self.uploads.remove(b.get("id"))
        elif path == "/api/free/get":
            self.free.get(b.get("id"))
        elif path == "/api/free/remove":
            return {"ok": self.free.remove(b.get("id"))}
        elif path == "/api/radio/save":
            self.radio.save(b)
        elif path == "/api/radio/remove":
            self.radio.remove(b.get("id"))
        elif path == "/api/radio/played":
            self.radio.played(b.get("uuid"))
        elif path == "/api/videos/gone":
            self.romm.gone(b.get("tube"))
        elif path == "/api/youtube/connect":
            self.walk.connect(b.get("key"))
        elif path == "/api/youtube/forget":
            self.walk.forget()
        elif path == "/api/igdb/connect":
            self.igdb.connect(b.get("id"), b.get("secret"))
        elif path == "/api/igdb/consoles":
            self.igdb.pick_consoles(b.get("names"))
        elif path == "/api/igdb/forget":
            self.igdb.forget()
        elif path == "/api/romm/connect":
            self.romm.connect(b.get("url"), b.get("token"))
        elif path == "/api/romm/refresh":
            self.store.set(dead=[])
            self.romm.wake.set()
        elif path == "/api/romm/favs":
            self.favsync.start(b.get("token")) if b.get("on") is True else self.favsync.stop()
        elif path == "/api/romm/forget":
            self.romm.forget()
        else:
            return None
        return {"ok": True}


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, "reuse" would let a second copy take the same port without a word.
    allow_reuse_address = os.name != "nt"

    def __init__(self, address, app):
        self.app = app
        self.room = threading.BoundedSemaphore(120)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.room.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.room.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.room.release()

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def version_string(self):
        return "Pixeljuke"

    def log_message(self, *args):
        pass

    @property
    def app(self):
        return self.server.app

    def _token(self):
        try:
            jar = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        except http.cookies.CookieError:
            return ""
        return jar[COOKIE].value if COOKIE in jar else ""

    @property
    def who(self):
        """The visitor's address, for the brake on guessing. Behind your own proxy it is the last one that proxy wrote down."""
        chain = [x.strip() for x in ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",") if x.strip()]
        now = self.client_address[0]
        while chain and any(ipaddress.ip_address(now) in net for net in config.PROXY):
            try:
                now = str(ipaddress.ip_address(chain.pop()))
            except ValueError:
                break
        return now

    @property
    def secure(self):
        return config.HTTPS or self.headers.get("X-Forwarded-Proto") == "https"

    def _head(self, code, kind, length, extra=()):
        romm = self.app.romm.url
        if romm and self.secure and config.ROMM_HTTPS:
            romm = config.ROMM_HTTPS
        origin = "://".join(urllib.parse.urlsplit(romm)[:2]) if romm else ""
        inside = self.path.startswith(("/media/lore/", "/media/manual/"))  # shown inside the Lore page
        self.send_response(code)
        for k, v in (("Content-Type", kind), *([("Connection", "close")] if self.close_connection else []), *([("Content-Length", str(length))] if length is not None else []), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"),
                     ("X-Frame-Options", "SAMEORIGIN" if inside else "DENY"), # The logo may be shown on a start page like Homarr
                     ("Cross-Origin-Resource-Policy", "cross-origin" if self.path.startswith("/icon") else "same-origin"),
                     ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
                     # The player page stands alone, so a core may use threads (PSP needs them)
                     *([("Cross-Origin-Opener-Policy", "same-origin"), ("Cross-Origin-Embedder-Policy", "require-corp")] if self.path.startswith(("/player", "/emu/")) else []),
                     # Stations live anywhere, so sound may come from anywhere. Scripts only from here.
                     ("Content-Security-Policy", LORE_FILE_CSP + ("" if kind.startswith("application/pdf") else "; sandbox allow-popups allow-popups-to-escape-sandbox") if inside else
                      PLAYER_CSP + f" img-src 'self' data: blob: {origin}" if self.path.startswith(("/player", "/emu/")) else
                      "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; manifest-src 'self'; "
                      f"img-src 'self' {origin}{' ' + PICTURES if self.app.igdb.on else ''}; media-src http: https:; frame-src {FRAMES_LORE if self.path.startswith('/lore') else 'https://www.youtube-nocookie.com'}; "
                      "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"), *extra):
            self.send_header(k, v)
        self.end_headers()

    def _json(self, code, data, extra=()):
        text = json.dumps(data, ensure_ascii=False)
        if self.secure and config.ROMM_HTTPS and self.app.romm.url:
            text = text.replace(f'"{self.app.romm.url}/', f'"{config.ROMM_HTTPS}/')
        body = text.encode("utf-8", "replace")
        self._head(code, "application/json; charset=utf-8", len(body), (("Cache-Control", "no-store"), *extra))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _station(self, url):
        try:
            kind, sound = self.app.radio.open(url)
        except NetError as e:
            return self._json(502, {"error": str(e)})
        with sound:
            self.close_connection = True
            self._head(200, kind, None, (("Cache-Control", "no-store"),))
            try:
                while self.command != "HEAD" and (part := sound.read1(1 << 14)):
                    self.wfile.write(part)
            except OSError:
                pass  # one of both sides is gone

    def _rom(self, gid):
        """A game file: from RomM as it comes, or an arcade .7z made a .zip here."""
        local = self.app.play.local(gid)
        if local:
            return self._file(local, "application/zip", "private, no-store")
        return self._pipe(lambda: self.app.play.content(gid, self.headers.get("Range", "")))

    def _pipe(self, opener, kind="application/octet-stream"):
        """A file from RomM, passed on as it comes."""
        try:
            r = opener()
        except NetError as e:
            return self._json(502, {"error": str(e)})
        if r is None:
            return self._json(404, {"error": "Not found."})
        with r:
            size = r.headers.get("Content-Length")
            extra = [("Cache-Control", "private, no-store"), ("Accept-Ranges", "bytes")]
            if r.headers.get("Content-Range"):
                extra.append(("Content-Range", r.headers["Content-Range"]))
            self._head(r.status if r.status in (200, 206) else 200, kind, int(size) if size and size.isdigit() else None, extra)
            if size is None:
                self.close_connection = True
            try:
                while self.command != "HEAD" and (part := r.read(1 << 16)):
                    self.wfile.write(part)
            except OSError:
                self.close_connection = True

    def _file(self, path, kind, cache, start=0, length=None):
        try:
            f = open(path, "rb")
        except OSError:
            return self._json(404, {"error": "Not found."})
        with f:
            # A picture can be a part of a song file
            size = os.fstat(f.fileno()).st_size if length is None else length
            first, last, code, extra = 0, size - 1, 200, [("Accept-Ranges", "bytes"), ("Cache-Control", cache)]
            m = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", self.headers.get("Range", ""))
            if m and (m[1] or m[2]) and size:
                first = int(m[1]) if m[1] else max(0, size - int(m[2]))
                last = min(int(m[2]), last) if m[1] and m[2] else last
                if first > last:
                    return self._head(416, kind, 0, [("Content-Range", f"bytes */{size}")])
                code = 206
                extra.append(("Content-Range", f"bytes {first}-{last}/{size}"))
            left = last - first + 1
            self._head(code, kind, left, extra)
            if self.command == "HEAD":
                return
            f.seek(start + first)
            while left > 0 and (chunk := f.read(min(1 << 16, left))):
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        # Nobody needs a body here. Left unread, it would be taken for the next request, and behind a proxy
        # that next answer could go to somebody else.
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") != "0":
            self.close_connection = True
            return self._json(400, {"error": "Bad request."})
        url = urllib.parse.urlsplit(self.path)
        path = url.path
        if path in PAGES:
            return self._file(config.WEB / PAGES[path][0], PAGES[path][1], "no-cache")
        if path == "/healthz":
            return self._json(200, {"ok": True})
        if m := re.fullmatch(r"/media/ticket/([A-Za-z0-9_-]{20,64})(?:/[^/]{1,400})?", path):
            gid = self.app.play.by_ticket(m[1])
            return self._pipe(lambda: self.app.play.content(gid, self.headers.get("Range", ""))) if gid else self._json(404, {"error": "This link is too old. Press Play again."})
        signed = self.app.auth.valid(self._token())
        if path == "/api/state":
            return self._json(200, {"setup": self.app.auth.needs_setup, "signed": signed, "version": config.VERSION})
        if not signed:
            return self._json(401, {"error": "Sign in first."})
        if m := re.fullmatch(r"/media/(c?[0-9a-f]{20})", path):
            found = self.app.library.file(m[1])
            return self._file(*found[:2], "private, max-age=3600", *found[2:]) if found else self._json(404, {"error": "Not found."})
        if m := re.fullmatch(r"/media/game/([vp]\d{1,12})", path):
            found = self.app.romm.file(m[1])
            return self._file(*found, "private, max-age=3600") if found else self._json(404, {"error": "Not found."})
        if m := re.fullmatch(r"/media/rom/([1-9]\d{0,11})/[^/]{1,400}", path):
            return self._rom(int(m[1]))
        # An arcade set beside the game (its parent, the Neo Geo BIOS): the player fetches it by its bare name
        if (m := re.fullmatch(r"/([a-z0-9_]{1,40}\.zip)", path)) and (gid := self.app.play.by_file(m[1])):
            return self._rom(gid)
        if m := re.fullmatch(r"/media/manual/([1-9]\d{0,11})\.pdf", path):
            return self._pipe(lambda: self.app.lore.manual_file(int(m[1])), "application/pdf")
        if m := re.fullmatch(r"/media/lore/([1-9]\d{0,11})/([0-9a-f]{12})(?:/(\d{1,5}))?", path):
            found = self.app.lore.file(int(m[1]), m[2], m[3] or "")
            if not found:
                return self._json(404, {"error": "Not found."})
            if found[0] == "cbz":
                page = self.app.lore.comic_page(found[1], found[2])
                if not page:
                    return self._json(404, {"error": "Not found."})
                self._head(200, page[1], len(page[0]), [("Cache-Control", "private, max-age=86400")])
                return None if self.command == "HEAD" else self.wfile.write(page[0])
            return self._file(found[0], found[1], "private, no-store")
        if m := re.fullmatch(r"/media/bios/([1-9]\d{0,11})/[^/]{1,400}", path):
            return self._pipe(lambda: self.app.play.bios_file(int(m[1])))
        if m := re.fullmatch(r"/media/save/([1-9]\d{0,11})/(state|sram)", path):
            found = self.app.play.save_file(int(m[1]), m[2])
            return self._file(found, "application/octet-stream", "private, no-store") if found else self._json(404, {"error": "Not found."})
        if m := re.fullmatch(r"/emu/(.{1,300})", path):
            try:
                found = self.app.play.emu(m[1])
            except NetError as e:
                return self._json(502, {"error": str(e)})
            return self._file(*found, "private, max-age=604800, immutable") if found else self._json(404, {"error": "Not found."})
        if path == "/media/station":
            return self._station(urllib.parse.parse_qs(url.query, max_num_fields=2).get("url", [""])[0])
        self._answer(lambda: self.app.read(path, {k: v[0] for k, v in urllib.parse.parse_qs(url.query, max_num_fields=10).items()}))

    def do_POST(self):
        sizes = self.headers.get_all("Content-Length") or []
        length = int(sizes[0]) if len(sizes) == 1 and re.fullmatch(r"[0-9]{1,12}", sizes[0]) and not self.headers.get("Transfer-Encoding") else -1
        up = self.path.startswith("/api/up/file?")
        keep = self.path.startswith("/api/play/save?")
        lore = self.path.startswith("/api/lore/file?")
        # Another site cannot send this header, so it cannot press buttons in your name.
        if not 0 <= length <= (MOST_SONG if up else 96 << 20 if keep else 300 << 20 if lore else 16384) or self.headers.get("X-Pixeljuke") != "1" or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            self.close_connection = True
            return self._json(400, {"error": "Bad request."})
        if up:
            return self._upload(length)
        if keep:
            return self._keep(length)
        if lore:
            return self._lore(length)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._json(400, {"error": "Bad request."})
        path, auth, who = self.path, self.app.auth, self.who
        token = self._token()
        try:
            if path == "/api/setup":
                return self._sign(auth.setup(body.get("code"), body.get("password"), who))
            if path == "/api/login":
                return self._sign(auth.login(body.get("password"), who))
            if not auth.valid(token):
                raise Denied(401, "Sign in first.")
            if path == "/api/password":
                return self._sign(auth.change(body.get("old"), body.get("new"), who))
            if path == "/api/logout":
                auth.logout(token)
                return self._sign("", 0)
        except Denied as e:
            return self._json(e.code, {"error": str(e)})
        self._answer(lambda: self.app.change(path, body))

    def _upload(self, length):
        self.close_connection = True  # a refused file may still be on its way
        if not self.app.auth.valid(self._token()):
            return self._json(401, {"error": "Sign in first."})
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, max_num_fields=4).items()}
        self._answer(lambda: self.app.uploads.file(q.get("album"), q.get("name", ""), length, self.rfile) or {"ok": True})

    def _keep(self, length):
        self.close_connection = True  # a refused save may still be on its way
        if not self.app.auth.valid(self._token()):
            return self._json(401, {"error": "Sign in first."})
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, max_num_fields=4).items()}
        gid = int(q["id"]) if re.fullmatch(r"[1-9]\d{0,11}", q.get("id", "")) else 0
        self._answer(lambda: self.app.play.keep(gid, q.get("kind", ""), length, self.rfile))

    def _lore(self, length):
        self.close_connection = True
        if not self.app.auth.valid(self._token()):
            return self._json(401, {"error": "Sign in first."})
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query, max_num_fields=4).items()}
        gid = int(q["id"]) if re.fullmatch(r"[1-9]\d{0,11}", q.get("id", "")) else 0
        self._answer(lambda: self.app.lore.add_file(gid, q.get("name", ""), length, self.rfile))

    def _sign(self, token, age=DAYS * 86400):
        self._json(200, {"ok": True}, [("Set-Cookie", f"{COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict" + ("; Secure" if self.secure else ""))])

    def _answer(self, work):
        try:
            data = work()
        except NetError as e:
            return self._json(502, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - details go to the log, not to the browser
            print(f"{self.command} {self.path.split('?')[0]}: {type(e).__name__}: {e}", flush=True)
            return self._json(500, {"error": "Something went wrong."})
        self._json(404 if data is None else 200, {"error": "Not found."} if data is None else data)


def main():
    os.umask(0o077)  # what we write is for this program only
    config.DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.argv[1:] == ["reset-password"]:
        Store(config.DATA / "pixeljuke.json").set(password=None, sessions={})
        print("Password removed. The next start shows a new setup code.")
        return
    app = App()
    server = Server((config.HOST, config.PORT), app)
    app.start()
    print(f"Pixeljuke {config.VERSION} is ready on port {config.PORT}.", flush=True)
    if app.auth.code:
        print(f"First start. Setup code: {app.auth.code}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
