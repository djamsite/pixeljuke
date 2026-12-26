"""Asking other servers, with limits: how long, how much, and where a redirect may go."""

import http.client
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from .config import AGENT


class NetError(Exception):
    code = 0  # the error number of the other server, if it gave one


class _Guard(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if req.get_method() not in ("GET", "HEAD") or not self.allowed(newurl):
            raise NetError("The server sent us to another address.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _outside(address, timeout=None, source_address=None):
    """Opens a connection, but only to the internet. It checks the very address it then uses."""
    last = OSError("No address.")
    for family, kind, proto, _, where in socket.getaddrinfo(*address, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(where[0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast:
            raise OSError("This address is inside the house.")
        s = socket.socket(family, kind, proto)
        try:
            s.settimeout(timeout)
            s.connect(where)
            return s
        except OSError as e:
            s.close()
            last = e
    raise last


class _Http(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _outside


class _Https(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = _outside


class _OutHttp(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Http, req)


class _OutHttps(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req)


def fetch(url, allowed, headers=None, timeout=20, body=None, method="GET", outside=False):
    """Opens url. allowed(url) decides about the address itself and about every redirect.
    outside=True never connects to an address inside the house."""
    if not allowed(url):
        raise NetError("This address is not allowed.")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, **(headers or {})}, data=body, method=method)
    try:
        return urllib.request.build_opener(_Guard(allowed), *((_OutHttp, _OutHttps, urllib.request.ProxyHandler({})) if outside else ())).open(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        e.close()
        err = NetError(f"The server answered with error {e.code}.")
        err.code = e.code
        raise err from None
    except (urllib.error.URLError, OSError, ValueError):
        raise NetError("The server does not answer.") from None


def fetch_json(url, allowed, headers=None, timeout=20, most=32 << 20, body=None, method="GET"):
    try:
        with fetch(url, allowed, headers, timeout, body, method) as r:
            answer = r.read(most + 1)
        if len(answer) > most:
            raise NetError("The answer is too big.")
        return json.loads(answer)
    except (OSError, ValueError):
        raise NetError("The server gave an answer we cannot read.") from None


def web_url(text, most=500):
    """The address if it is a plain http or https one, otherwise None."""
    if not isinstance(text, str) or len(text) > most or any(ord(c) < 33 for c in text):
        return None
    try:
        p = urllib.parse.urlsplit(text)
        p.port  # noqa: B018 - raises on a bad port
    except ValueError:
        return None
    return text if p.scheme in ("http", "https") and p.hostname and not p.username and not p.password else None
