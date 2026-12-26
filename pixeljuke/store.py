"""A small JSON file that is never left half written."""

import json
import os
import threading


class Store:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.data = {}
        # A damaged file stops the start. Going on with nothing would open the setup page to anybody.

    def get(self, key, default=None):
        with self.lock:
            return self.data.get(key, default)

    def set(self, **changes):
        with self.lock:
            new = {**self.data, **changes}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part = self.path.with_suffix(".part")
            with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
                json.dump(new, f, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(part, self.path)
            self.data = new
