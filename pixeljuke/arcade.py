"""Arcade games need their short name (samsho5.zip), and a library often has long ones.
We look at what is in the file (the names and checksums at its end, a few kilobytes) and find the
set in FinalBurn Neo's own list. The player then gets the file under the short name."""

import io
import json
import lzma
import os
import struct
import threading
import time
import xml.etree.ElementTree as ET

from .net import NetError, fetch

# The list of the very FinalBurn Neo the player carries: EmulatorJS 4.2 has FinalBurn Neo 1.0.0.03, build dedd04f.
# (The newest list also has games that build can't run yet.)
BUILD = "dedd04f"
DATS = "https://raw.githubusercontent.com/libretro/FBNeo/" + BUILD + "/dats/FinalBurn%20Neo%20(ClrMame%20Pro%20XML,%20{}%20only).dat"
KINDS = ("Neogeo", "Arcade")
FBNEO = [DATS.format(k) for k in KINDS]
# MAME 2003-Plus, the other arcade player: its own list says which games work ("preliminary" ones don't)
MAME2003 = ["https://raw.githubusercontent.com/libretro/mame2003-plus-libretro/master/metadata/mame2003-plus.xml"]
GITHUB = "https://raw.githubusercontent.com/libretro/FBNeo/"
TAIL = 1 << 16  # the end of a zip, where its list of files is
MOST_LIST = 4 << 20


def _num(b, i):
    """A 7z number: the first byte says how many bytes follow."""
    first, mask, extra = b[i], 0x80, 0
    while extra < 8 and first & mask:
        extra += 1
        mask >>= 1
    value = int.from_bytes(b[i + 1:i + 1 + extra], "little") if extra else 0
    if extra < 8:
        value |= (first & (mask - 1)) << (8 * extra)
    return value, i + 1 + extra


