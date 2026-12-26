"""Stations. The browser plays them straight from the station.

Only a page on https cannot do that with a station on http. Then the sound goes through this server."""

import re
import secrets
import threading
import urllib.parse

from .freemusic import text
from .net import NetError, fetch, fetch_json, web_url

MIRRORS = ("de1.api.radio-browser.info", "fi1.api.radio-browser.info", "all.api.radio-browser.info")
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
MOST = 200


def allowed(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and (p.hostname or "").endswith(".radio-browser.info")


def ask(path):
    for host in MIRRORS:
        try:
            return fetch_json(f"https://{host}/json/{path}", allowed, timeout=8, most=8 << 20)
        except NetError as e:
            last = e
    raise last


def station(s):
    url = web_url(s.get("url_resolved") or s.get("url"))
    if not url or s.get("hls") or s.get("codec") not in ("MP3", "AAC", "AAC+", "OGG"):
        return None
    uid = s.get("stationuuid", "")
    return {"uuid": uid if UUID.fullmatch(uid) else "", "name": text(s.get("name"), 90) or "Station", "url": url, "home": web_url(s.get("homepage")) or "",
            "about": ", ".join(x for x in (text(s.get("country"), 40), f"{s['bitrate']} kbit/s" if s.get("bitrate") else "") if x)}


class Radio:
    def __init__(self, store):
        self.store = store
        self.shown = []  # addresses from the last searches

    def open(self, url):
        """The sound of a station that is in the list or was just found, as (kind, stream)."""
        if url not in self.shown and not any(s["url"] == url for s in self.list()):
            raise NetError("This station is not in the list.")
        r = fetch(url, lambda u: web_url(u), timeout=15, outside=True)
        kind = r.headers.get_content_type()
        if not re.fullmatch(r"audio/[\w.+-]{1,60}|application/ogg", kind):
            r.close()
            raise NetError("This is not a station.")
        return kind, r

    def list(self):
        return self.store.get("stations", [])

    def search(self, words):
        words = text(words, 60) or "video game music"
        args = {"hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": "40"}
        out, seen = [], set()
        for field in ("tag", "name"):
            for s in ask("stations/search?" + urllib.parse.urlencode({field: words, **args})):
                s = station(s)
                if s and s["url"] not in seen:
                    seen.add(s["url"])
                    out.append(s)
        out = out[:60]
        self.shown = [s["url"] for s in out if s["url"] not in self.shown] + self.shown[:500]
        return out

    def save(self, s):
        name, url = text(s.get("name"), 90), web_url(s.get("url"))
        if not name or not url:
            raise NetError("Give a name and an address that starts with http:// or https://.")
        uid = s.get("uuid") if isinstance(s.get("uuid"), str) and UUID.fullmatch(s["uuid"]) else ""
        new = {"id": secrets.token_hex(6), "uuid": uid, "name": name, "url": url, "home": web_url(s.get("home")) or "", "about": text(s.get("about"), 90)}
        with self.store.lock:
            have = self.list()
            if any(x["url"] == url for x in have):
                return
            if len(have) >= MOST:
                raise NetError("The list is full.")
            self.store.set(stations=[*have, new])

    def remove(self, sid):
        with self.store.lock:
            self.store.set(stations=[s for s in self.list() if s["id"] != sid])

    def played(self, uid):
        """Radio Browser asks to be told, so good stations rise in its list."""
        if isinstance(uid, str) and UUID.fullmatch(uid):
            def tell():
                try:
                    ask(f"url/{uid}")
                except NetError:
                    pass
            threading.Thread(target=tell, daemon=True).start()
