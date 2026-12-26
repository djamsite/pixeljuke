"""Settings that come from the outside. Everything else is set in the browser."""

import ipaddress
import os
import pathlib

VERSION = "0.14.0"
AGENT = f"Pixeljuke/{VERSION}"
ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA = pathlib.Path(os.environ.get("PIXELJUKE_DATA", ROOT / "data")).resolve()
MUSIC = pathlib.Path(os.environ.get("PIXELJUKE_MUSIC", ROOT / "music")).resolve()
# Clips and pictures of games, for those who have no RomM
GAMES = pathlib.Path(os.environ.get("PIXELJUKE_GAMES", ROOT / "games")).resolve()
HOST = os.environ.get("PIXELJUKE_HOST", "127.0.0.1")
# What all uploads together may take on the disk.
UPLOAD_GB = int(os.environ.get("PIXELJUKE_UPLOAD_GB", "50"))
PORT = int(os.environ.get("PIXELJUKE_PORT", "8130"))
# A page on https may only show pictures and clips from https. So this is the https address of the same RomM, for pages opened over https.
ROMM_HTTPS = os.environ.get("PIXELJUKE_ROMM_HTTPS", "").rstrip("/")
# Set to 1 when the page is opened over https, so the sign-in cookie is never sent without it.
HTTPS = os.environ.get("PIXELJUKE_HTTPS", "") == "1"
# Addresses of your own proxy. Only from there we believe who the visitor is.
PROXY = [ipaddress.ip_network(p.strip(), strict=False) for p in os.environ.get("PIXELJUKE_PROXY", "").split(",") if p.strip()]
