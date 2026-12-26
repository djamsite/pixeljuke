"""One password, sign-in cookies, and a brake on guessing."""

import hashlib
import hmac
import secrets
import threading
import time

DAYS = 30
TRIES, WINDOW = 5, 60.0


class Denied(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Auth:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self.slow = threading.Lock()  # one password check at a time: each takes 32 MB
        self.failed = {}
        # Only the person who can read the program's output can do the first setup.
        self.code = None if store.get("password") else secrets.token_hex(4).upper()

    @property
    def needs_setup(self):
        return not self.store.get("password")

    def _hash(self, password, salt):
        with self.slow:
            return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26).hex()

    def _brake(self, who):
        now = time.monotonic()
        with self.lock:
            for k in [k for k, v in self.failed.items() if now - v[-1] > WINDOW]:
                del self.failed[k]
            if len([t for t in self.failed.get(who, []) if now - t < WINDOW]) >= TRIES:
                raise Denied(429, "Too many tries. Wait a minute.")
            # Counted before the check, so many tries at the same moment do not slip through
            self.failed[who] = (self.failed.get(who, []) + [now])[-TRIES:]

    def _right(self, who):
        with self.lock:
            self.failed.pop(who, None)

    @staticmethod
    def _good(password):
        if not isinstance(password, str) or not 10 <= len(password) <= 200:
            raise Denied(400, "Use a password of at least 10 characters.")

    def _save(self, password):
        salt = secrets.token_bytes(16)
        self.store.set(password={"salt": salt.hex(), "hash": self._hash(password, salt)}, sessions={})

    def setup(self, code, password, who):
        if not self.needs_setup:
            raise Denied(409, "The password is already set.")
        self._brake(who)
        if not hmac.compare_digest(str(code).strip().upper().encode(), self.code.encode()):
            raise Denied(403, "That is not the setup code.")
        self._right(who)
        self._good(password)
        with self.lock:
            if not self.needs_setup:
                raise Denied(409, "The password is already set.")
            self._save(password)
        return self._session()

    def _check(self, password, who):
        self._brake(who)
        saved = self.store.get("password")
        if not saved or not isinstance(password, str) or len(password) > 200 or not hmac.compare_digest(
                self._hash(password, bytes.fromhex(saved["salt"])), saved["hash"]):
            raise Denied(403, "Wrong password.")
        self._right(who)

    def login(self, password, who):
        self._check(password, who)
        return self._session()

    def change(self, old, new, who):
        self._check(old, who)
        self._good(new)
        self._save(new)  # signs out every other device too
        return self._session()

    def _session(self):
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self.store.lock:
            live = {k: v for k, v in self.store.get("sessions", {}).items() if v > now}
            live[self._key(token)] = now + DAYS * 86400
            self.store.set(sessions=live)
        return token

    @staticmethod
    def _key(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def valid(self, token):
        return bool(token) and self.store.get("sessions", {}).get(self._key(token), 0) > time.time()

    def logout(self, token):
        with self.store.lock:
            self.store.set(sessions={k: v for k, v in self.store.get("sessions", {}).items() if k != self._key(token)})
