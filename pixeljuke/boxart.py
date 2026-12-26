"""A fitting picture for albums that have none: the box of the game in your own RomM, or the cover of another album of the same game."""

import re
from collections import Counter

# Words that say what kind of album it is, not of which game
KIND = set("a an and the of from for in by best game games video music musik sound sounds soundtrack soundtracks track tracks original official ost bgm collection complete "
           "compilation anthology archive vol volume disc cd part side express arcade arrange arranged arranges arrangement version edition remix remixes remixed remaster theme themes "
           "song songs piano guitar orchestra symphony audio direct plus extra bonus special anniversary gamerip rip flac mp3 wav ogg stereo mono hd".split())
ROMAN = {"ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8", "ix": "9", "xi": "11", "xii": "12", "xiii": "13", "xiv": "14", "xv": "15", "xvi": "16"}


def words(name):
    name = re.sub(r"['’`]", "", name.casefold()).replace("&", " and ")
    return [ROMAN.get(w, w) for w in re.findall(r"[^\W_]+", name)]


def key(name):
    """Thunder Force V and Thunderforce 5 are the same."""
    w = words(name)
    return "".join(w[1:] if len(w) > 1 and w[0] == "the" else w)


def core(name):
    return "".join(w for w in words(name) if w not in KIND)


def spans(w):
    """All runs of words, the longest first."""
    return [(i, i + n) for n in range(min(len(w), 12), 0, -1) for i in range(len(w) - n + 1)]


class Games:
    def __init__(self, games):
        self.by = {}
        for g in games:
            if g.get("cover") or g.get("small"):
                self.by.setdefault(key(g["name"]), []).append(g)
        self.keys = sorted(self.by)

    def best(self, k, name):
        """From the console that the album names, else the one that most people voted for. Arcade games often have no box."""
        said = set(words(name))
        return max(self.by[k], key=lambda g: (len(said & (set(words(g.get("platform") or "")) - KIND)), g.get("platform") != "MAME", g.get("votes") or 0))

    def named(self, name, group="", loose=False):
        w, g = words(name), key(group)
        for i, j in spans(w):
            part, k = w[i:j], "".join(w[i:j])
            if k not in self.by or not any(x not in KIND and len(x) > 1 and not x.isdigit() for x in part):
                continue
            # One word alone is often just a word. It counts when nothing else is said, or the group says it too.
            if len(part) == 1 and k != g and any(x not in KIND and not x.isdigit() for x in w[:i] + w[j:]):
                continue
            if not loose and j < len(w) and w[j].isdigit() and len(w[j]) < 3:
                return None  # Some Game 4 is not Some Game: first see what is nearer
            return self.best(k, name)
        return None

    def sung(self, titles):
        """The game that most songs name in brackets."""
        found = Counter()
        for t in titles:
            for x in re.findall(r"[(\[]([^()\[\]]{4,60})[)\]]", t):
                k = key(x)
                if k in self.by and core(x) and not k.isdigit():
                    found[k] += 1
        return self.best(found.most_common(1)[0][0], "") if found else None

    def series(self, name):
        w = words(name)
        for i, j in spans(w):
            k = "".join(w[i:j])
            if len(k) < 8 or any(x in KIND or x.isdigit() for x in w[i:j]):
                continue
            near = [x for x in self.keys if x.startswith(k) and re.fullmatch(r"\d{0,2}|[a-z]{1,2}", x[len(k):])]
            if near:
                want = int(w[j]) if j < len(w) and w[j].isdigit() and len(w[j]) < 3 else 0
                number = lambda x: int(re.sub(r"\D", "", x[len(k):]) or 0)  # noqa: E731
                return self.best(min(near, key=lambda x: (abs(number(x) - want), x)), name)
        return None


class BoxArt:
    def __init__(self, library, romm):
        self.library, self.romm = library, romm
        self.of, self.found, self.games = None, {}, None

    def all(self):
        """{album: {"art": where the picture is, "artof": what it shows}} for albums without a picture."""
        albums, games = self.library.albums, self.romm.items
        now = (id(albums), id(games), len(games), self.romm.url)
        if now != self.of:
            if self.games is None or self.of is None or self.of[1:] != now[1:]:
                self.games = Games(games)
            self.found, self.of = self._find(albums), now
        return self.found

    def _find(self, albums):
        own = {}
        for a in albums:
            if a["cover"] and (k := core(a["name"])) and not k.isdigit():
                own.setdefault(k, a)
        found = {}
        for a in albums:
            if a["cover"] or a["kind"] == "free":
                continue
            g = self.games.named(a["name"], a["group"])
            other = own.get(core(a["name"]))
            if not g and other:
                found[a["id"]] = {"art": f"/media/c{other['id']}?{other['cover']}", "artof": other["name"]}
                continue
            g = g or self.games.sung(t["title"] for t in a["tracks"]) or self.games.series(a["name"]) or self.games.named(a["name"], a["group"], True)
            if g:
                pic = self.romm._out(g)
                found[a["id"]] = {"art": pic["cover"] or pic["small"], "artof": f"{g['name']}, {g.get('platform') or 'RomM'}"}
        return found
