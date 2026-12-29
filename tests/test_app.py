import http.client
import io
import ipaddress
import json
import os
import pathlib
import socket
import tempfile
import urllib.parse
import threading
import unittest
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from pixeljuke import freemusic, net, radio, server
from pixeljuke.library import cover, shared, tidy, title
from pixeljuke.store import Store

PASS = "correct horse battery"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = pathlib.Path(tmp.name)
        self.music = self.tmp / "music"
        (self.music / "Band" / "First_Album").mkdir(parents=True)
        for n, data in (("02 - Second.mp3", b"B" * 10), ("01 First.mp3", bytes(range(100))), ("cover.jpg", b"J"), ("secret.txt", b"no")):
            (self.music / "Band" / "First_Album" / n).write_bytes(data)
        (self.tmp / "outside.mp3").write_bytes(b"private")
        self.app = server.App(self.tmp / "data", self.music)
        self.app.library.scan()
        self.srv = server.Server(("127.0.0.1", 0), self.app)
        threading.Thread(target=self.srv.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.cookie = ""

    def ask(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        h = {"Cookie": self.cookie, **({"X-Pixeljuke": "1"} if method == "POST" else {}), **(headers or {})}
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        if r.getheader("Set-Cookie") and r.status == 200:
            self.cookie = r.getheader("Set-Cookie").split(";")[0]
        return r, data

    def sign(self):
        r, _ = self.ask("POST", "/api/setup", {"code": self.app.auth.code, "password": PASS})
        self.assertEqual(r.status, 200)
        return r

    def album(self):
        return self.app.library.album(self.app.library.snapshot()["albums"][0]["id"])


class Door(Base):
    def test_nothing_without_signing_in(self):
        aid, tid = self.album()["id"], self.album()["tracks"][0]["id"]
        for p in ("music", f"music/{aid}", "free/search", "free/jobs", "radio", "radio/search", "videos", "videos/info", "games", "favs", "music/songs", "music/random"):
            self.assertEqual(self.ask("GET", "/api/" + p)[0].status, 401, p)
        for p in (f"/media/{tid}", f"/media/c{aid}", "/media/game/v1", "/media/station?url=x"):
            self.assertEqual(self.ask("GET", p)[0].status, 401, p)
        for p in ("music/scan", "music/played", "music/group", "videos/gone", "fav", "up/new", "up/remove", "up/file?album=x&name=a.mp3", "free/get", "free/remove", "radio/save", "radio/remove", "radio/played", "igdb/connect", "igdb/consoles", "igdb/forget", "romm/connect", "romm/favs", "romm/refresh", "romm/forget", "password", "logout"):
            self.assertEqual(self.ask("POST", "/api/" + p, {})[0].status, 401, p)

    def test_setup_needs_the_code_and_works_once(self):
        self.assertEqual(self.ask("POST", "/api/setup", {"code": "00000000", "password": PASS})[0].status, 403)
        self.assertEqual(self.ask("POST", "/api/setup", {"code": self.app.auth.code, "password": "short"})[0].status, 400)
        r = self.sign()
        self.assertIn("HttpOnly", r.getheader("Set-Cookie"))
        self.assertIn("SameSite=Strict", r.getheader("Set-Cookie"))
        self.assertEqual(self.ask("POST", "/api/setup", {"code": self.app.auth.code, "password": PASS + "2"})[0].status, 409)
        self.assertEqual(self.ask("GET", "/api/music")[0].status, 200)

    def test_guessing_is_stopped(self):
        self.sign()
        self.cookie = ""
        codes = [self.ask("POST", "/api/login", {"password": f"wrong {i}"})[0].status for i in range(6)]
        self.assertEqual(codes, [403] * 5 + [429])
        self.assertEqual(self.ask("POST", "/api/login", {"password": PASS})[0].status, 429)

    def test_password_change_signs_out_others_and_files_hold_no_password(self):
        self.sign()
        old = self.cookie
        self.assertEqual(self.ask("POST", "/api/password", {"old": "nope", "new": PASS + "!"})[0].status, 403)
        self.assertEqual(self.ask("POST", "/api/password", {"old": PASS, "new": PASS + "!"})[0].status, 200)
        self.assertNotEqual(self.cookie, old)
        self.assertEqual(self.ask("GET", "/api/music")[0].status, 200)
        self.assertEqual(self.ask("GET", "/api/music", headers={"Cookie": old})[0].status, 401)
        saved = (self.tmp / "data" / "pixeljuke.json").read_text()
        self.assertNotIn(PASS, saved)
        self.assertNotIn(self.cookie.split("=")[1], saved)

    def test_logout(self):
        self.sign()
        old = self.cookie
        self.ask("POST", "/api/logout", {})
        self.assertEqual(self.ask("GET", "/api/music", headers={"Cookie": old})[0].status, 401)

    def test_other_sites_cannot_press_buttons(self):
        self.sign()
        for h in ({"X-Pixeljuke": "0"}, {"Sec-Fetch-Site": "cross-site"}, {"Sec-Fetch-Site": "same-site"}, {"Content-Length": "999999"}, {"Content-Length": "-5"}):
            self.assertEqual(self.ask("POST", "/api/music/scan", {}, h)[0].status, 400, h)
        self.assertEqual(self.ask("POST", "/api/music/scan", [1])[0].status, 400)
        self.assertEqual(self.ask("GET", "/api/music/scan")[0].status, 404)

    def test_headers(self):
        r, _ = self.ask("GET", "/")
        csp = r.getheader("Content-Security-Policy")
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("unsafe", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")

    def test_damaged_settings_do_not_open_the_setup(self):
        f = self.tmp / "bad.json"
        f.write_text('{"password": {"sa')
        with self.assertRaises(ValueError):
            Store(f)


    def test_forgotten_password(self):
        self.sign()
        with mock.patch.object(server.config, "DATA", self.tmp / "data"), mock.patch.object(server.sys, "argv", ["x", "reset-password"]), mock.patch("builtins.print"):
            server.main()
        again = server.App(self.tmp / "data", self.music)
        self.assertTrue(again.auth.needs_setup and again.auth.code)
        self.assertFalse(again.auth.valid(self.cookie.split("=")[1]))


class Real(Base):
    def test_a_song_in_two_kinds_and_drawings_of_the_sound(self):
        box = self.music / "Box"
        for folder, names in {box: ["front scan.jpg", "back.jpg"], box / "Disc 1 (Red)": ["1.mp3", "1.flac", "1.png", "1_spectrogram.png", "2.mp3"], self.music / "Solo": ["a.mp3", "a.png"]}.items():
            folder.mkdir(exist_ok=True)
            for n in names:
                (folder / n).write_bytes(b"x")
        self.app.library.scan()
        got = {a["name"]: a for a in self.app.library.albums}
        a = got["Box"]
        self.assertEqual([self.app.library.file(t["id"])[0].rsplit("1 (Red)")[1][1:] for t in a["tracks"]], ["1.flac", "2.mp3"])
        self.assertTrue(self.app.library.file("c" + a["id"])[0].endswith("front scan.jpg"))
        self.assertFalse(got["Solo"]["cover"])
        for names, want in ((["01 back.jpg", "02 page.jpg", "a_thumb.jpg"], "02 page.jpg"), (["a_thumb.jpg", "disc.png"], "a_thumb.jpg"), (["back.jpg"], "back.jpg"), ([], None)):
            self.assertEqual(cover(names, ["1.mp3"]), (want, False))
        for n in ("Set/scan.jpg", "Set/Alone/1.mp3", "Set/CD 1/1.mp3"):
            (self.music / n).parent.mkdir(parents=True, exist_ok=True)
            (self.music / n).write_bytes(b"x")
        self.app.library.scan()
        got = {a["name"]: bool(a["cover"]) for a in self.app.library.albums}
        self.assertEqual((got["Set"], got["Alone"]), (True, False))


def flac(pic=b"", **tags):
    rows = [f"{k}={v}".encode() for k, v in tags.items()]
    text = b"\0\0\0\0" + len(rows).to_bytes(4, "little") + b"".join(len(r).to_bytes(4, "little") + r for r in rows)
    art = (3).to_bytes(4, "big") + (9).to_bytes(4, "big") + b"image/png" + bytes(20) + len(pic).to_bytes(4, "big") + pic
    return b"fLaC\x04" + len(text).to_bytes(3, "big") + text + b"\x86" + len(art).to_bytes(3, "big") + art + b"sound"


def mp3(pic=b"", **tags):
    rows = b"".join(k.encode() + (len(v.encode("utf-16")) + 1).to_bytes(4, "big") + b"\0\0\1" + v.encode("utf-16") for k, v in tags.items())
    if pic:
        rows += b"APIC" + (len(pic) + 14).to_bytes(4, "big") + b"\0\0" + b"\0image/png\0\3\0\0"[:14].ljust(14, b"\0") + pic
    n = len(rows) + 20
    return b"ID3\3\0\0" + bytes([n >> 21 & 127, n >> 14 & 127, n >> 7 & 127, n & 127]) + rows + bytes(20) + b"sound"


class Tags(Base):
    PNG = b"\x89PNG" + b"p" * 200

    def put(self, **files):
        for path, data in files.items():
            f = self.music / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)

    def test_songs_tell_names_discs_and_the_picture(self):
        self.put(**{"some-game-ost/Disc 1/b.flac": flac(self.PNG, ALBUM="Some Game (Disc 1)", ARTIST="Ann", TITLE="Start", TRACKNUMBER="1", DATE="1999-05-01"),
                    "some-game-ost/Disc 1/a.flac": flac(ALBUM="Some Game (Disc 1)", ARTIST="Ann", TITLE="Next", TRACKNUMBER="2/9", DATE="1999"),
                    "some-game-ost/Disc 2 (Red)/1.mp3": mp3(TALB="Some Game", TPE1="Bob", TIT2="End \u00e9", TRCK="1", TYER="1999")})
        lib = self.app.library
        lib.scan()
        self.assertEqual((lib.albums[1]["name"], lib.snapshot()["step"]), ("Some Game OST", (0, 5)))
        lib.learn()
        a = next(a for a in lib.albums if a["name"] == "Some Game")
        self.assertEqual((a["by"], a["year"], [(t["title"], t["disc"], t.get("by")) for t in a["tracks"]]), ("Ann", 1999, [("Start", "Disc 1", None), ("Next", "Disc 1", None), ("End \u00e9", "Disc 2 (Red)", "Bob")]))
        self.sign()
        r, d = self.ask("GET", "/media/c" + a["id"])
        self.assertEqual((r.status, r.getheader("Content-Type"), d), (200, "image/png", self.PNG))
        again = server.App(self.tmp / "data", self.music).library  # after a restart nothing is read again
        with mock.patch("pixeljuke.tags.read", side_effect=AssertionError):
            again.scan()
            again.learn()
        self.assertEqual(again.albums, lib.albums)

    def test_sync_sees_new_and_changed_songs(self):
        self.put(**{"x/1.mp3": mp3(self.PNG, TALB="Old")})
        lib = self.app.library
        lib.scan()
        lib.learn()
        self.put(**{"x/1.mp3": mp3(TALB="New name"), "y/2.mp3": mp3(TALB="Fresh")})
        self.sign()
        self.assertEqual(self.ask("POST", "/api/music/scan", {"deep": True})[0].status, 200)
        lib.learn()
        self.assertEqual([a["name"] for a in lib.albums], ["First Album", "Fresh", "New name"])

    def test_every_song_is_read(self):
        self.put(**{f"many/{n}.mp3": mp3(TIT2=f"Song {n}") for n in range(60)})  # ids of all kinds, also some that start with a c
        lib = self.app.library
        lib.scan()
        lib.learn()
        a = next(a for a in lib.albums if len(a["tracks"]) == 60)
        self.assertEqual([t["title"] for t in a["tracks"]], [f"Song {n}" for n in range(60)])

    def test_one_name_on_more_folders(self):
        self.put(**{f"Remix_Box/{y}/1.mp3": mp3(TALB="Mixes") for y in (2001, 2002)})
        self.app.library.scan()
        self.app.library.learn()
        self.assertEqual([a["name"] for a in self.app.library.albums], ["First Album", "Remix Box, 2001", "Remix Box, 2002"])

    def test_folder_names(self):
        for raw, want in (("some-game-ost", "Some Game OST"), ("F-Zero", "F-Zero"), ("Big_Box", "Big Box"), ("SomeGameOST", "Some Game OST"), ("somegameoriginalsoundtrack", "Somegame Original Soundtrack"), ("AC/DC".replace("/", "-"), "AC-DC")):
            self.assertEqual(tidy(raw), want)
        self.assertEqual(shared(["Big Fight 6 Beta", "Big Fight 6 - Theme"]), "Big Fight 6")
        self.assertEqual(shared(["A Game", "B Game"]), "")

    def test_a_name_of_your_own(self):
        self.sign()
        a = self.app.library.albums[0]
        for name, want in (("Mine", "Mine"), ("", "First Album")):
            self.assertEqual(self.ask("POST", "/api/music/group", {"id": a["id"], "group": "", "name": name})[0].status, 200)
            self.assertEqual(json.loads(self.ask("GET", "/api/music")[1])["albums"][0]["name"], want)

    def test_damaged_songs_do_no_harm(self):
        import random as r
        from pixeljuke import tags
        r.seed(5)
        atom = lambda n, d: (len(d) + 8).to_bytes(4, "big") + n + d  # noqa: E731
        m4a = atom(b"ftyp", b"M4A \0\0\0\0") + atom(b"moov", atom(b"udta", atom(b"meta", bytes(4) + atom(b"ilst", atom(b"\xa9alb", atom(b"data", bytes(8) + b"Pods")) + atom(b"covr", atom(b"data", bytes(8) + self.PNG))))))
        note = b"\x03vorbis" + flac(ALBUM="Ogg")[8:].split(b"\x86")[0]
        ogg = b"".join(b"OggS" + bytes(22) + bytes([1, len(p)]) + p for p in (b"\x01vorbis", note))
        f = self.tmp / "song"
        for good, name in ((flac(self.PNG, ALBUM="A"), "A"), (mp3(self.PNG, TALB="B"), "B"), (m4a, "Pods"), (ogg, "Ogg")):
            f.write_bytes(good)
            got = tags.read(f)
            self.assertEqual(got["album"], name)
            if name != "Ogg":
                self.assertEqual(good[got["pic"][0]:][:got["pic"][1]][:204], self.PNG)
            for _ in range(300):
                bad = bytearray(good[:r.randrange(4, len(good))])
                for _ in range(4):
                    bad[r.randrange(4, len(bad)) if len(bad) > 4 else 0] = r.randrange(256)
                f.write_bytes(bad)
                self.assertIsInstance(tags.read(f), dict)


class Boxes(Base):
    def test_albums_without_a_cover_get_the_box_of_their_game(self):
        from pixeljuke.boxart import Games
        g = [{"id": n, "name": n, "platform": p, "votes": v, "cover": "x", "small": "x"} for n, p, v in (
            ("Fist Four 2", "MAME", 9), ("Fist Four 2", "PlayStation", 1), ("Fist Four 3", "PlayStation", 5), ("Storm Force III", "Genesis", 1), ("Stormforce 5", "Saturn", 1), ("Voyage", "MAME", 1), ("Echo & Co", "NES", 1), ("Racer", "SNES", 1))]
        x = Games(g)
        name = lambda r: r and (r["name"], r["platform"])  # noqa: E731
        self.assertEqual(name(x.named("Fist Four 2 Strike Arranges")), ("Fist Four 2", "PlayStation"))
        self.assertEqual(name(x.named("Sound Express Vol. 5 ~ Storm Force V Original Sound Track")), ("Stormforce 5", "Saturn"))
        self.assertIsNone(x.named("Company Music Collection Vol. 9: Voyage"))
        self.assertEqual(name(x.named("Racer Original Soundtrack")), ("Racer", "SNES"))
        self.assertIsNone(x.named("Some Racer Boys"))
        self.assertEqual(name(x.series("Best of Storm Force IV")), ("Storm Force III", "Genesis"))
        self.assertEqual(name(x.sung(["One (Echo & Co)", "Two (Remix) (Echo and Co)", "Three (Racer)"])), ("Echo & Co", "NES"))

    def test_the_list_says_where_the_picture_is_from(self):
        (self.music / "Racer").mkdir()
        (self.music / "Racer" / "1.mp3").write_bytes(b"x")
        self.app.library.scan()
        self.sign()
        self.app.store.set(romm={"url": "http://romm.test", "token": "x"})
        self.app.romm.items = [{"id": 1, "name": "Racer", "platform": "SNES", "cover": "a/b.png", "small": None, "video": ""}]
        a = next(a for a in json.loads(self.ask("GET", "/api/music")[1])["albums"] if a["name"] == "Racer")
        self.assertEqual((a["art"], a["artof"]), ("http://romm.test/a/b.png", "Racer, SNES"))
        self.assertIn("art", json.loads(self.ask("GET", "/api/music/" + a["id"])[1]))
        self.app.romm.items = []
        self.assertNotIn("art", json.dumps(json.loads(self.ask("GET", "/api/music")[1])["albums"]).replace("start", ""))


class Https(Base):
    def test_behind_a_proxy(self):
        self.sign()
        self.app.store.set(romm={"url": "http://10.1.1.1:8080", "token": "x"})
        self.app.romm.items = [{"id": 1, "name": "First Album", "platform": "SNES", "cover": "a.png", "small": None, "video": ""}]
        (self.music / "First Album").mkdir()
        (self.music / "First Album" / "1.mp3").write_bytes(b"x")
        self.app.library.scan()
        with mock.patch.object(server.config, "ROMM_HTTPS", "https://romm.test"):
            for proto, want in (("https", "https://romm.test"), ("http", "http://10.1.1.1:8080")):
                r, d = self.ask("GET", "/api/music", headers={"X-Forwarded-Proto": proto})
                self.assertIn(f'"{want}/a.png"', d.decode())
                self.assertIn(f"img-src 'self' {want};", r.getheader("Content-Security-Policy"))

    def test_stations_through_us(self):
        import socketserver
        from http.server import BaseHTTPRequestHandler

        class Fake(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "audio/mpeg" if self.path == "/s" else "text/html")
                self.end_headers()
                self.wfile.write(b"sound" * 9)

            def log_message(self, *a):
                pass
        with socketserver.TCPServer(("127.0.0.1", 0), Fake) as s:
            threading.Thread(target=s.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{s.server_address[1]}/"
            ask = lambda p: self.ask("GET", "/media/station?url=" + url + p)  # noqa: E731
            self.assertEqual(ask("s")[0].status, 401)
            self.sign()
            self.assertEqual(ask("s")[0].status, 502)  # not in the list
            for p in "sx":
                self.app.radio.save({"name": p, "url": url + p})
            self.assertEqual(ask("s")[0].status, 502)  # inside the house
            with mock.patch.object(net, "_outside", socket.create_connection):
                r, d = ask("s")
                self.assertEqual((r.status, r.getheader("Content-Type"), d), (200, "audio/mpeg", b"sound" * 9))
                self.assertEqual(ask("x")[0].status, 502)  # no sound
            s.shutdown()
        for host in ("127.0.0.1", "192.168.1.2", "::1", "169.254.169.254", "localhost", "::ffff:10.0.0.1", "100.64.0.1", "0.0.0.0", "224.0.0.1"):
            with self.assertRaisesRegex(OSError, "inside the house", msg=host):
                net._outside((host, 80), 1)
        # A name that first leads outside and then into the house: the address that is used is the one that is checked
        with mock.patch.object(net.socket, "getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.1", 80))]), self.assertRaises(net.NetError):
            net.fetch("http://radio.example/", lambda u: True, outside=True)
        with self.assertRaises(net.NetError):
            net.fetch("file:///etc/passwd", net.web_url, outside=True)

    def test_the_brake_behind_a_proxy(self):
        self.sign()
        wrong = lambda ip: self.ask("POST", "/api/login", {"password": "wrong wrong wrong"}, {"X-Forwarded-For": ip})[0].status  # noqa: E731
        with mock.patch.object(server.config, "PROXY", [ipaddress.ip_network("127.0.0.1/32")]):
            self.assertEqual([wrong("9.9.9.9, 5.5.5.5") for _ in range(6)], [403] * 5 + [429])
            self.assertEqual(wrong("1.2.3.4, 5.5.5.5"), 429)  # only what the proxy itself wrote counts
            self.assertEqual(wrong("5.5.5.6"), 403)  # the others can still come in
        self.app.auth.failed.clear()
        self.assertEqual([wrong(f"5.5.5.{n}") for n in range(6)][-1], 429)  # no proxy named: nobody can make up an address

    def test_many_tries_at_once(self):
        self.sign()
        got = []
        some = [threading.Thread(target=lambda: got.append(self.ask("POST", "/api/login", {"password": "wrong wrong wrong"})[0].status)) for _ in range(12)]
        [t.start() for t in some], [t.join() for t in some]
        self.assertEqual(sorted(got), [403] * 5 + [429] * 7)

    def test_no_second_request_hidden_in_the_first(self):
        for head in ("Content-Length: 30", "Transfer-Encoding: chunked"):
            for how in ("GET / HTTP/1.1", "POST /api/login HTTP/1.1\r\nX-Pixeljuke: 1\r\nContent-Length: 2"):
                with socket.create_connection(("127.0.0.1", self.srv.server_port), 5) as s:
                    s.sendall(f"{how}\r\nHost: x\r\n{head}\r\n\r\nGET /healthz HTTP/1.1\r\nHost: x\r\n\r\n".encode())
                    d = b""
                    try:
                        while part := s.recv(9999):
                            d += part
                    except ConnectionError:
                        pass  # shut in our face is fine too
                self.assertLessEqual(d.count(b"HTTP/1.1 "), 1)
                self.assertNotIn(b" 200 ", d)


