"""Albums sent in from the browser. They get a folder and file names made by us; the sender's names are only text."""

import json
import os
import re
import secrets
import shutil
import threading

from . import config
from .freemusic import text
from .library import AUDIO, IMAGE, title
from .net import NetError

MOST_SONG, MOST_PICTURE, MOST_TRACKS = 500 << 20, 15 << 20, 2000
REF = re.compile(r"[0-9a-f]{16}")


def looks_right(ext, head):
    """The first bytes must fit the ending, so a page or a program cannot pose as a song."""
    mpeg = len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0
    return {".mp3": head[:3] == b"ID3" or mpeg, ".aac": head[:3] == b"ID3" or mpeg, ".flac": head[:4] == b"fLaC" or head[:3] == b"ID3",
            ".ogg": head[:4] == b"OggS", ".oga": head[:4] == b"OggS", ".opus": head[:4] == b"OggS", ".m4a": head[4:8] == b"ftyp",
            ".wav": head[:4] == b"RIFF" and head[8:12] == b"WAVE", ".png": head[:8] == b"\x89PNG\r\n\x1a\n",
            ".jpg": head[:3] == b"\xff\xd8\xff", ".jpeg": head[:3] == b"\xff\xd8\xff", ".webp": head[:4] == b"RIFF" and head[8:12] == b"WEBP"}.get(ext, False)


class Uploads:
    def __init__(self, folder, library):
        self.folder, self.library = folder, library
        self.lock = threading.Lock()
        self.used = None  # bytes of all uploads, counted once and then kept up to date
        self.known = None  # where an album came from: {path on the sender's disk: [our folders]}

    def tidy(self):
        """At the start: throw away what a stop in the middle left behind."""
        for p in self.folder.iterdir() if self.folder.is_dir() else ():
            if REF.fullmatch(p.name):
                for part in p.glob(".part-*"):
                    part.unlink(missing_ok=True)
                if not any(f.suffix in AUDIO for f in p.iterdir()):
                    shutil.rmtree(p, ignore_errors=True)

    def _folder(self, ref):
        if not isinstance(ref, str) or not REF.fullmatch(ref) or not (self.folder / ref).is_dir():
            raise NetError("This album is not here any more.")
        return self.folder / ref

    def new(self, name, by, group="", src="", files=()):
        """A new album, or the one that was already sent from the same place, with the files it has."""
        name, src = text(name, 120), src[:500] if isinstance(src, str) else ""
        if not name:
            raise NetError("Give the album a name.")
        with self.lock:
            if src and (found := self._sent(src, files)):
                return found
            ref = secrets.token_hex(8)
            (self.folder / ref).mkdir(parents=True)
            self._write(self.folder / ref, {"title": name, "creator": text(by, 120), "group": text(group, 60), "src": src, "files": {}, "tracks": {}})
            if src:
                self.known.setdefault(src, []).append(ref)
        return {"id": ref, "have": {}}

    def _sent(self, src, files):
        if self.known is None:
            self.known = {}
            for p in self.folder.glob("*/info.json"):
                try:
                    old = json.loads(p.read_text(encoding="utf-8")).get("src")
                except (OSError, ValueError, AttributeError):
                    continue
                if old:
                    self.known.setdefault(old, []).append(p.parent.name)
        some = {(f[0], f[1]) for f in (files if isinstance(files, list) else [])[:20] if isinstance(f, list) and len(f) == 2 and isinstance(f[0], str) and isinstance(f[1], int)}
        for ref in self.known.get(src, []):
            try:
                have = json.loads((self.folder / ref / "info.json").read_text(encoding="utf-8"))["files"]
            except (OSError, ValueError, KeyError):
                continue
            # Two folders can both be called "Greatest Hits": it is the same one only if a file is the same.
            if not have or some & set(have.items()):
                return {"id": ref, "have": have}
        return None

    def _all(self):
        if self.used is None:
            self.used = sum(p.stat().st_size for p in self.folder.rglob("*") if p.is_file())
        return self.used

    @staticmethod
    def _write(folder, info):
        part = folder / ".part-info"
        part.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        os.replace(part, folder / "info.json")

    def file(self, ref, name, length, stream):
        folder = self._folder(ref)
        ext = os.path.splitext(name)[1].lower()
        if ext not in AUDIO and ext not in IMAGE:
            raise NetError("Only music files and a cover picture.")
        if not 0 < length <= (MOST_SONG if ext in AUDIO else MOST_PICTURE):
            raise NetError("This file is empty or too big.")
        with self.lock:
            if self._all() + length > config.UPLOAD_GB << 30:
                raise NetError(f"There is no room left for it. Uploads may take {config.UPLOAD_GB} GB in all.")
            if shutil.disk_usage(folder).free < length + (500 << 20):
                raise NetError("There is no room left for it: the disk is full.")
            self.used += length
        kept = False
        part = folder / f".part-{secrets.token_hex(4)}"
        try:
            left = length
            with open(part, "wb") as out:
                while left:
                    chunk = stream.read(min(1 << 18, left))
                    if not chunk:
                        raise NetError("The upload stopped.")
                    if left == length and not looks_right(ext, chunk[:16]):
                        raise NetError("This is not a real " + ext[1:] + " file.")
                    out.write(chunk)
                    left -= len(chunk)
            with self.lock:
                if ext in IMAGE:
                    for old in folder.glob("cover.*"):
                        self.used -= old.stat().st_size
                        old.unlink()
                    os.replace(part, folder / ("cover" + ext))
                    kept = True
                info = json.loads((folder / "info.json").read_text(encoding="utf-8"))
                info.setdefault("files", {})[name[:255]] = length
                if kept:
                    return self._write(folder, info)
                if len(info["tracks"]) >= MOST_TRACKS:
                    raise NetError("The album is full.")
                number = 1 + max((int(n[:4]) for n in info["tracks"]), default=0)
                own = f"{number:04d}{ext}"
                os.replace(part, folder / own)
                kept = True
                info["tracks"][own] = title(text(name))
                self._write(folder, info)
        finally:
            part.unlink(missing_ok=True)
            if not kept:
                with self.lock:
                    self.used -= length

    def remove(self, ref):
        folder = self._folder(ref)
        with self.lock:
            shutil.rmtree(folder)
            self.used = self.known = None
        self.library.scan()
