"""What a song says about itself: album, artist, title, number, year, and where its picture is in the file.

Only the first part of the file is read, and nothing in it is trusted: every length is checked."""

import re

PARTS = 3000  # no song has more parts than this
MOST = 1 << 20  # no text block is bigger than this
PICTURE = 15 << 20
KINDS = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"RIFF": "image/webp"}
ID3 = {"TALB": "album", "TPE2": "band", "TPE1": "by", "TIT2": "title", "TRCK": "no", "TPOS": "disc", "TDRC": "year", "TYER": "year",
       "TAL": "album", "TP2": "band", "TP1": "by", "TT2": "title", "TRK": "no", "TPA": "disc", "TYE": "year"}
VORBIS = {"album": "album", "albumartist": "band", "album artist": "band", "artist": "by", "title": "title", "tracknumber": "no", "discnumber": "disc", "date": "year", "year": "year"}
ATOMS = {b"\xa9alb": "album", b"aART": "band", b"\xa9ART": "by", b"\xa9nam": "title", b"\xa9day": "year"}


def read(path):
    """A small dict, empty when the song says nothing or is damaged."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            f.seek(0)
            kind = _id3 if head[:3] == b"ID3" else _flac if head[:4] == b"fLaC" else _ogg if head[:4] == b"OggS" else _mp4 if head[4:8] == b"ftyp" else None
            return _clean(kind(f)) if kind else {}
    except (OSError, ValueError, IndexError, LookupError):
        return {}


def _clean(raw):
    out = {}
    for k in ("album", "band", "by", "title"):
        v = re.sub(r"[\x00-\x1f\x7f\s]+", " ", raw.get(k) or "").strip()[:200].encode("utf-8", "replace").decode()
        if v:
            out[k] = v
    for k in ("no", "disc"):
        if m := re.match(r"\s*(\d{1,4})", raw.get(k) or ""):
            if int(m[1]):
                out[k] = int(m[1])
    if m := re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)", raw.get("year") or ""):
        out["year"] = int(m[0])
    if raw.get("pic"):
        out["pic"] = raw["pic"]
    return out


def _picture(f, start, length):
    """[start, length, kind] when there really is a picture."""
    if not 100 < length <= PICTURE:
        return None
    back = f.tell()
    f.seek(start)
    head = f.read(12)
    f.seek(back)
    return next(([start, length, k] for m, k in KINDS.items() if head.startswith(m) and (m != b"RIFF" or head[8:] == b"WEBP")), None)


def _seven(b):
    return b[0] << 21 | b[1] << 14 | b[2] << 7 | b[3]


def _id3(f):
    head, out = f.read(10), {}
    v, flags, end = head[3], head[5], 10 + _seven(head[6:10])
    if v not in (2, 3, 4):
        return out
    if flags & 0x40 and v > 2:  # more head
        n = f.read(4)
        f.seek((_seven(n) - 4 if v == 4 else int.from_bytes(n, "big")), 1)
    size = 6 if v == 2 else 10
    for _ in range(PARTS):
        if f.tell() + size >= end:
            break
        h = f.read(size)
        if len(h) < size or not h[0]:
            break
        name = h[:3 if v == 2 else 4].decode("latin-1")
        n = int.from_bytes(h[3:6], "big") if v == 2 else _seven(h[4:8]) if v == 4 else int.from_bytes(h[4:8], "big")
        start = f.tell()
        if start + n > end:
            break
        if name in ID3 and n < 5000:
            d = f.read(n)
            if d:
                out.setdefault(ID3[name], d[1:].decode(("latin-1", "utf-16", "utf-16-be", "utf-8")[min(d[0], 3)], "replace").strip("\0").split("\0")[0])
        elif name in ("APIC", "PIC") and not flags & 0x80 and (v == 2 or not h[9]):
            d = f.read(min(n, 600))
            # The words in front of the picture differ in length, so look for its first bytes
            at = min((i for i in (d.find(b"\xff\xd8\xff"), d.find(b"\x89PNG")) if i > 0), default=0)
            got = at and _picture(f, start + at, n - at)
            if got and ("pic" not in out or b"\x03" in d[:at][-80:]):
                out["pic"] = got
        f.seek(start + n)
    return out


def _comments(d):
    out, p = {}, 4 + int.from_bytes(d[:4], "little")
    count, p = int.from_bytes(d[p:p + 4], "little"), p + 4
    for _ in range(min(count, 500)):
        n = int.from_bytes(d[p:p + 4], "little")
        if p + 4 + n > len(d):
            break
        k, _, v = d[p + 4:p + 4 + min(n, 2000)].decode("utf-8", "replace").partition("=")
        if k.lower() in VORBIS:
            out.setdefault(VORBIS[k.lower()], v)
        p += 4 + n
    return out


def _flac(f):
    f.seek(4)
    out = {}
    for _ in range(PARTS):
        if len(h := f.read(4)) < 4:
            break
        n, start = int.from_bytes(h[1:], "big"), f.tell()
        if h[0] & 127 == 4 and n <= MOST:
            out.update(_comments(f.read(n)))
        elif h[0] & 127 == 6 and "pic" not in out:
            d = f.read(min(n, 2000))
            p = 8 + int.from_bytes(d[4:8], "big")
            p += 4 + int.from_bytes(d[p:p + 4], "big") + 16
            if p + 4 <= len(d) and (got := _picture(f, start + p + 4, int.from_bytes(d[p:p + 4], "big"))):
                out["pic"] = got
        f.seek(start + n)
        if h[0] & 128:
            break
    return out


def _ogg(f):
    data, packets = b"", 0
    while packets < 2 and len(data) < MOST and (h := f.read(27))[:4] == b"OggS":
        for n in f.read(h[26]):
            if packets == 1:
                data += f.read(n)
            else:
                f.seek(n, 1)
            if n < 255:
                packets += 1
                if packets == 2:
                    break
    for mark in (b"\x03vorbis", b"OpusTags"):
        if data.startswith(mark):
            return _comments(data[len(mark):])
    return {}


def _mp4(f):
    out = {}

    left = [PARTS]

    def walk(end, path, deep=0):
        while f.tell() + 8 <= end and left[0] and deep < 9:
            left[0] -= 1
            start, h = f.tell(), f.read(8)
            n, name = int.from_bytes(h[:4], "big"), h[4:]
            if n == 1:
                n = int.from_bytes(f.read(8), "big")
            if n == 0 or n < 8 or start + n > end:
                return
            if name in (b"moov", b"udta", b"ilst"):
                walk(start + n, name, deep + 1)
            elif name == b"meta":
                f.seek(4, 1)
                walk(start + n, name, deep + 1)
            elif path == b"ilst":
                f.seek(start + 24)
                if name in ATOMS and n < 5000:
                    out.setdefault(ATOMS[name], f.read(n - 24).decode("utf-8", "replace"))
                elif name in (b"trkn", b"disk") and 28 <= n < 100:
                    out["no" if name == b"trkn" else "disc"] = str(int.from_bytes(f.read(4), "big"))
                elif name == b"covr" and "pic" not in out and (got := _picture(f, start + 24, int.from_bytes(_at(f, start + 8, 4), "big") - 16)):
                    out["pic"] = got
            f.seek(start + n)

    f.seek(0, 2)
    size = f.tell()
    f.seek(0)
    walk(size, b"")
    return out


def _at(f, where, n):
    f.seek(where)
    return f.read(n)