class Folder(Base):
    """Games without RomM."""

    def setUp(self):
        super().setUp()
        self.games = self.tmp / "games"
        for name, data in (("snes/videos/Racer (USA).mp4", b"clip"), ("snes/covers/Racer (USA).png", b"cover"), ("snes/screenshots/Racer (USA).png", b"screen"), ("snes/covers/Only Picture.png", b"x"),
                           ("My Box/Second-video.webm", b"two"), ("snes/readme.txt", b"no")):
            (self.games / name).parent.mkdir(parents=True, exist_ok=True)
            (self.games / name).write_bytes(data)
        (self.games / "snes" / "gamelist.xml").write_text('<?xml version="1.0"?><gameList><game><path>./Racer (USA).zip</path><name>Racer &amp; Friends</name><desc>Fast.</desc><rating>0.85</rating>'
                                                         "<releasedate>19920101T000000</releasedate><genre>Racing, Sport</genre><players>1-2</players></game></gameList>", encoding="utf-8")
        self.app = self.srv.app = server.App(self.tmp / "data", self.music, self.games)
        self.app.romm.refresh()

    def test_clips_from_a_folder(self):
        self.sign()
        d = json.loads(self.ask("GET", "/api/games?sort=name")[1])
        self.assertEqual([(g["name"], g["platform"], g["year"], g["score"], g["genres"]) for g in d["items"]],
                         [("Racer & Friends", "Super Nintendo Entertainment System", 1992, 85, ["Racing", "Sport"]), ("Second", "My Box", None, 0, [])])
        g = d["items"][0]
        self.assertEqual((self.ask("GET", g["clip"])[1], self.ask("GET", g["cover"])[1], self.ask("GET", g["clip"])[0].getheader("Content-Type")), (b"clip", b"cover", "video/mp4"))
        self.assertEqual(json.loads(self.ask("GET", f"/api/games/{g['id']}")[1])["about"], "Fast.")
        self.assertEqual(json.loads(self.ask("GET", "/api/videos/info")[1])["mode"], "folder")
        self.app.fav("games", g["id"], True)
        self.app.romm.refresh()
        self.assertEqual([x["name"] for x in self.app.read("/api/games", {"only": "fav"})["items"]], ["Racer & Friends"])  # the number stays the same
        self.assertEqual(self.ask("GET", "/media/game/v1")[0].status, 404)
        self.cookie = ""
        self.assertEqual(self.ask("GET", g["clip"])[0].status, 401)

    def test_a_list_that_wants_to_do_harm(self):
        for bad in ('<!DOCTYPE x [<!ENTITY a "b">]><gameList><game><path>Racer (USA).x</path><name>&a;</name></game></gameList>', "<gameList><game>", "\x00"):
            (self.games / "snes" / "gamelist.xml").write_text(bad, encoding="utf-8")
            self.app.romm.refresh()
            self.assertIn("Racer", [g["name"] for g in self.app.romm.items], bad)

    def test_only_the_lists(self):
        app = server.App(self.tmp / "data2", self.music, self.tmp / "none")
        info = lambda: app.read("/api/videos/info", {})  # noqa: E731
        self.assertEqual(info()["mode"], "off")
        app.store.set(igdb={"id": "i" * 30, "secret": "s" * 30})
        for bad in ([], ["Nothing"], "NES", None):
            with self.assertRaises(net.NetError):
                app.igdb.pick_consoles(bad)
        app.igdb.pick_consoles(["Game Boy", "junk"])
        self.assertEqual((info()["mode"], info()["consoles"]), ("lists", ["Game Boy"]))
        row = {"id": 7, "name": "Tetris", "total_rating_count": 90, "videos": [{"video_id": "v" * 11}]}
        with mock.patch.object(app.igdb, "_ask", lambda what, q: [{"id": 33, "name": "Game Boy"}] if what == "platforms" else [row]):
            self.assertTrue(app.igdb.refresh())
        for only in ("top", "missed"):
            self.assertEqual([(g["name"], g["have"]) for g in app.read("/api/games", {"only": only})["items"]], [("Tetris", False)])
            self.assertEqual([g["tube"] for g in app.read("/api/videos", {"only": only})], ["v" * 11])


