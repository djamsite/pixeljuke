"""Lore: what there is to read about a game. Its manual from RomM, walkthroughs from StrategyWiki,
the Wikipedia page, your own files (txt, html, pdf, cbz, xlsx, pictures) and links.

Only sites whose words are free to copy (StrategyWiki and Wikipedia, CC BY-SA) are fetched and kept,
with their source named. GameFAQs, Neoseeker, Zelda Dungeon and VGMaps forbid copying by programs:
for those Lore gives a search link, and you save a guide yourself and add it as a file."""

import html
import html.parser
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import zipfile

from .freemusic import text
from .net import NetError, fetch, fetch_json, web_url

SITES = {"strategywiki": ("StrategyWiki", "https://strategywiki.org"), "wikipedia": ("Wikipedia", "https://en.wikipedia.org")}
KINDS = {".txt": "text/plain; charset=utf-8", ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".pdf": "application/pdf",
         ".cbz": "application/zip", ".xlsx": "application/zip", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".gif": "image/gif", ".webp": "image/webp"}
PICS = (".png", ".jpg", ".jpeg", ".gif", ".webp")
MOST_FILE, MOST_ITEMS, MOST_PAGES, FOUND_DAYS = 300 << 20, 200, 80, 7
ITEM = re.compile(r"[0-9a-f]{12}")
# What the first bytes of a file must be, so a program cannot pose as a picture or a PDF
HEADS = {".pdf": (b"%PDF",), ".cbz": (b"PK\x03\x04",), ".xlsx": (b"PK\x03\x04",), ".png": (b"\x89PNG",), ".jpg": (b"\xff\xd8\xff",),
         ".jpeg": (b"\xff\xd8\xff",), ".gif": (b"GIF8",), ".webp": (b"RIFF",)}

# A page from a wiki keeps its words, tables and pictures; scripts, forms and styles from outside go.
KEEP = {"p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table", "thead", "tbody", "tr", "th", "td",
        "caption", "b", "strong", "i", "em", "u", "s", "small", "sub", "sup", "code", "pre", "blockquote", "a", "img", "span", "div",
        "figure", "figcaption", "center"}
DROP = {"script", "style", "noscript", "iframe", "object", "embed", "form", "input", "button", "select", "textarea", "svg", "math", "template", "link", "meta"}
ATTRS = {"a": {"href"}, "img": {"src", "alt", "width", "height"}, "td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan"}}


class _Clean(html.parser.HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.out, self.skip = base, [], 0

    def handle_starttag(self, tag, attrs):
        if tag in DROP:
            self.skip += tag not in ("link", "meta", "input")
            return
        if self.skip or tag not in KEEP:
            return
        keep = []
        for k, v in attrs:
            if k not in ATTRS.get(tag, ()) or v is None:
                continue
            if k in ("href", "src"):
                v = urllib.parse.urljoin(self.base, v.strip())
                if not v.startswith("https://"):
                    continue
            keep.append(f' {k}="{html.escape(v)}"')
        if tag == "a":
            keep.append(' target="_blank" rel="noopener noreferrer"')
        if tag == "img":
            keep.append(' loading="lazy"')
        self.out.append(f"<{tag}{''.join(keep)}>")

    def handle_endtag(self, tag):
        if tag in DROP:
            self.skip = max(0, self.skip - (tag not in ("link", "meta", "input")))
        elif not self.skip and tag in KEEP and tag not in ("br", "hr", "img"):
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data))


def clean(page, base):
    c = _Clean(base)
    c.feed(page)
    c.close()
    return "".join(c.out)


PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{title}</title><style>
body{{font:16px/1.55 system-ui,sans-serif;max-width:900px;margin:0 auto;padding:16px 20px 60px;color:#1b1630;background:#f7f3ea}}
img{{max-width:100%;height:auto}}table{{border-collapse:collapse;margin:8px 0}}td,th{{border:1px solid #cbbfa6;padding:3px 6px;vertical-align:top}}
a{{color:#5a3fc0}}h1{{font-size:26px}}h2{{border-bottom:1px solid #cbbfa6;padding-bottom:3px}}.src{{font-size:13px;color:#5b5470;border-top:1px solid #cbbfa6;margin-top:40px;padding-top:8px}}
.chapter{{border-top:3px double #cbbfa6;margin-top:36px}}</style></head><body><h1>{title}</h1>{body}
<p class="src">From {site}: {links}. The text is free to share under <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>; the authors are listed in each page's history.</p></body></html>"""


class Lore:
    def __init__(self, romm, folder):
        self.romm, self.folder = romm, folder
        self.lock = threading.Lock()
        self.manuals = {}  # game -> manual path in RomM, or "" when it has none
        self.homes, self.homes_of = {}, None  # copies of one game (same name, same console) share one Lore

    # ----- one game -----
    def _game(self, gid):
        with self.romm.lock:
            return next((g for g in self.romm.lib if g["id"] == gid), None)

    def _home(self, gid):
        """The first copy of this game: its folder holds the Lore of every copy (USA, Europe, Rev 1...)."""
        with self.romm.lock:
            lib = self.romm.lib
            if self.homes_of is not lib:
                first = {}
                for g in lib:
                    k = (g["platform"], g["name"].casefold())
                    first[k] = min(first.get(k, g["id"]), g["id"])
                self.homes = {g["id"]: first[(g["platform"], g["name"].casefold())] for g in lib}
                self.homes_of = lib
            return self.homes.get(gid, gid)

    def _dir(self, gid):
        gid = int(gid)
        own = self.folder / str(gid)
        home = self.folder / str(self._home(gid)) if self.romm else own
        return own if own.is_dir() and not home.is_dir() else home

    def _index(self, gid):
        try:
            return json.loads((self._dir(gid) / "index.json").read_text("utf-8"))
        except (OSError, ValueError):
            return {"items": []}

    def _save(self, gid, index):
        d = self._dir(gid)
        d.mkdir(parents=True, exist_ok=True)
        part = d / "index.part"
        part.write_text(json.dumps(index, ensure_ascii=False), "utf-8")
        os.replace(part, d / "index.json")

    def _conf(self):
        conf = self.romm.store.get("romm")
        if not conf:
            raise NetError("Connect RomM first: Lore uses its games.")
        return conf

    def _manual(self, gid):
        g = self._game(gid) or {}
        if "man" in g and not g["man"]:  # RomM's list already says: no manual
            return ""
        if gid not in self.manuals:
            conf = self._conf()
            home = urllib.parse.urlsplit(conf["url"])[:2]
            r = fetch_json(f"{conf['url']}/api/roms/{gid}", lambda u: urllib.parse.urlsplit(u)[:2] == home,
                           {"Authorization": f"Bearer {conf['token']}", "Accept": "application/json"}, 15, 8 << 20)
            p = r.get("path_manual") if isinstance(r, dict) else None
            self.manuals[gid] = p if isinstance(p, str) and re.fullmatch(r"[\w./-]{1,300}\.pdf", p) and ".." not in p else ""
        return self.manuals[gid]

    def _copy_manual(self, gid):
        """This copy's manual, or else the manual of another copy of the same game."""
        if not self._game(gid):
            return ""
        if p := self._manual(gid):
            return p
        home = self._home(gid)
        with self.romm.lock:
            others = [g["id"] for g in self.romm.lib if g["id"] != gid and self.homes.get(g["id"]) == home and g.get("man", True)]
        return next((p for o in others[:6] if (p := self._manual(o))), "")

    def manual_file(self, gid):
        """The manual RomM keeps, opened."""
        p = self._copy_manual(gid)
        if not p:
            return None
        conf = self._conf()
        home = urllib.parse.urlsplit(conf["url"])[:2]
        return fetch(f"{conf['url']}/assets/romm/resources/{p}", lambda u: urllib.parse.urlsplit(u)[:2] == home, {"Authorization": f"Bearer {conf['token']}"}, 60)

    def game(self, gid):
        g = self._game(gid)
        if not g:
            return None
        try:
            manual = f"/media/manual/{gid}.pdf" if self._copy_manual(gid) else None
        except NetError:
            manual = None
        q = urllib.parse.quote_plus
        name, plat = g["name"], g.get("platform") or ""
        find = [["GameFAQs", f"https://gamefaqs.gamespot.com/search?game={q(name)}"],
                ["Neoseeker", f"https://www.neoseeker.com/search/?q={q(name)}"],
                ["VGMaps (maps)", f"https://duckduckgo.com/?q={q('site:vgmaps.com ' + name)}"],
                ["Fandom wikis", f"https://duckduckgo.com/?q={q('site:fandom.com ' + name + ' walkthrough')}"]]
        if "zelda" in name.lower():
            find.insert(2, ["Zelda Dungeon", f"https://www.zeldadungeon.net/?s={q(name)}"])
        items = self._index(gid)["items"]
        return {"id": gid, "name": name, "platform": plat, "year": g.get("year"), "cover": (f"{self.romm.url}/{g.get('cover') or g.get('small')}" if (g.get("cover") or g.get("small")) and self.romm.url else None),
                "manual": manual, "items": items, "find": find}

    def _kept(self):
        """How many things each game has in Lore: one look at the folder names, then each index."""
        out = {}
        try:
            for d in self.folder.iterdir():
                if d.name.isdigit():
                    n = len(self._index(int(d.name))["items"])
                    if n:
                        out[int(d.name)] = n
        except OSError:
            pass
        return out

    def shelf(self, platform, words, page, which, size=60):
        """The games, for the Lore page: the best known first, with what Lore has for each."""
        words = words.casefold().split()
        with self.romm.lock:
            lib = list(self.romm.lib)
        kept, count = self._kept(), {}
        self._home(0)
        kept = {self.homes.get(k, k): v for k, v in kept.items()}
        # One box per game: the copy with a manual stands for all its copies
        one = {}
        for g in lib:
            k = (g["platform"], g["name"].casefold())
            if k not in one or (g.get("man") and not one[k].get("man")):
                one[k] = g
        lib = list(one.values())
        for g in lib:
            count[g["platform"]] = count.get(g["platform"], 0) + 1
        home = lambda g: self.homes.get(g["id"], g["id"])  # noqa: E731
        rows = [g for g in lib if (not platform or g["platform"] == platform) and all(w in g["name"].casefold() for w in words)
                and (which != "manual" or g.get("man")) and (which != "kept" or kept.get(home(g)))]
        rows.sort(key=lambda g: (-self.romm._rank(g), g["name"].casefold()) if not words else g["name"].casefold())
        base = self.romm.url
        out = lambda g: {"id": g["id"], "name": g["name"], "platform": g["platform"], "year": g.get("year"), "size": g.get("size", 0),  # noqa: E731
                         "small": f"{base}/{g.get('small') or g.get('cover')}" if (g.get("small") or g.get("cover")) else None,
                         "cover": f"{base}/{g['cover']}" if g.get("cover") else None, "man": bool(g.get("man")), "kept": kept.get(home(g), 0)}
        return {"total": len(rows), "more": len(rows) > page * size, "platforms": dict(sorted(count.items())),
                "manuals": sum(1 for g in lib if g.get("man")), "kept": len(kept), "items": [out(g) for g in rows[(page - 1) * size:page * size]]}

    # ----- the free wikis -----
    def _ask(self, site, params):
        base = SITES[site][1]
        url = base + "/w/api.php?" + urllib.parse.urlencode({**params, "format": "json", "formatversion": "2"})
        with fetch(url, lambda u: u.startswith(base + "/"), timeout=30, outside=True) as r:
            return json.loads(r.read(32 << 20))

    def _resolve(self, site, titles, game=False):
        """The pages these titles are, after redirects, in their order; titles with no page are left out.
        game: only pages Wikipedia itself calls a game (a name alone may be the film or the TV show)."""
        ask = {"action": "query", "titles": "|".join(titles[:40]), "redirects": 1}
        if game:
            ask["prop"] = "description"
        r = self._ask(site, ask)["query"]
        to = {x["from"]: x["to"] for x in r.get("normalized", [])}
        to2 = {x["from"]: x["to"] for x in r.get("redirects", [])}
        have = {p["title"] for p in r.get("pages", []) if not p.get("missing") and not p.get("invalid") and (not game or "game" in (p.get("description") or "").lower())}
        out = []
        for t in titles:
            t = to.get(t, t)
            t = to2.get(t, t)
            if t in have and t not in out:
                out.append(t)
        return out

    def found(self, gid):
        """Pages about the game on StrategyWiki and Wikipedia, looked up once a week."""
        g = self._game(gid)
        if not g:
            return None
        index = self._index(gid)
        f = index.get("found")
        if f and f.get("at", 0) > time.time() - FOUND_DAYS * 86400:
            return f["pages"]
        name = re.sub(r"\s*[\(\[].*?[\)\]]", "", g["name"]).strip() or g["name"]
        pages, missed, names = [], False, [name]
        try:
            # "Disney's DuckTales" is "DuckTales" on the wikis
            names = [name] + ([re.sub(r"^[\w.&-]+'s\s+", "", name)] if re.match(r"^[\w.&-]+'s\s", name) else [])
            sure = self._resolve("strategywiki", names)[:1]
            hits = self._ask("strategywiki", {"action": "query", "list": "search", "srsearch": name, "srnamespace": 0, "srlimit": 10})["query"]["search"]
            roots = []
            for h in hits:
                root = h["title"].split("/")[0]
                if root not in roots:
                    roots.append(root)
            # Many names are redirects to one page: each page once, the game's own page first
            key = re.sub(r"[^a-z0-9]", "", name.lower())
            roots.sort(key=lambda t: (re.sub(r"[^a-z0-9]", "", t.lower()) != key, key not in re.sub(r"[^a-z0-9]", "", t.lower())))
            roots = [t for t in sure + self._resolve("strategywiki", roots) if t] if roots else sure
            seen = []
            for t in roots:
                if t not in seen:
                    seen.append(t)
            pages += [{"site": "strategywiki", "title": t, "url": "https://strategywiki.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")), "sure": t in sure} for t in seen[:4]]
        except (NetError, OSError, ValueError, KeyError, TypeError):
            missed = True
        try:
            # The article of the game itself, when one has its name; else what a search finds
            year = g.get("year")
            sure = self._resolve("wikipedia", [t for n in names for t in ([f"{n} ({year} video game)"] if year else []) + [f"{n} (video game)", n]], game=True)[:1]
            if not sure:
                hits = self._ask("wikipedia", {"action": "query", "list": "search", "srsearch": f"{name} video game", "srnamespace": 0, "srlimit": 3})["query"]["search"]
                titles = [h["title"] for h in hits[:2]]
            else:
                titles = sure
            pages += [{"site": "wikipedia", "title": t, "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")), "sure": t in sure} for t in titles]
        except (NetError, OSError, ValueError, KeyError, TypeError):
            missed = True
        # A site that didn't answer is asked again in an hour, not in a week
        index["found"] = {"at": time.time() - (FOUND_DAYS * 86400 - 3600 if missed else 0), "pages": pages}
        with self.lock:
            self._save(gid, index)
        return pages

    def _page(self, site, title):
        r = self._ask(site, {"action": "parse", "page": title, "prop": "text", "redirects": 1, "disableeditsection": 1, "disabletoc": 1})
        return r["parse"]["title"], r["parse"]["text"]

    def keep_wiki(self, gid, site, title):
        """Keeps a wiki page as one guide. On StrategyWiki the chapters of a walkthrough come with it, in their order."""
        if site not in SITES or not isinstance(title, str) or not 0 < len(title) <= 250 or not self._game(gid):
            raise NetError("That page can't be kept.")
        base = SITES[site][1]
        title, first = self._page(site, title)
        parts, links = [clean(first, base + "/wiki/")], [title]
        if site == "strategywiki":
            root = title.split("/")[0]
            seen, order = {title}, []
            for href in re.findall(r'href="/wiki/([^"#?]+)"', first):
                t = urllib.parse.unquote(href).replace("_", " ")
                if t.startswith(root + "/") and t not in seen:
                    seen.add(t)
                    order.append(t)
            for t in order[:MOST_PAGES]:
                try:
                    t2, body = self._page(site, t)
                except (NetError, OSError, ValueError, KeyError):
                    continue
                parts.append(f'<section class="chapter"><h1>{html.escape(t2.split("/", 1)[-1])}</h1>{clean(body, base + "/wiki/")}</section>')
                links.append(t2)
        src = ", ".join(f'<a href="{html.escape(base + "/wiki/" + urllib.parse.quote(t.replace(" ", "_")))}" target="_blank" rel="noopener noreferrer">{html.escape(t)}</a>' for t in links[:12])
        doc = PAGE.format(title=html.escape(title), body="".join(parts), site=SITES[site][0], links=src + (" and more" if len(links) > 12 else ""))
        return self._add(gid, {"kind": "wiki", "title": title, "site": SITES[site][0], "ext": ".html", "url": base + "/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                               "pages": len(parts)}, doc.encode("utf-8"))

    # ----- your own files and links -----
    def _add(self, gid, item, data=None, source=None, length=0):
        with self.lock:
            index = self._index(gid)
            if len(index["items"]) >= MOST_ITEMS:
                raise NetError("This game has as many things as Lore keeps. Remove some first.")
            item = {"id": secrets.token_hex(6), "added": int(time.time()), **item}
            if data is not None or source is not None:
                d = self._dir(gid)
                d.mkdir(parents=True, exist_ok=True)
                path, part = d / (item["id"] + item["ext"]), d / (item["id"] + ".part")
                try:
                    with open(part, "wb") as f:
                        if data is not None:
                            f.write(data)
                        else:
                            left = length
                            while left:
                                chunk = source.read(min(1 << 20, left))
                                if not chunk:
                                    raise NetError("The file came only in part.")
                                f.write(chunk)
                                left -= len(chunk)
                    os.replace(part, path)
                finally:
                    part.unlink(missing_ok=True)
                item["size"] = path.stat().st_size
            index["items"].append(item)
            self._save(gid, index)
            return item

    def add_file(self, gid, name, length, source):
        ext = os.path.splitext(name or "")[1].lower()
        if not self._game(gid) or ext not in KINDS:
            raise NetError("Lore takes TXT, HTML, PDF, CBZ, XLSX and pictures (PNG, JPG, GIF, WEBP).")
        if not 0 < length <= MOST_FILE:
            raise NetError("A file for Lore can be at most 300 MB.")
        head = source.read(min(16, length))
        if ext in HEADS and not head.startswith(HEADS[ext]):
            raise NetError(f"This file is not really a {ext[1:].upper()}.")

        class Rest:
            def __init__(self):
                self.first = head

            def read(self, n):
                if self.first:
                    out, self.first = self.first, b""
                    return out
                return source.read(n)
        item = self._add(gid, {"kind": "file", "title": text(os.path.splitext(name)[0], 120) or "File", "ext": ".html" if ext == ".htm" else ext}, source=Rest(), length=length)
        if ext == ".xlsx":  # made into a page once, here
            try:
                path = self._dir(gid) / (item["id"] + ".xlsx")
                (self._dir(gid) / (item["id"] + ".xlsx.html")).write_text(sheet(path, item["title"]), "utf-8")
            except (OSError, ValueError, KeyError, zipfile.BadZipFile):
                pass
        return item

    def add_link(self, gid, url, title):
        url = web_url(url)
        if not url or not url.startswith(("https://", "http://")) or not self._game(gid):
            raise NetError("That is not a web address.")
        return self._add(gid, {"kind": "link", "title": text(title, 120) or urllib.parse.urlsplit(url).netloc, "url": url})

    def remove(self, gid, item):
        if not isinstance(item, str) or not ITEM.fullmatch(item):
            return None
        with self.lock:
            index = self._index(gid)
            left = [i for i in index["items"] if i["id"] != item]
            if len(left) == len(index["items"]):
                return None
            for p in self._dir(gid).glob(item + ".*"):
                p.unlink(missing_ok=True)
            index["items"] = left
            self._save(gid, index)
        return {"ok": True}

    def file(self, gid, item, part=""):
        """(path, kind, length) of a thing kept for a game; part is a page of a CBZ or the page made of an XLSX."""
        if not ITEM.fullmatch(item or ""):
            return None
        it = next((i for i in self._index(gid)["items"] if i["id"] == item and i.get("ext")), None)
        if not it:
            return None
        path = self._dir(gid) / (item + it["ext"])
        if it["ext"] == ".xlsx":
            page = self._dir(gid) / (item + ".xlsx.html")
            return (page, KINDS[".html"]) if page.is_file() else None
        if it["ext"] == ".cbz" and part != "":
            return ("cbz", path, int(part)) if part.isdigit() else None
        return (path, KINDS[it["ext"]]) if path.is_file() else None

    def comic(self, gid, item):
        """The pictures of a CBZ, in page order."""
        f = self.file(gid, item)
        if not f or not str(f[0]).endswith(".cbz"):
            return None
        with zipfile.ZipFile(f[0]) as z:
            names = [n for n in z.namelist() if n.lower().endswith(PICS) and not n.startswith("__MACOSX")]
        return {"pages": len(sorted(names, key=_natural))}

    def comic_page(self, path, n):
        with zipfile.ZipFile(path) as z:
            names = sorted((x for x in z.namelist() if x.lower().endswith(PICS) and not x.startswith("__MACOSX")), key=_natural)
            if not 0 <= n < len(names):
                return None
            name = names[n]
            if z.getinfo(name).file_size > 50 << 20:
                return None
            return z.read(name), KINDS[os.path.splitext(name)[1].lower()]


def _natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def sheet(path, title, most=3000):
    """An XLSX as a page of plain tables, one for each sheet. Only the values: no formulas run, nothing is fetched."""
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                strings.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
        book = ET.fromstring(z.read("xl/workbook.xml"))
        names = [s.get("name") for s in book.findall("m:sheets/m:sheet", ns)]
        sheets = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=_natural)
        out = []
        for k, n in enumerate(sheets[:20]):
            rows = []
            for row in ET.fromstring(z.read(n)).iter("{%s}row" % ns["m"]):
                cells = []
                for c in row.findall("m:c", ns):
                    v = c.find("m:v", ns)
                    val = v.text if v is not None else "".join(t.text or "" for t in c.iter("{%s}t" % ns["m"]))
                    if c.get("t") == "s" and val and val.isdigit() and int(val) < len(strings):
                        val = strings[int(val)]
                    cells.append(f"<td>{html.escape(val or '')}</td>")
                rows.append("<tr>" + "".join(cells) + "</tr>")
                if len(rows) >= most:
                    break
            out.append(f"<h2>{html.escape(names[k] if k < len(names) else 'Sheet ' + str(k + 1))}</h2><table>{''.join(rows)}</table>")
    return PAGE.split("<p class=\"src\">")[0].format(title=html.escape(title), body="".join(out)) + "</body></html>"