def _bits(b, i, n):
    out = [bool(b[i + k // 8] & (0x80 >> (k % 8))) for k in range(n)]
    return out, i + (n + 7) // 8


def _digests(b, i, n):
    every = b[i]
    i += 1
    have, i = ([True] * n, i) if every else _bits(b, i, n)
    crcs = []
    for h in have:
        if h:
            crcs.append(b[i:i + 4][::-1].hex())
            i += 4
        else:
            crcs.append(None)
    return crcs, i


def _streams(b, i):
    """A 7z StreamsInfo: where the packed data is, how it was packed, and the checksum of each file."""
    pack_pos, sizes, folders, unpack, crcs = 0, [], [], [], []
    while b[i] != 0:
        kind, i = b[i], i + 1
        if kind == 0x06:  # pack info
            pack_pos, i = _num(b, i)
            count, i = _num(b, i)
            while b[i] != 0:
                k, i = b[i], i + 1
                if k == 0x09:
                    for _ in range(count):
                        s, i = _num(b, i)
                        sizes.append(s)
                elif k == 0x0A:
                    _, i = _digests(b, i, count)
            i += 1
        elif kind == 0x07:  # unpack info
            assert b[i] == 0x0B
            n, i = _num(b, i + 1)
            assert b[i] == 0  # folders are right here
            i += 1
            for _ in range(n):
                coders, i = _num(b, i)
                outs, folder = 0, []
                for _ in range(coders):
                    flag = b[i]
                    i += 1
                    cid = b[i:i + (flag & 0x0F)]
                    i += flag & 0x0F
                    nin = nout = 1
                    if flag & 0x10:
                        nin, i = _num(b, i)
                        nout, i = _num(b, i)
                    props = b""
                    if flag & 0x20:
                        size, i = _num(b, i)
                        props, i = b[i:i + size], i + size
                    outs += nout
                    folder.append((cid, props, nin))
                for _ in range(outs - 1):  # bind pairs
                    _, i = _num(b, i)
                    _, i = _num(b, i)
                packed = sum(c[2] for c in folder) - (outs - 1)
                if packed > 1:
                    for _ in range(packed):
                        _, i = _num(b, i)
                folders.append({"coders": folder, "outs": outs})
            assert b[i] == 0x0C
            i += 1
            for f in folders:
                f["sizes"] = []
                for _ in range(f["outs"]):
                    s, i = _num(b, i)
                    f["sizes"].append(s)
                f["size"] = f["sizes"][-1]  # the last coder's output is the folder's
            while b[i] != 0:
                k, i = b[i], i + 1
                if k == 0x0A:
                    got, i = _digests(b, i, len(folders))
                    for f, c in zip(folders, got):
                        f["crc"] = c
            i += 1
        elif kind == 0x08:  # substreams: the files in each folder
            per = [1] * len(folders)
            while b[i] != 0:
                k, i = b[i], i + 1
                if k == 0x0D:
                    for n in range(len(folders)):
                        per[n], i = _num(b, i)
                elif k == 0x09:
                    for f, n in zip(folders, per):
                        f["files"] = []
                        for _ in range(max(0, n - 1)):
                            v, i = _num(b, i)
                            f["files"].append(v)
                elif k == 0x0A:
                    unknown = sum(n for f, n in zip(folders, per) if not (n == 1 and f.get("crc")))
                    got, i = _digests(b, i, unknown)
                    it = iter(got)
                    for f, n in zip(folders, per):
                        crcs.extend([f["crc"]] if n == 1 and f.get("crc") else [next(it) for _ in range(n)])
            i += 1
            for f, n in zip(folders, per):
                f["files"] = (f.get("files") or [])[:max(0, n - 1)] if n else []
                if n:
                    f["files"].append(f["size"] - sum(f["files"]))
            if not crcs:
                crcs = [f.get("crc") for f, n in zip(folders, per) if n == 1]
        else:
            raise ValueError("unknown 7z part")
    if not crcs:
        crcs = [f.get("crc") for f in folders]
    return {"pos": pack_pos, "sizes": sizes, "folders": folders, "crcs": [c for c in crcs if c]}, i + 1


def _unpack(coders, data, size):
    cid, props, _ = coders[0]
    if len(coders) != 1:
        raise ValueError("packed in many steps")
    if cid == b"\x03\x01\x01":
        d = props[0]
        lc, d = d % 9, d // 9
        filt = {"id": lzma.FILTER_LZMA1, "dict_size": int.from_bytes(props[1:5], "little"), "lc": lc, "lp": d % 5, "pb": d // 5}
    elif cid == b"\x21":
        p = props[0]
        filt = {"id": lzma.FILTER_LZMA2, "dict_size": 0xFFFFFFFF if p >= 40 else (2 | (p & 1)) << (p // 2 + 11)}
    elif cid == b"\x00":
        return data[:size]
    else:
        raise ValueError("packed in a way we don't read")
    return lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[filt]).decompress(data, max_length=size)


def _header(read, total):
    """The list of a .7z, unpacked when it is packed itself."""
    sig = read(0, 32)
    if sig[:6] != b"7z\xbc\xaf\x27\x1c":
        raise ValueError("not a 7z")
    at, size = struct.unpack("<QQ", sig[12:28])
    if size > MOST_LIST or 32 + at + size > total:
        raise ValueError("odd 7z")
    head = read(32 + at, size)
    if head[0] == 0x17:  # the list itself is packed
        info, _ = _streams(head, 1)
        f = info["folders"][0]
        packed = read(32 + info["pos"], sum(info["sizes"][:1]))
        head = _unpack(f["coders"], packed, f["size"])
    if head[0] != 0x01:
        raise ValueError("odd 7z")
    if head[1] in (0x02, 0x03):  # archive properties: not in game sets
        raise ValueError("7z with extras")
    if head[1] != 0x04:
        return None, [], head
    info, i = _streams(head, 2)
    names, empty = [], []
    if head[i] == 0x05:
        count, i = _num(head, i + 1)
        while head[i] != 0:
            kind, i = head[i], i + 1
            size, i = _num(head, i)
            data, i = head[i:i + size], i + size
            if kind == 0x0E:
                empty, _ = _bits(data, 0, count)
            elif kind == 0x11 and data[:1] == b"\0":
                names = data[1:].decode("utf-16-le").split("\0")[:count]
        names = [n for n, e in zip(names, empty or [False] * len(names)) if not e]
    return info, names, head


def list_7z(read, total):
    """The checksums of the files in a .7z. read(start, length) gives bytes of the file."""
    info, _, _ = _header(read, total)
    return set(info["crcs"]) if info else set()


def unpack_7z(read, total, out):
    """A .7z made into a .zip at out (the player's FinalBurn Neo reads only zips). Files come out one by one."""
    import zipfile
    info, names, _ = _header(read, total)
    if not info or not names:
        raise ValueError("an empty 7z")
    it, at = iter(names), 32 + info["pos"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f, packed in zip(info["folders"], info["sizes"]):
            cid, props, _ = f["coders"][0]
            if len(f["coders"]) != 1:
                raise ValueError("packed in many steps")
            if cid == b"\x00":
                dec = None
            else:
                d = props[0]
                filt = ({"id": lzma.FILTER_LZMA1, "dict_size": int.from_bytes(props[1:5], "little"), "lc": d % 9, "lp": (d // 9) % 5, "pb": d // 45}
                        if cid == b"\x03\x01\x01" else {"id": lzma.FILTER_LZMA2, "dict_size": 1 << 30} if cid == b"\x21" else None)
                if not filt:
                    raise ValueError("packed in a way we don't read")
                dec = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[filt])
            pos, left_in, buf = at, packed, b""
            for size in f.get("files") or [f["size"]]:
                with z.open(next(it), "w", force_zip64=size > (1 << 31)) as dst:
                    left = size
                    while left:
                        if not buf:
                            if dec is None:
                                chunk = read(pos, min(1 << 20, left_in))
                                pos, left_in, buf = pos + len(chunk), left_in - len(chunk), chunk
                            else:
                                if dec.needs_input and left_in:
                                    chunk = read(pos, min(1 << 20, left_in))
                                    pos, left_in = pos + len(chunk), left_in - len(chunk)
                                else:
                                    chunk = b""
                                buf = dec.decompress(chunk, max_length=1 << 20)
                            if not buf and not left_in and (dec is None or dec.needs_input or dec.eof):
                                raise ValueError("the 7z ends early")
                        take, buf = buf[:left], buf[left:]
                        dst.write(take)
                        left -= len(take)
            at += packed


def list_zip(read, total):
    """The checksums of the files in a .zip, and their names, from its central directory."""
    tail = read(max(0, total - TAIL), min(total, TAIL))
    end = tail.rfind(b"PK\x05\x06")
    if end < 0:
        raise ValueError("not a zip")
    count, size, at = struct.unpack("<HII", tail[end + 10:end + 20])
    if size > MOST_LIST:
        raise ValueError("odd zip")
    start = total - len(tail)
    cd = tail[at - start:at - start + size] if at >= start else read(at, size)
    out, names, i = set(), [], 0
    while i + 46 <= len(cd) and cd[i:i + 4] == b"PK\x01\x02":
        crc, = struct.unpack("<I", cd[i + 16:i + 20])
        n, e, c = struct.unpack("<HHH", cd[i + 28:i + 34])
        name = cd[i + 46:i + 46 + n].decode("utf-8", "replace")
        if not name.endswith("/"):
            out.add("%08x" % crc)
            names.append(name)
        i += 46 + n + e + c
    return out, names


def _games(whole):
    for _, g in ET.iterparse(io.BytesIO(whole), events=("end",)):
        if g.tag == "game":
            yield _, g


def _whole(url, tries=3):
    """A list, all of it: a cut-off answer is tried again, and never half used."""
    for n in range(tries):
        try:
            with fetch(url, lambda u: u.startswith("https://raw.githubusercontent.com/libretro/"), timeout=90, outside=True) as r:
                want = int(r.headers.get("Content-Length") or 0)
                body = r.read(64 << 20)
            if not want or len(body) == want:
                return body
        except (NetError, OSError):
            if n == tries - 1:
                raise
        time.sleep(2 + 3 * n)
    raise NetError("The list came cut off.")


class Sets:
    """An arcade player's sets, fetched once from its own list and kept in data/emu."""

    def __init__(self, folder, name=f"fbneo-sets-{BUILD}", urls=None):
        self.file, self.urls = folder / f"{name}.json", urls or FBNEO
        self.lock = threading.Lock()
        self.sets = None
        self.crc = None

    def _load(self):
        with self.lock:
            if self.sets is not None:
                return
            try:
                sets = json.loads(self.file.read_text("utf-8"))
            except (OSError, ValueError):
                sets = {}
                for url in self.urls:
                    whole, before = _whole(url), len(sets)
                    try:
                        for _, g in _games(whole):
                            if g.tag != "game":
                                continue
                            roms = [[x.get("crc").lower(), int(x.get("size") or 0), 1 if x.get("merge") else 0] for x in g.iter("rom") if x.get("crc")]
                            drv = g.find("driver")
                            sets[g.get("name")] = {"p": g.get("cloneof"), "b": g.get("romof") if g.get("romof") != g.get("cloneof") else None,
                                                   "bios": g.get("isbios") == "yes" or g.get("runnable") == "no", "r": roms,
                                                   "bad": drv is not None and drv.get("status") == "preliminary"}
                            g.clear()
                    except ET.ParseError:
                        # The MAME 2003-Plus list comes cut off in its last game: what came before is good
                        if len(sets) - before < 1000:
                            raise
                self.file.parent.mkdir(parents=True, exist_ok=True)
                part = self.file.with_suffix(".part")
                part.write_text(json.dumps(sets, separators=(",", ":")), "utf-8")
                os.replace(part, self.file)
            crc = {}
            for name, s in sets.items():
                for r in s["r"]:
                    crc.setdefault(r[0], []).append(name)
            self.sets, self.crc = sets, crc

    def bios_of(self, name):
        """The BIOS set a game needs, through its parent: neogeo for all Neo Geo games."""
        self._load()
        s = self.sets.get(name) or {}
        b = s.get("b") or (self.sets.get(s.get("p")) or {}).get("b")
        return b if b and (self.sets.get(b) or {}).get("bios") else None

    def is_bios(self, name):
        self._load()
        return bool((self.sets.get(name) or {}).get("bios"))

    def info(self, name):
        self._load()
        return self.sets.get(name) or {}

    def find(self, have, stem=""):
        """The set these checksums are: (name, needs its parent's file too)."""
        self._load()
        bios = {r[0] for n, s in self.sets.items() if s["bios"] for r in s["r"]}
        best = None
        for name in {n for c in have for n in self.crc.get(c, ())}:
            s = self.sets[name]
            if s["bios"]:
                continue
            need = {r[0] for r in s["r"]} - bios
            own = {r[0] for r in s["r"] if not r[2]} - bios
            # Whole own files first, then the file's own name if it is a set, then the closest fit
            score = (len(own & have) / max(1, len(own)), name == stem, len(need & have) / max(1, len(need)), -len(need - have), -len(have - need))
            if not best or score > best[0]:
                best = (score, name)
        if not best or best[0][0] < 1:
            return None, False
        return best[1], best[0][2] < 1 and bool(self.sets[best[1]].get("p"))