class Bulk(Base):
    def test_a_folder_sent_twice_is_sent_once(self):
        up, mp3 = self.app.uploads, b"ID3" + b"x" * 50
        new = lambda size=53: up.new("Album", "", "Band", "Music/Band/Album", [["1.mp3", size]])  # noqa: E731
        a = new()
        self.assertEqual(new()["id"], a["id"])  # stopped before the first song
        up.file(a["id"], "1.mp3", 53, io.BytesIO(mp3))
        self.assertEqual(new(), {"id": a["id"], "have": {"1.mp3": 53}})
        up.known = None  # after a restart
        self.assertEqual(new()["id"], a["id"])
        self.assertNotEqual(new(99)["id"], a["id"])  # another folder with the same name
        self.app.library.scan()
        got = [x for x in self.app.library.snapshot()["albums"] if x["kind"] == "up"]
        self.assertEqual([(x["name"], x["group"], x["count"]) for x in got], [("Album", "Band", 1)])
        up.remove(a["id"])
        self.assertNotEqual(new()["id"], a["id"])

    def test_the_room_is_counted(self):
        up, mp3 = self.app.uploads, b"ID3" + b"x" * 50
        ref = up.new("Album", "")["id"]
        up.file(ref, "1.mp3", 53, io.BytesIO(mp3))
        used = up.used
        with self.assertRaises(net.NetError):
            up.file(ref, "2.mp3", 53, io.BytesIO(b"no music here" * 9))
        self.assertEqual(up.used, used)
        with mock.patch.object(server.config, "UPLOAD_GB", 0), self.assertRaisesRegex(net.NetError, "0 GB"):
            up.file(ref, "2.mp3", 53, io.BytesIO(mp3))
        self.assertEqual(up.used, used)


class Music(Base):
    def test_albums(self):
        a = self.album()
        self.assertEqual((a["name"], [t["title"] for t in a["tracks"]], bool(a["cover"])), ("First Album", ["First", "Second"], True))

    def test_groups_come_from_the_folder_above_or_from_you(self):
        cd = self.music / "Game_Boy" / "Big Box" / "CD 1"
        cd.mkdir(parents=True)
        (cd / "a.mp3").write_bytes(b"x")
        self.app.library.scan()
        self.sign()
        group = lambda: {a["name"]: a["group"] for a in json.loads(self.ask("GET", "/api/music")[1])["albums"]}  # noqa: E731
        self.assertEqual(group(), {"Big Box": "Game Boy", "First Album": "Band"})
        aid = self.app.library.snapshot()["albums"][1]["id"]
        self.assertEqual(self.ask("POST", "/api/music/group", {"id": aid, "group": " Dreamcast "})[0].status, 200)
        self.assertEqual(self.ask("POST", "/api/music/group", {"id": "x", "group": "y"})[0].status, 502)
        self.assertEqual((group()["First Album"], json.loads(self.ask("GET", "/api/music/" + aid)[1])["group"]), ("Dreamcast",) * 2)

    def test_random_covers_the_whole_library(self):
        (self.music / "Other").mkdir()
        (self.music / "Other" / "x.mp3").write_bytes(b"x")
        self.app.library.scan()
        self.sign()
        songs = json.loads(self.ask("GET", "/api/music/random")[1])
        self.assertEqual((sorted(s["title"] for s in songs), len({s["album"] for s in songs})), (["First", "Second", "x"], 2))
        self.assertEqual(len(self.app.library.random(2)), 2)

    def test_titles(self):
        for raw, want in (("01 - Theme.mp3", "Theme"), ("1-04 Boss_Fight.flac", "Boss Fight"), ("1942.mp3", "1942"), ("99 Luftballons.mp3", "Luftballons"), ("2064 Read Only.ogg", "2064 Read Only")):
            self.assertEqual(title(raw), want)

    def test_ranges(self):
        self.sign()
        p = "/media/" + self.album()["tracks"][0]["id"]
        full = bytes(range(100))
        for rng, code, want in ((None, 200, full), ("bytes=0-", 206, full), ("bytes=10-19", 206, full[10:20]), ("bytes=-5", 206, full[-5:]), ("bytes=90-500", 206, full[90:]), ("bytes=100-", 416, b""), ("bytes=x", 200, full)):
            r, d = self.ask("GET", p, headers={"Range": rng} if rng else {})
            self.assertEqual((r.status, d), (code, want), rng)

    def test_paths_from_outside_never_work(self):
        self.sign()
        for p in ("/media/../../outside.mp3", "/media/%2e%2e%2foutside.mp3", "/..%2f..%2fpixeljuke.json", "/../data/pixeljuke.json", "/server.py", "/media/" + "0" * 20, "/api/music/..", "//etc/passwd"):
            self.assertEqual(self.ask("GET", p)[0].status, 404, p)

    def test_links_out_of_the_folder_are_ignored(self):
        try:
            os.symlink(self.tmp / "outside.mp3", self.music / "Band" / "First_Album" / "03 link.mp3")
        except OSError:
            self.skipTest("this PC does not allow links")
        self.app.library.scan()
        self.assertEqual(len(self.album()["tracks"]), 2)


