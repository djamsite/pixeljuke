"""Games without RomM: clips and box pictures from a folder of your own. This part only reads.

games/<console>/<game>.mp4 and <game>.png, also in folders such as videos/ and covers/ as other
programs make them, with a gamelist.xml if there is one."""

import hashlib
import os
import re
import xml.etree.ElementTree as ET

from .freemusic import text
from .library import IMAGE, _walk, title

VIDEO = {".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm"}
MOST_LIST = 30 << 20
# The first folder name that fits has the better picture
PICTURES = ("cover", "box2dfront", "boxfront", "box", "3dbox", "image", "thumb", "mix", "screen")
TAIL = re.compile(r"-(video|image|thumb|cover|box|boxart|marquee|screenshot)$", re.I)
# Short names other programs give their folders, and the full name as IGDB writes it
CONSOLES = {
    "3do": "3DO Interactive Multiplayer", "amiga": "Amiga", "amstradcpc": "Amstrad CPC", "arcade": "Arcade", "atari2600": "Atari 2600", "atari7800": "Atari 7800",
    "atarijaguar": "Atari Jaguar", "atarilynx": "Atari Lynx", "atarist": "Atari ST/STE", "c64": "Commodore C64/128/MAX", "dos": "DOS", "dreamcast": "Dreamcast",
    "gamegear": "Sega Game Gear", "gb": "Game Boy", "gba": "Game Boy Advance", "gbc": "Game Boy Color", "gc": "Nintendo GameCube", "mastersystem": "Sega Master System/Mark III",
    "megadrive": "Sega Mega Drive/Genesis", "msx": "MSX", "n3ds": "Nintendo 3DS", "n64": "Nintendo 64", "nds": "Nintendo DS", "neogeo": "Neo Geo AES", "neogeocd": "Neo Geo CD",
    "nes": "Nintendo Entertainment System", "ngpc": "Neo Geo Pocket Color", "pcengine": "TurboGrafx-16/PC Engine", "ps2": "PlayStation 2", "ps3": "PlayStation 3", "psp": "PlayStation Portable",
    "psvita": "PlayStation Vita", "psx": "PlayStation", "saturn": "Sega Saturn", "sega32x": "Sega 32X", "segacd": "Sega CD", "sfc": "Super Famicom", "snes": "Super Nintendo Entertainment System",
    "switch": "Nintendo Switch", "virtualboy": "Virtual Boy", "wii": "Wii", "wiiu": "Wii U", "windows": "PC (Microsoft Windows)", "wonderswan": "WonderSwan", "xbox": "Xbox", "xbox360": "Xbox 360",
    "zxspectrum": "ZX Spectrum",
}
OTHER = {"3ds": "n3ds", "fba": "arcade", "fbneo": "arcade", "famicom": "nes", "genesis": "megadrive", "gamecube": "gc", "ngc": "gc", "mame": "arcade", "megacd": "segacd", "pc": "windows",
         "ps1": "psx", "sms": "mastersystem", "superfamicom": "sfc", "tg16": "pcengine", "dc": "dreamcast"}


def console(name):
    short = re.sub(r"[^a-z0-9]", "", name.lower())
    return CONSOLES.get(OTHER.get(short, short)) or text(name, 60)


def _facts(folder):
    """What gamelist.xml says: {file name without its end: facts}."""
    path, out = os.path.join(folder, "gamelist.xml"), {}
    try:
        if os.path.islink(path) or os.path.getsize(path) > MOST_LIST:
            return out
        with open(path, "rb") as f:
            data = f.read(MOST_LIST)
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            return out  # a list of games needs neither, and both can do harm
        # Some programs put a second root behind the declaration, so give it one of ours
        data = re.sub(rb"^\s*(\xef\xbb\xbf)?\s*<\?xml[^>]*\?>", b"", data)
        root = ET.fromstring(b"<all>" + data + b"</all>")
    except (OSError, ET.ParseError, ValueError):
        return out
    for g in root.iter("game"):
        get = lambda k: g.findtext(k) or ""  # noqa: E731, B023
        stem = os.path.splitext(get("path").replace("\\", "/").rsplit("/", 1)[-1])[0]
        if not stem:
            continue
        year = re.match(r"(19|20)\d\d", get("releasedate"))
        try:
            score = round(min(1, max(0, float(get("rating") or 0))) * 100)
        except (ValueError, OverflowError):
            score = 0
        out[stem.casefold()] = {"name": text(get("name")), "about": text(get("desc"), 500), "year": int(year[0]) if year else None, "score": score, "players": text(get("players"), 12),
                                "genres": [x for x in (text(p, 40) for p in re.split(r"[/,]", get("genre"))) if x][:3]}
    return out


def _worth(folder):
    name = os.path.basename(folder).lower()
    return next((n for n, p in enumerate(PICTURES) if name.startswith(p)), len(PICTURES))


def read(root):
    """The games as RomM would give them, every name of every console, and which number is which file."""
    root, games, files, have = os.path.realpath(root), {}, {}, {}
    known = {}
    for folder, names in _walk(root):
        inside = os.path.relpath(folder, root)
        if inside == ".":
            continue
        top = inside.split(os.sep)[0]
        if top not in known:
            known[top] = _facts(os.path.join(root, top))
        for name in names:
            stem, ext = os.path.splitext(name)
            if (ext := ext.lower()) not in VIDEO and ext not in IMAGE:
                continue
            g = games.setdefault((top, TAIL.sub("", stem).casefold()), {"stem": TAIL.sub("", stem)})
            if ext in VIDEO:
                g.setdefault("video", (os.path.join(folder, name), VIDEO[ext]))
            elif "cover" not in g or _worth(folder) < g["worth"]:
                g["cover"], g["worth"] = (os.path.join(folder, name), IMAGE[ext]), _worth(folder)
    items = []
    for (top, key), g in sorted(games.items()):
        if "video" not in g:
            continue  # a picture alone is no game to show
        facts = known[top].get(key, {})
        gid = int(hashlib.sha256(f"{top}\0{key}".encode("utf-8", "surrogatepass")).hexdigest()[:16], 16) % (10**12 - 1) + 1
        name, place = facts.get("name") or title(re.sub(r"\s*[(\[][^)\]]*[)\]]", "", g["stem"]) or g["stem"]), console(top)
        for k, letter in (("video", "v"), ("cover", "p")):
            if k in g:
                files[f"{letter}{gid}"] = g[k]
        pic = f"media/game/p{gid}" if "cover" in g else None
        items.append({"score": 0, "players": "", "year": None, "genres": [], "about": "", **facts, "id": gid, "votes": 0, "name": name, "platform": place,
                      "video": f"media/game/v{gid}", "tube": None, "cover": pic, "small": pic, "own": True})
        have.setdefault(place, {"names": [], "ids": []})["names"].append(name)
    return items, have, files