class Uploading(Base):
    def send(self, ref, name, body, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_port, timeout=10)
        c.request("POST", "/api/up/file?" + urllib.parse.urlencode({"album": ref, "name": name}), body, {"Cookie": self.cookie, "X-Pixeljuke": "1", **headers})
        r = c.getresponse()
        r.read()
        c.close()
        return r.status

    def test_album_from_the_browser(self):
        self.sign()
        ref = json.loads(self.ask("POST", "/api/up/new", {"title": " My <i>Mix</i> ", "by": "Me"})[1])["id"]
        self.assertEqual([self.send(ref, n, b) for n, b in (("02 Two.mp3", b"ID3xx"), ("../../../evil.mp3", b"\xff\xfbxx"), ("art.png", b"\x89PNG\r\n\x1a\nx"))], [200] * 3)
        self.app.library.scan()
        a = next(a for a in self.app.library.snapshot()["albums"] if a["kind"] == "up")
        self.assertEqual((a["name"], a["by"], a["ref"], bool(a["cover"]), a["count"]), ("My <i>Mix</i>", "Me", ref, True, 2))
        self.assertEqual(sorted(p.name for p in (self.tmp / "data" / "uploads" / ref).iterdir()), ["0001.mp3", "0002.mp3", "cover.png", "info.json"])
        self.assertEqual(self.ask("POST", "/api/up/remove", {"id": ref})[0].status, 200)
        self.assertFalse((self.tmp / "data" / "uploads" / ref).exists())

    def test_refused_files_leave_nothing(self):
        self.sign()
        ref = self.app.uploads.new("x", "")["id"]
        for name, body in (("a.html", b"<script>"), ("a.mp3", b"<script>"), ("a.exe", b"MZ"), ("a", b"ID3"), ("a.svg", b"<svg>"), ("a.wav", b"RIFF1234WEBP"), ("a.mp3", b"")):
            self.assertEqual(self.send(ref, name, body), 502, name)
        for bad in ("../" + ref, "0" * 16, "", ".."):
            self.assertEqual(self.send(bad, "a.mp3", b"ID3"), 502)
            self.assertEqual(self.ask("POST", "/api/up/remove", {"id": bad})[0].status, 502)
        self.assertEqual(self.send(ref, "a.mp3", b"ID3", **{"X-Pixeljuke": "0"}), 400)
        self.assertEqual(self.send(ref, "a.mp3", b"ID3", **{"Sec-Fetch-Site": "cross-site"}), 400)
        self.assertEqual([p.name for p in (self.tmp / "data" / "uploads" / ref).iterdir()], ["info.json"])
        self.app.uploads.tidy()
        self.assertFalse((self.tmp / "data" / "uploads" / ref).exists())

    def test_favourites_and_plays(self):
        self.sign()
        a = self.album()
        t = a["tracks"][1]["id"]
        for kind, what in (("albums", a["id"]), ("songs", t), ("games", 7)):
            self.assertEqual(self.ask("POST", "/api/fav", {"kind": kind, "id": what, "on": True})[0].status, 200)
        for kind, what in (("albums", 5), ("songs", "../x"), ("games", "7"), ("games", True), ("password", "x"), (None, None), ([], 1)):
            self.assertIn(self.ask("POST", "/api/fav", {"kind": kind, "id": what, "on": True})[0].status, (500, 502))
        self.ask("POST", "/api/music/played", {"id": a["id"]})
        self.ask("POST", "/api/music/played", {"id": "nothing"})
        (m,) = json.loads(self.ask("GET", "/api/music")[1])["albums"]
        self.assertEqual((m["fav"], m["plays"]), (True, 1))
        self.assertEqual([s["title"] for s in json.loads(self.ask("GET", "/api/music/songs")[1])], ["Second"])
        self.ask("POST", "/api/fav", {"kind": "songs", "id": t, "on": False})
        self.assertEqual(json.loads(self.ask("GET", "/api/favs")[1]), {"albums": [a["id"]], "songs": [], "games": [7]})


class Free(Base):
    def test_licences(self):
        ok = {"http://creativecommons.org/licenses/by/3.0/": "CC BY 3.0", "https://creativecommons.org/licenses/by-sa/4.0/deed.en": "CC BY-SA 4.0", "http://creativecommons.org/publicdomain/zero/1.0/": "CC0 1.0"}
        for u, n in ok.items():
            self.assertEqual(freemusic.licence(u)["name"], n)
        for u in ("http://creativecommons.org/licenses/by-nc/3.0/", "http://creativecommons.org/licenses/by-nd/4.0/", "http://creativecommons.org/licenses/by-nc-sa/3.0/", "https://evil.example/creativecommons.org/licenses/by/3.0/",
                  "javascript:alert(1)//creativecommons.org/licenses/by/3.0/", "http://creativecommons.org/publicdomain/mark/1.0/", None, ["x"]):
            self.assertIsNone(freemusic.licence(u), u)

    def test_only_the_archive(self):
        for u in ("https://archive.org/x", "https://ia800.us.archive.org/x"):
            self.assertTrue(freemusic.allowed(u))
        for u in ("http://archive.org/x", "https://archive.org.evil.example/", "https://evilarchive.org/", "https://127.0.0.1/", "https://archive.org@evil.example/", "file:///etc/passwd", "https://archive.org:8443/"):
            self.assertFalse(freemusic.allowed(u), u)

    def info(self, **meta):
        return {"metadata": {"title": "Loud <b>Bits</b>", "creator": ["Ann", "Bo"], "licenseurl": "http://creativecommons.org/licenses/by/4.0/", **meta},
                "files": [{"name": "../../evil 01_Up.mp3", "size": "5", "title": "Up"}, {"name": "02_Down.mp3", "size": "5"}, {"name": "x_64kb.mp3", "size": "5"}, {"name": "cover.png", "size": "3"}]}

    def load(self, info, body=b"12345"):
        with mock.patch.object(freemusic, "fetch_json", return_value=info), mock.patch.object(freemusic, "fetch", side_effect=lambda u, *a, **k: io.BytesIO(b"PNG" if u.endswith("png") else body)):
            self.app.free._download("album1")
        self.app.library.scan()

    def test_download_keeps_credits_and_our_own_file_names(self):
        self.load(self.info())
        folder = self.tmp / "data" / "free" / "album1"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["001.mp3", "002.mp3", "cover.png", "credits.json"])
        a = next(self.app.library.album(x["id"]) for x in self.app.library.snapshot()["albums"] if x["kind"] == "free")
        self.assertEqual((a["name"], a["by"], [t["title"] for t in a["tracks"]], a["credits"]["licence"]["name"]), ("Loud <b>Bits</b>", "Ann, Bo", ["Up", "Down"], "CC BY 4.0"))
        self.assertTrue(self.app.free.remove("album1"))
        self.assertFalse(folder.exists())

    def test_refused_and_broken_downloads_leave_nothing(self):
        cases = ((self.info(licenseurl="http://creativecommons.org/licenses/by-nc/4.0/"), b"12345"), (self.info(), b"123"), (self.info(), b"x" * (2 << 20)))
        for info, body in cases:
            with self.assertRaises(net.NetError):
                self.load(info, body)
            free = self.tmp / "data" / "free"
            self.assertEqual(list(free.iterdir()) if free.exists() else [], [])

    def test_ids(self):
        for bad in ("../x", "..", "a/b", "", None, ".part-x", "a" * 200):
            with self.assertRaises(net.NetError):
                self.app.free.get(bad)
            self.assertFalse(self.app.free.remove(bad))


class Stations(Base):
    def test_only_web_addresses(self):
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "ftp://x/y", "http://", "http://u:p@host/", "http://a b/", "data:audio/mp3,x", "http://h:99999/", None, 5):
            with self.assertRaises(net.NetError):
                self.app.radio.save({"name": "x", "url": bad})
        self.app.radio.save({"name": " My  Station ", "url": "http://radio.example:8000/live", "home": "javascript:alert(1)"})
        self.app.radio.save({"name": "Again", "url": "http://radio.example:8000/live"})
        (s,) = self.app.radio.list()
        self.assertEqual((s["name"], s["home"]), ("My Station", ""))
        self.app.radio.remove(s["id"])
        self.assertEqual(self.app.radio.list(), [])

    def test_search_skips_what_a_browser_cannot_play(self):
        rows = [{"name": "A", "url_resolved": "https://a.example/s", "codec": "MP3", "bitrate": 128, "country": "Ireland"}, {"name": "B", "url_resolved": "https://b.example/s", "codec": "MP3", "hls": 1}, {"name": "C", "url_resolved": "javascript:x", "codec": "MP3"}, {"name": "D", "url_resolved": "https://d.example/", "codec": "UNKNOWN"}]
        with mock.patch.object(radio, "ask", return_value=rows):
            self.assertEqual([(s["name"], s["about"]) for s in self.app.radio.search("x")], [("A", "Ireland, 128 kbit/s")])


class FakeRomm(BaseHTTPRequestHandler):
    seen, move = [], ""
    lists, down, readonly = {}, False, False  # the collections; 9 belongs to somebody else

    def _say(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _list(self, i):
        c = FakeRomm.lists[i]
        return {"id": i, "name": c["name"], "is_favorite": c["fav"], "is_public": c["public"], "rom_ids": sorted(c["roms"])}

    def _write(self):
        FakeRomm.seen.append((self.server.server_port, f"{self.command} {self.path}", self.headers.get("Authorization")))
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if FakeRomm.move:
            self.send_response(302)
            self.send_header("Location", FakeRomm.move)
            self.end_headers()
        elif FakeRomm.down:
            self._say(500, {})
        elif FakeRomm.readonly:
            self._say(403, {})
        elif self.path.startswith("/api/collections?"):
            FakeRomm.lists[20] = {"name": urllib.parse.parse_qs(body.decode())["name"][0], "fav": "is_favorite=true" in self.path, "public": False, "roms": set()}
            self._say(200, self._list(20))
        else:
            i, ids = int(self.path.split("/")[3]), set(json.loads(body)["rom_ids"])
            if i == 9:
                return self._say(403, {})
            c = FakeRomm.lists[i]
            c["roms"] = c["roms"] | ids if self.command == "POST" else c["roms"] - ids
            self._say(200, self._list(i))

    do_POST = do_DELETE = _write

    def log_message(self, *a):
        pass

    def do_GET(self):
        FakeRomm.seen.append((self.server.server_port, self.path, self.headers.get("Authorization")))
        if FakeRomm.move:
            self.send_response(302)
            self.send_header("Location", FakeRomm.move)
            self.end_headers()
            return
        if self.path == "/api/collections":
            return self._say(500, {}) if FakeRomm.down else self._say(200, [self._list(i) for i in FakeRomm.lists])
        if self.path == "/api/roms/1":
            body = json.dumps({"platform_display_name": "Game Boy", "summary": "Blocks fall.", "fs_size_bytes": 32768, "path_manual": "../x", "merged_screenshots": ["roms/1/1/s/0.jpg", None],
                               "metadatum": {"developers": ["Maker"], "first_release_date": 613094400000}, "igdb_metadata": {"similar_games": [{"name": "trailer"}, {"name": "Not here"}], "aggregated_rating": 91.2, "age_ratings": [{"rating": "3", "category": "PEGI"}]},
                               "ss_metadata": {"fanart_path": "roms/1/1/fanart.png", "fanart_url": "https://x.example/?devpassword=hunter2"}}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        rows = [{"id": 1, "name": "Tetris", "platform_display_name": "Game Boy", "path_video": "roms/1/1/video/my video.mp4", "path_cover_large": "/assets/romm/c.png?ts=2026-01-01 1:1", "metadatum": {"first_release_date": 613094400000, "genres": ["Puzzle"], "average_rating": 88.4, "player_count": "1-2"}},
                {"id": 2, "name": "Trailer", "platform_display_name": "NES", "youtube_video_id": "abcdefghijk"}, {"id": 3, "name": "None"}, {"id": 4, "name": "Bad", "path_video": "../../etc/passwd", "youtube_video_id": "x\"><script>"}]
        body = json.dumps({"items": rows if "offset=0" in self.path else [], "total": 4}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Games(Base):
    def setUp(self):
        super().setUp()
        FakeRomm.seen, FakeRomm.move, FakeRomm.down, FakeRomm.readonly = [], "", False, False
        FakeRomm.lists = {9: {"name": "Pixeljuke favourites", "fav": False, "public": True, "roms": {3}}, 5: {"name": "Mine", "fav": False, "public": False, "roms": {1}}, 7: {"name": "Favorites", "fav": True, "public": False, "roms": {1}}, 6: {"name": "Pixeljuke favourites", "fav": False, "public": False, "roms": {2, 40}}}
        self.other = []
        for _ in range(2):
            s = HTTPServer(("127.0.0.1", 0), FakeRomm)
            threading.Thread(target=s.serve_forever, args=(0.02,), daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)
            self.other.append(s.server_port)
        self.url = f"http://127.0.0.1:{self.other[0]}"

    def test_games(self):
        self.app.romm.connect(self.url + "/", "secret-token-1")
        self.app.romm.refresh()
        i = self.app.romm.info()
        self.assertEqual((i["state"], i["videos"], i["platforms"]), ("ready", 2, {"Game Boy": 1, "NES": 1}))
        (g,) = self.app.romm.pick("", "own")
        self.assertEqual((g["video"], g["cover"], g["year"]), (f"{self.url}/assets/romm/resources/roms/1/1/video/my%20video.mp4", f"{self.url}/assets/romm/c.png", 1989))
        self.assertEqual([g["name"] for g in self.app.romm.pick("", "youtube")], ["Trailer"])
        self.assertEqual((g["score"], g["players"]), (88, "1-2"))
        shelf = lambda *a: [g["name"] for g in self.app.romm.shelf(*a, 1)["items"]]  # noqa: E731
        self.assertEqual((shelf("", "", "", []), shelf("NES", "name", "", []), shelf("", "", "tetr", []), [g["name"] for g in self.app.romm.shelf("", "added", "", [2], 1, only=True)["items"]]), (["Tetris", "Trailer"], ["Trailer"], ["Tetris"], ["Trailer"]))
        self.assertEqual(([g["id"] for g in self.app.romm.pick("", "own", first=2)], [g["id"] for g in self.app.romm.pick("", "own", only={2})]), ([2, 1], []))
        self.assertEqual(self.app.romm.shelf("Game Boy", "best", "", [1, 2], 1, only=True)["platforms"], {"Game Boy": 1, "NES": 1})
        for t in ("abcdefghijk", "bad id", None):
            self.app.romm.gone(t)
        self.assertEqual((self.app.romm.dead(), self.app.romm.pick("", "youtube")), (["abcdefghijk"], []))
        self.sign()
        for p in ("videos", "videos/info", "state", "games"):
            self.assertNotIn(b"secret-token-1", self.ask("GET", "/api/" + p)[1])
        f = self.app.romm.facts(1)
        self.assertEqual((f["dev"], f["age"], f["critics"], f["date"], f["rank"], f["of"], [g["id"] for g in f["like"]]), (["Maker"], ["PEGI 3"], 91, "1989-06-06", 1, 1, [2]))
        self.assertEqual((f["shots"], f["art"], f["manual"]), ([f"{self.url}/assets/romm/resources/roms/1/1/s/0.jpg"], f"{self.url}/assets/romm/resources/roms/1/1/fanart.png", None))
        self.assertNotIn("devpassword", json.dumps(f))
        self.assertNotIn("secret-token", json.dumps(f))
        asked = len(FakeRomm.seen)
        self.assertEqual((self.app.romm.facts(1), self.app.romm.facts(99), len(FakeRomm.seen)), (f, None, asked))
        self.app.romm.forget()
        self.assertIsNone(self.app.romm.facts(1))
        self.assertEqual((self.app.romm.info()["state"], self.app.romm.pick("", "")), ("off", []))
        self.assertNotIn("secret-token-1", (self.tmp / "data" / "pixeljuke.json").read_text())

    def pair(self):
        self.app.romm.connect(self.url, "secret-token-1")
        self.app.romm.refresh()
        self.app.fav("games", 1, True)

    def both(self, i=6):
        self.app.favsync.round()
        return self.app.favs("games"), sorted(FakeRomm.lists[i]["roms"])

    def test_favourites_go_both_ways(self):
        self.pair()
        self.app.favsync.round()
        self.assertFalse(any("collections" in p for _, p, _ in FakeRomm.seen))  # off until somebody asks for it
        self.app.favsync.start("secret-token-2")
        self.assertEqual(self.app.store.get("romm")["token"], "secret-token-2")
        self.assertEqual(self.both(), ([1, 2, 40], [1, 2, 40]))  # joined, nothing lost
        self.app.fav("games", 2, False)
        self.assertEqual(self.both(), ([1, 40], [1, 40]))
        FakeRomm.lists[6]["roms"] = {2, 40}  # in RomM: 1 off, 2 on
        self.app.favsync.start()  # Sync now
        self.assertEqual(self.both(), ([40, 2], [2, 40]))
        FakeRomm.down = True  # changes made while RomM is away wait for it
        self.app.fav("games", 1, True)
        self.app.fav("games", 40, False)
        self.app.favsync.round()
        self.assertIn("500", self.app.favsync.problem)
        self.assertEqual(self.app.favs("games"), [2, 1])
        FakeRomm.down = False
        self.assertEqual((self.both(), self.app.favsync.problem), (([2, 1], [1, 2]), ""))
        self.assertEqual((FakeRomm.lists[9]["roms"], FakeRomm.lists[5]["roms"], FakeRomm.lists[7]["roms"]), ({3}, {1}, {1}))  # not our lists
        FakeRomm.lists[6]["name"] = "Renamed"
        self.assertEqual(self.both(), ([2, 1], [1, 2]))
        del FakeRomm.lists[6]  # the whole list deleted in RomM is not "take off every heart"
        self.assertEqual(self.both(20), ([2, 1], [1, 2]))
        self.assertEqual((FakeRomm.lists[20]["name"], FakeRomm.lists[20]["fav"]), ("Pixeljuke favourites", False))
        self.app.store.set(favsync={"base": [2, 1], "list": 7})  # as 0.9.7 to 0.9.10 kept it
        FakeRomm.lists[20]["roms"] = set()
        self.assertEqual(self.both(20), ([2, 1], [1, 2]))
        self.app.fav("games", 77, True)  # a game this RomM does not have stays here
        self.assertEqual(self.both(20), ([2, 1, 77], [1, 2]))
        self.app.favsync.stop()
        self.app.fav("games", 1, False)
        self.assertEqual(self.both(20), ([2, 77], [1, 2]))

    def test_favourites_need_the_right_token(self):
        self.pair()
        FakeRomm.readonly = True
        with self.assertRaisesRegex(net.NetError, "collections.write"):
            self.app.favsync.start("secret-token-2")
        self.assertEqual((self.app.favsync.on, self.app.store.get("romm")["token"]), (False, "secret-token-1"))
        FakeRomm.readonly = False
        self.app.favsync.start()
        self.app.fav("games", 2, False)
        with mock.patch.object(self.app.favsync, "_mine", side_effect=lambda c, m=self.app.favsync._mine: (m(c), self.app.romm.connect(f"http://127.0.0.1:{self.other[1]}", "secret-token-3"))[0]):
            self.app.favsync.round()  # another RomM in the middle of a round
        self.assertEqual((self.app.favsync.on, FakeRomm.lists[6]["roms"]), (False, {1, 2, 40}))

    def test_a_new_token_clears_the_trouble_of_the_old_one(self):
        self.pair()
        self.app.romm.state = "error: 401"
        self.app.romm.wake.clear()
        self.app.favsync.start("secret-token-2")
        self.assertEqual((self.app.romm.info()["state"], self.app.romm.wake.is_set()), ("ready", True))
        with mock.patch.object(self.app.romm, "_ask", side_effect=lambda *a: (self.app.store.set(romm={"url": self.url, "token": "secret-token-3"}), (_ for _ in ()).throw(net.NetError("401")))):
            self.app.romm.refresh()  # the old token fails while a new one comes in
        self.assertEqual(self.app.romm.info()["state"], "ready")

    def test_writes_do_not_follow_a_redirect(self):
        self.pair()
        FakeRomm.move = f"{self.url}/api/other"
        with self.assertRaises(net.NetError):
            self.app.favsync._roms(self.app.store.get("romm"), "POST", 6, [1])
        self.assertNotIn("/api/other", [p for _, p, _ in FakeRomm.seen])

    def test_token_never_follows_a_redirect(self):
        FakeRomm.move = f"http://127.0.0.1:{self.other[1]}/steal"
        with self.assertRaises(net.NetError):
            self.app.romm.connect(self.url, "secret-token-1")
        self.assertEqual({p for p, _, _ in FakeRomm.seen}, {self.other[0]})
        self.assertFalse(self.app.store.get("romm"))

    def test_top_and_missed(self):
        from pixeljuke import igdb
        self.assertEqual({igdb.key(n) for n in ("The Big Game II (USA) [!]", "Big Game 2", "Bíg Game II")}, {"big game 2"})
        asked, bad = [], []

        def game(i, name, votes, **more):
            return {"id": i, "name": name, "total_rating_count": votes, "total_rating": 80.4, "first_release_date": 613094400, "cover": {"image_id": "co1"}, "videos": [{"video_id": "vvvvvvvvvvv"}], "url": "https://www.igdb.com/games/x", **more}

        def fake(url, allowed, headers=None, timeout=20, most=0, body=None, method="GET"):
            self.assertTrue(allowed(url))
            self.assertFalse(allowed("https://evil.example/"))
            asked.append((url, body.decode(), headers))
            if bad:
                raise net.NetError("The server answered with error 401.")
            if "twitch" in url:
                return {"access_token": "tok", "expires_in": 5000}
            if url.endswith("/platforms"):
                return [{"id": 33, "name": "Game Boy"}, {"id": 18, "name": "Nintendo Entertainment System"}]
            if b"platforms;" in body:  # NES is known only by its games
                return [{"platforms": [18, 6]}, {"platforms": [18]}, {"platforms": [18]}]
            if b"(33)" in body:
                return [game(7, "Tetris", 900), game(8, "Other One", 500, cover={"image_id": "../x"}, url="javascript:1"), game(9, "No Film", 400, videos=[]), game(10, "Trailer", 50), "junk", {"id": "x"}]
            return [game(11, "Trailer", 700), game(7, "Tetris", 600)]
        with mock.patch.object(igdb, "fetch_json", fake), mock.patch.object(igdb.time, "sleep"):
            r = self.app.romm
            r.connect(self.url, "secret-token-1")
            r.refresh()
            self.assertEqual(r.have["Game Boy"]["names"], ["Tetris"])
            self.assertEqual(sorted(server.App(self.tmp / "data", self.music).romm.have), sorted(r.have))  # kept for the next start
            r.have = {**r.have, "NES": {"names": ["Trailer"], "ids": [1, 2, 3]}}
            read = lambda only, **q: self.app.read("/api/games", {"only": only, **q})  # noqa: E731
            self.assertEqual((read("top")["state"], read("top")["items"], len(asked)), ("off", [], 0))
            for pair in (("short", "s" * 30), ("i" * 30, 5)):
                with self.assertRaises(net.NetError):
                    self.app.igdb.connect(*pair)
            self.app.igdb.connect("i" * 30, "s" * 30)
            self.assertTrue(self.app.igdb.refresh())
            self.assertFalse(any("s" * 30 in u or "s" * 30 in str(h) for u, _, h in asked))  # the secret stands in no address
            d = read("top", platform="Game Boy")
            self.assertEqual([(g["rank"], g["name"], g["id"], g["have"], g["where"]) for g in d["items"]], [(1, "Tetris", 1, True, ""), (2, "Other One", -8, False, ""), (3, "No Film", -9, False, ""), (4, "Trailer", -10, False, "NES")])
            self.assertEqual((d["yours"], d["items"][1]["cover"], d["items"][1]["link"], sorted(d["platforms"])), (1, None, "https://www.igdb.com/", ["Game Boy", "NES"]))
            self.assertEqual([g["name"] for g in read("top")["items"]], ["Tetris", "Trailer", "Other One", "No Film"])  # all consoles, each game once
            self.assertEqual([g["name"] for g in read("missed")["items"]], ["Other One"])  # not what another console has, not without a video
            show = lambda only, src, **q: [(g["id"], bool(g["video"]), g["tube"]) for g in self.app.read("/api/videos", {"only": only, "source": src, **q})]  # noqa: E731
            self.assertEqual(show("missed", "own"), [(-8, False, "vvvvvvvvvvv")])
            self.assertEqual(show("top", "first", platform="Game Boy", first="-10"), [(-10, False, "vvvvvvvvvvv"), (1, True, "vvvvvvvvvvv"), (-8, False, "vvvvvvvvvvv")])
            self.assertEqual(show("top", "best", platform="Game Boy")[0], (1, False, "vvvvvvvvvvv"))
            with self.assertRaises(net.NetError):
                self.app.fav("games", -8, True)  # nothing to love in RomM
            self.sign()
            self.assertIn("https://images.igdb.com;", self.ask("GET", "/")[0].getheader("Content-Security-Policy"))
            self.assertNotIn(b"s" * 30, self.ask("GET", "/api/videos/info")[1])
            again = igdb.Igdb(self.app.store, self.tmp / "data" / "igdb.json", r)
            self.assertEqual((again.state, len(again.rows("top", ""))), ("ready", 4))
            bad.append(1)
            self.assertFalse(self.app.igdb.refresh())
            self.assertEqual(self.app.igdb.state, "ready")  # the old lists stay
            self.app.igdb.forget()
            self.assertEqual((read("top")["state"], (self.tmp / "data" / "igdb.json").exists()), ("off", False))
            self.assertNotIn("igdb.com", self.ask("GET", "/")[0].getheader("Content-Security-Policy"))

    def test_which_videos(self):
        self.app.romm.store.set(romm={"url": self.url, "token": "x"})
        g = {"name": "x", "platform": "p", "cover": None}
        self.app.romm.items = [{**g, "id": 1, "video": "a", "tube": "t" * 11}, {**g, "id": 2, "video": "b", "tube": None}, {**g, "id": 3, "video": None, "tube": "u" * 11}, {**g, "id": 4, "video": None, "tube": "d" * 11}]
        self.app.romm.gone("d" * 11)
        for source, want in (("own", [(1, True), (2, True)]), ("youtube", [(1, False), (3, False)]), ("best", [(1, False), (2, True), (3, False)]), ("first", [(1, True), (2, True), (3, False)])):
            self.assertEqual(sorted((x["id"], bool(x["video"])) for x in self.app.romm.pick("", source)), want, source)

    def test_walkthroughs(self):
        from pixeljuke.walk import points, seconds
        self.assertGreater(points("Tetris Longplay (Game Boy) [1080p]", "Tetris", "Game Boy"), points("Tetris gameplay", "Tetris", "Game Boy"))
        for title, name in (("Tetris 2 Longplay", "Tetris"), ("Mega Man X Longplay", "Mega Man"), ("Tetris Official Trailer", "Tetris"), ("Sonic Longplay", "Sonic 2"), ("Dr. Mario Longplay", "Tetris")):
            self.assertIsNone(points(title, name, "Game Boy"), title)
        self.assertEqual((seconds("PT1H2M3S"), seconds("P0D"), seconds(None)), (3723, 0, 0))
        self.app.romm.connect(self.url, "secret-token-1")
        self.app.romm.refresh()
        asked, broken = [], []

        def fake(url, allowed, headers=None, timeout=20, most=0):
            asked.append(url)
            self.assertTrue(allowed(url) and not allowed("https://elsewhere.example/"))
            self.assertNotIn("K" * 30, url)
            self.assertEqual(headers["X-Goog-Api-Key"], "K" * 30)
            if broken:
                raise net.NetError("The server answered with error 403.")
            if "/search?" in url:
                return {"items": [{"id": {"videoId": v}, "snippet": {"title": t}} for v, t in (("aaaaaaaaaaa", "Tetris gameplay"), ("bbbbbbbbbbb", "Tetris Longplay 1080p"), ("ccccccccccc", "Tetris Full Game 4K"), ("bad", "Tetris Longplay"))]}
            return {"items": [{"id": v, "status": {"embeddable": v != "ccccccccccc"}, "contentDetails": {"duration": "PT20M"}} for v in ("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")]}
        with mock.patch("pixeljuke.walk.fetch_json", fake):
            self.assertIsNone(self.app.read("/api/games/1/walk", {})["tube"])
            self.assertEqual(asked, [])
            self.app.walk.connect("K" * 30)
            walk = lambda i: self.app.read(f"/api/games/{i}/walk", {})  # noqa: E731
            asked.clear()
            self.assertEqual((walk(1), walk(1)["tube"], len(asked)), ({"tube": "bbbbbbbbbbb", "full": False}, "bbbbbbbbbbb", 2))
            self.app.romm.gone("bbbbbbbbbbb")
            self.assertEqual((walk(1)["tube"], walk(99), len(asked)), ("aaaaaaaaaaa", None, 2))
            self.assertEqual(sorted(g["id"] for g in self.app.read("/api/videos", {"source": "youtube"})), [1, 2])
            broken.append(1)
            self.assertEqual((walk(2), walk(2), len(asked)), ({"tube": None, "full": True},) * 2 + (3,))
            self.app.walk.known["1"]["at"] -= 29 * 86400
            self.assertIsNone(walk(1)["tube"])
        self.sign()
        self.assertNotIn(b"KKKK", self.ask("GET", "/api/videos/info")[1])
        self.app.walk.forget()
        self.assertNotIn("KKKK", (self.tmp / "data" / "pixeljuke.json").read_text())


if __name__ == "__main__":
    unittest.main()


class YearsTest(unittest.TestCase):
    def test_years_from_the_query(self):
        self.assertEqual(server._years({"from": "1985", "to": "1994"}), (1985, 1994))
        self.assertEqual(server._years({"from": "1990"}), (1990, 2999))
        self.assertIsNone(server._years({}))
        self.assertIsNone(server._years({"from": "19x0", "to": "1; drop"}))

    def test_random_songs_only_from_those_years(self):
        from pixeljuke.library import Library
        lib = Library.__new__(Library)
        lib.lock = threading.Lock()
        lib.albums = [{"id": "a", "year": 1987, "tracks": [{"id": "t1"}]}, {"id": "b", "year": 2003, "tracks": [{"id": "t2"}]}, {"id": "c", "year": None, "tracks": [{"id": "t3"}]}]
        lib.songs = lambda ids: ids
        self.assertEqual(lib.random(years=(1980, 1989)), ["t1"])
        self.assertEqual(sorted(lib.random()), ["t1", "t2", "t3"])

    def test_game_videos_only_from_those_years(self):
        from pixeljuke.romm import Romm
        r = Romm.__new__(Romm)
        r.lock = threading.Lock()
        r.items = [{"id": 1, "year": 1991, "platform": "Game Boy", "video": "v1", "tube": None}, {"id": 2, "year": 1998, "platform": "Game Boy", "video": "v2", "tube": None}, {"id": 3, "year": None, "platform": "Game Boy", "video": "v3", "tube": None}]
        r.dead = lambda: []
        r._out = lambda g, how: g["id"]
        self.assertEqual(r.pick("", "own", years=(1990, 1994)), [1])
        self.assertEqual(sorted(r.pick("", "own")), [1, 2, 3])


class PlayTest(unittest.TestCase):
    def test_play_link_only_for_consoles_romm_can_run(self):
        from unittest import mock
        from pixeljuke import romm
        r = romm.Romm.__new__(romm.Romm)
        r.store = mock.Mock(get=lambda k: {"url": "https://romm.example", "token": "x"} if k == "romm" else None)
        g = {"id": 7, "video": None, "cover": None, "small": None}
        self.assertEqual(r._out({**g, "play": True})["play"], "https://romm.example/rom/7/ejs")
        self.assertIsNone(r._out({**g, "play": False})["play"])
        beat = {"EMULATION": {"DISABLE_EMULATOR_JS": False, "EJS_CORES": {"snes": ["snes9x"], "gb": ["gambatte"]}}}
        with mock.patch.object(romm, "fetch_json", return_value=beat):
            self.assertEqual(romm.Romm._beat("https://romm.example")[0], {"snes": ["snes9x"], "gb": ["gambatte"]})
        with mock.patch.object(romm, "fetch_json", return_value={"EMULATION": {"DISABLE_EMULATOR_JS": True, "EJS_CORES": {"snes": []}}}):
            self.assertEqual(romm.Romm._beat("https://romm.example")[0], {})
        with mock.patch.object(romm, "fetch_json", side_effect=romm.NetError("down")):
            self.assertEqual(romm.Romm._beat("https://romm.example")[0], {})


class PlayPageTest(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        from pixeljuke import play, romm
        self.dir = tempfile.TemporaryDirectory()
        r = romm.Romm.__new__(romm.Romm)
        r.lock, r.version = threading.Lock(), "5.5.2"
        r.store = mock.Mock(get=lambda k, d=None: {"url": "http://romm.example", "token": "t"} if k == "romm" else d)
        r.lib = [{"id": 1, "name": "Zelda", "platform": "SNES", "slug": "snes", "year": 1991, "score": 95, "votes": 900, "small": "a.png", "cover": None, "size": 1, "core": "snes9x"},
                 {"id": 2, "name": "Halo", "platform": "Xbox", "slug": "xbox", "year": 2001, "score": 90, "votes": 50, "small": None, "cover": None, "size": 1, "core": None},
                 {"id": 3, "name": "Wind Waker", "platform": "GameCube", "slug": "ngc", "year": 2002, "score": 94, "votes": 800, "small": None, "cover": None, "size": 1, "core": None}]
        saved = {}
        store = mock.Mock(lock=threading.RLock(), get=lambda k, d=None: saved.get(k, d), set=lambda **kw: saved.update(kw))
        self.play = play.Play(r, store, pathlib.Path(self.dir.name))
        self.mod = play

    def tearDown(self):
        self.dir.cleanup()

    def test_shelf_filters_and_badges(self):
        d = self.play.shelf("", "", 1, "")
        self.assertEqual([g["id"] for g in d["items"]], [1, 3, 2])
        self.assertEqual(d["browser"], 1)
        self.assertEqual([g["id"] for g in self.play.shelf("", "", 1, "browser")["items"]], [1])
        dev = self.play.shelf("", "wind", 1, "device")["items"]
        self.assertEqual([(g["id"], g["app"]) for g in dev], [(3, "Dolphin")])
        self.assertEqual(self.play.shelf("", "", 1, "")["items"][0]["small"], "http://romm.example/a.png")

    def test_recent_keeps_order_and_refuses_strangers(self):
        self.play.played(1)
        self.play.played(3)
        self.play.played(1)
        self.assertEqual([g["id"] for g in self.play.recent()["items"]], [1, 3])
        with self.assertRaises(self.mod.NetError):
            self.play.played(99)
        with self.assertRaises(self.mod.NetError):
            self.play.played(True)

    def test_player_files_stay_in_their_folder(self):
        for bad in ("../x.js", "cores/../../x.js", "/etc/passwd.js", "a\\b.js", "loader.exe", "x" * 400 + ".js"):
            self.assertIsNone(self.play.emu(bad), bad)
        from unittest import mock
        with mock.patch.object(self.play, "_fetch", side_effect=lambda url, path, where: (where.parent.mkdir(parents=True, exist_ok=True), where.write_text("ok"))) as f:
            where, kind = self.play.emu("cores/snes9x-wasm.data")
            self.play.emu("cores/snes9x-wasm.data")
        self.assertEqual(f.call_count, 1)
        self.assertEqual(kind, "application/octet-stream")
        self.assertTrue(str(where).startswith(self.dir.name))

    def test_saves_round_trip_and_limits(self):
        self.play.saves = pathlib.Path(self.dir.name) / "saves"
        self.assertEqual(self.play.saved(1), {"state": None, "sram": None})
        self.play.keep(1, "state", 5, io.BytesIO(b"hello"))
        self.assertEqual(self.play.save_file(1, "state").read_bytes(), b"hello")
        self.assertIsNotNone(self.play.saved(1)["state"])
        for bad in ((1, "state", 0), (1, "sram", (4 << 20) + 1), (1, "evil", 5), (99, "state", 5)):
            with self.assertRaises(self.mod.NetError):
                self.play.keep(bad[0], bad[1], bad[2], io.BytesIO(b"hello"))
        with self.assertRaises(self.mod.NetError):  # cut short: nothing is kept
            self.play.keep(3, "sram", 10, io.BytesIO(b"abc"))
        self.assertIsNone(self.play.save_file(3, "sram"))
        self.assertIsNone(self.play.save_file(1, "../x"))

    def test_tickets_name_one_game_and_expire(self):
        self.play.names[3] = "Wind Waker.rvz"
        t = self.play.ticket(3)
        self.assertEqual((t["system"], t["file"]), ("gamecube", "Wind Waker.rvz"))
        self.assertEqual(self.play.by_ticket(t["ticket"]), 3)
        self.assertIsNone(self.play.by_ticket("x" * 32))
        self.play.tickets[t["ticket"]] = (3, 0)
        self.assertIsNone(self.play.by_ticket(t["ticket"]))
        with self.assertRaises(self.mod.NetError):
            self.play.ticket(99)

    def test_bios_prefers_the_known_file(self):
        from unittest import mock
        rows = [{"id": 7, "file_name": "other.bin"}, {"id": 8, "file_name": "scph5501.bin"}]
        conf = {"url": "http://romm.example", "token": "t"}
        with mock.patch.object(self.mod, "fetch_json", return_value=rows):
            self.assertEqual(self.play._bios(conf, 4, "psx", 1), "/media/bios/8/scph5501.bin")
            self.assertIsNone(self.play._bios(conf, 4, "nds", 1))  # two files, none known: none
        with mock.patch.object(self.mod, "fetch_json", side_effect=self.mod.NetError("403")):
            self.assertIsNone(self.play._bios(conf, 4, "psx", 1))

    def test_ps1_pbp_goes_to_the_playstation_player(self):
        import struct
        from unittest import mock
        head = b"\0PBP" + b"\0" * 32 + struct.pack("<I", 100)
        def opener(body):
            def content(gid, rng):
                a, b = map(int, rng[6:].split("-"))
                r = io.BytesIO(body[a:b + 1]); return r
            return content
        ps1 = head + b"\0" * 60 + b"PSISOIMG0000" + b"\0" * 20
        psp = head + b"\0" * 60 + b"\0PSAR" + b"\0" * 27
        with mock.patch.object(self.play, "content", opener(ps1)):
            self.assertTrue(self.play._ps1(5))
        with mock.patch.object(self.play, "content", opener(psp)):
            self.assertFalse(self.play._ps1(6))


class ArcadeTest(unittest.TestCase):
    """Arcade sets: what is in a zip or 7z, read from its end, and which set that is."""
    SEVEN = ("N3q8ryccAARtMZK/lgAAAAAAAAAgAAAAAAAAAK9NzGrgC8sAKl0APG/7v/6jsV7l+D+yqiZV+GghCW1tEdBs5GzhrD+7aWY7XlIlS7/0yAOcAAAAgTMHrg/RHxk0oJCgd17FQBig4/FI"
             "giQf16uL+rD/4RppMqNMovnYncL66j4fsxuGPEMQFnTdtdSSZhYOOwC6xa0XOpsXd4ZDchIcLBsZGwk6jJdfsbteMNiVqu+78RFrXQAXBjIBCWQABwsBAAEjAwEBBV0AEAAADHYKAeKvYPMAAA==")

    def setUp(self):
        from pixeljuke import arcade
        self.a = arcade

    def test_zip_list_from_its_end(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("x-p1.p1", b"one")
            z.writestr("x-c1.c1", b"two" * 1000)
        data = buf.getvalue()
        have, names = self.a.list_zip(lambda a, n: data[a:a + n], len(data))
        self.assertEqual(names, ["x-p1.p1", "x-c1.c1"])
        self.assertEqual(have, {"%08x" % zlib.crc32(b"one"), "%08x" % zlib.crc32(b"two" * 1000)})

    def test_7z_list_and_made_a_zip(self):
        import base64, zipfile
        data = base64.b64decode(self.SEVEN)
        read = lambda a, n: data[a:a + n]
        self.assertEqual(self.a.list_7z(read, len(data)), {"3e279d09", "98ee17e7"})
        out = pathlib.Path(tempfile.mkdtemp()) / "t.zip"
        self.a.unpack_7z(read, len(data), out)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(sorted(z.namelist()), ["a-c1.c1", "a-p1.p1"])
            self.assertEqual(z.read("a-p1.p1"), b"hello arcade rom one")
            self.assertEqual(z.read("a-c1.c1"), b"x" * 3000)

    def test_set_found_by_its_own_files(self):
        s = self.a.Sets(pathlib.Path(tempfile.mkdtemp()))
        sets = {"neogeo": {"p": None, "b": None, "bios": True, "r": [["b1", 1, 0]]},
                "game": {"p": None, "b": "neogeo", "bios": False, "r": [["g1", 1, 0], ["g2", 1, 0], ["b1", 1, 1]]},
                "gamea": {"p": "game", "b": None, "bios": False, "r": [["a1", 1, 0], ["g2", 1, 1], ["b1", 1, 1]]}}
        s.file.write_text(json.dumps(sets))
        self.assertEqual(s.find({"g1", "g2"}), ("game", False))
        self.assertEqual(s.find({"a1"}), ("gamea", True))  # a clone, its parent's files not in it
        self.assertEqual(s.find({"a1", "g2"}), ("gamea", False))
        self.assertEqual(s.find({"zz"}), (None, False))
        self.assertEqual(s.bios_of("gamea"), "neogeo")

    def test_sets_load_when_first_asked(self):
        s = self.a.Sets(pathlib.Path(tempfile.mkdtemp()))
        s.file.write_text(json.dumps({"neogeo": {"p": None, "b": None, "bios": True, "r": []}, "g": {"p": None, "b": "neogeo", "bios": False, "r": []}}))
        self.assertTrue(Sets_fresh := s.is_bios("neogeo"))
        s2 = self.a.Sets(s.file.parent)
        self.assertEqual(s2.bios_of("g"), "neogeo")  # after a restart, before any find()


class LoreTest(unittest.TestCase):
    def setUp(self):
        from pixeljuke import lore
        self.mod = lore
        self.dir = pathlib.Path(tempfile.mkdtemp())
        romm = mock.Mock()
        romm.lock = threading.Lock()
        romm.lib = [{"id": 7, "name": "Zelda", "platform": "SNES", "year": 1991, "cover": None}]
        romm.store.get.return_value = None  # RomM not asked: no manual
        self.lore = lore.Lore(romm, self.dir)

    def test_wiki_pages_lose_scripts_and_keep_words(self):
        out = self.mod.clean('<p onclick="x()">Go <a href="/wiki/Zelda/1">on</a></p><script>alert(1)</script><style>b{}</style>'
                             '<img src="/images/a.png" onerror="x()"><a href="javascript:x()">bad</a><iframe src="https://e.vil"></iframe>', "https://strategywiki.org/wiki/")
        self.assertNotIn("script", out)
        self.assertNotIn("onclick", out)
        self.assertNotIn("onerror", out)
        self.assertNotIn("javascript", out)
        self.assertNotIn("iframe", out)
        self.assertIn('href="https://strategywiki.org/wiki/Zelda/1"', out)
        self.assertIn('src="https://strategywiki.org/images/a.png"', out)
        self.assertIn("Go ", out)

    def test_copies_of_a_game_share_one_lore(self):
        r = self.lore.romm
        r.url, r._rank = "http://romm", lambda g: 0
        r.lib = [{"id": 7, "name": "Zelda", "platform": "SNES", "man": False}, {"id": 9, "name": "zelda", "platform": "SNES", "man": True},
                 {"id": 8, "name": "Zelda", "platform": "NES", "man": False}]
        self.lore.add_link(9, "https://www.vgmaps.com/x", "Maps")
        self.assertEqual(len(self.lore.game(7)["items"]), 1)  # kept from copy 9, seen from copy 7
        self.assertEqual(self.lore.game(8)["items"], [])  # another console is another game
        d = self.lore.shelf("", "", 1, "")
        self.assertEqual(sorted(g["id"] for g in d["items"]), [8, 9])  # one box per game, the copy with a manual
        self.assertEqual(next(g for g in d["items"] if g["id"] == 9)["kept"], 1)
        self.assertEqual(self.lore.shelf("", "", 1, "kept")["total"], 1)

    def test_files_must_be_what_they_say(self):
        with self.assertRaises(self.mod.NetError):
            self.lore.add_file(7, "guide.pdf", 10, io.BytesIO(b"<html>evil"))
        with self.assertRaises(self.mod.NetError):
            self.lore.add_file(7, "x.exe", 4, io.BytesIO(b"MZ.."))
        with self.assertRaises(self.mod.NetError):
            self.lore.add_file(99, "a.txt", 2, io.BytesIO(b"hi"))
        it = self.lore.add_file(7, "Notes.txt", 5, io.BytesIO(b"hello"))
        path, kind = self.lore.file(7, it["id"])
        self.assertEqual((path.read_bytes(), kind), (b"hello", "text/plain; charset=utf-8"))
        self.assertEqual(self.lore.game(7)["items"][0]["title"], "Notes")
        self.assertEqual(self.lore.remove(7, it["id"]), {"ok": True})
        self.assertIsNone(self.lore.file(7, it["id"]))
        self.assertIsNone(self.lore.file(7, "../../etc"))

    def test_comic_pages_in_order(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in ("p10.png", "p2.png", "p1.png", "notes.txt"):
                z.writestr(n, b"\x89PNG" + n.encode())
        data = buf.getvalue()
        it = self.lore.add_file(7, "Comic.cbz", len(data), io.BytesIO(data))
        self.assertEqual(self.lore.comic(7, it["id"]), {"pages": 3})
        kind, path, n = self.lore.file(7, it["id"], "1")
        self.assertEqual(self.lore.comic_page(path, n)[0], b"\x89PNGp2.png")

    def test_sheet_becomes_a_page(self):
        import zipfile
        buf = io.BytesIO()
        main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("xl/workbook.xml", f'<workbook {main}><sheets><sheet name="Items"/></sheets></workbook>')
            z.writestr("xl/sharedStrings.xml", f'<sst {main}><si><t>Sword &lt;b&gt;</t></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {main}><sheetData><row><c t="s"><v>0</v></c><c><v>42</v></c></row></sheetData></worksheet>')
        data = buf.getvalue()
        it = self.lore.add_file(7, "Items.xlsx", len(data), io.BytesIO(data))
        page, kind = self.lore.file(7, it["id"])
        body = page.read_text("utf-8")
        self.assertIn("<td>Sword &lt;b&gt;</td><td>42</td>", body)
        self.assertIn("<h2>Items</h2>", body)

    def test_links_must_be_web_addresses(self):
        with self.assertRaises(self.mod.NetError):
            self.lore.add_link(7, "javascript:alert(1)", "x")
        it = self.lore.add_link(7, "https://www.vgmaps.com/Atlas/SuperNES/", "")
        self.assertEqual(it["title"], "www.vgmaps.com")
