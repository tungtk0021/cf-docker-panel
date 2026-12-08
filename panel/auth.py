"""Password hashing, in-memory sessions and brute-force limiting."""
import base64
import hashlib
import hmac
import secrets
import threading
import time

from . import store

IDLE = 30 * 60
WINDOW = 15 * 60
MAX_PER_PEER = 5
MAX_TOTAL = 30


def _scrypt(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def hash_password(password):
    salt = secrets.token_bytes(16)
    return ":".join(base64.b64encode(part).decode() for part in (salt, _scrypt(password, salt)))


def verify_password(password, stored):
    salt, digest = (base64.b64decode(part) for part in stored.split(":"))
    return hmac.compare_digest(_scrypt(password, salt), digest)


def set_admin(account):
    state = store.load()
    state["admin"] = {"username": account["username"], "email": account["email"],
                      "hash": hash_password(account["password"])}
    store.save(state)
    store.SETUP_CODE_FILE.unlink(missing_ok=True)


class Sessions:
    """Kept in memory only. The password stays here so that services installed later
    can get the same account; it is never written to disk."""

    def __init__(self):
        self.items = {}
        self.failures = []  # (time, peer, login)
        self.lock = threading.Lock()

    def locked(self, peer, login=""):
        with self.lock:
            cutoff = time.time() - WINDOW
            self.failures = [f for f in self.failures if f[0] > cutoff]
            # Behind the tunnel all visitors share one peer address (the headers are not
            # trusted, anyone on the local network could forge them), so count per name
            # too: one user's typos must not lock the others out. MAX_TOTAL caps guessing.
            return (sum(f[1:] == (peer, login.lower()) for f in self.failures) >= MAX_PER_PEER
                    or len(self.failures) >= MAX_TOTAL)

    def fail(self, peer, login=""):
        with self.lock:
            self.failures.append((time.time(), peer, login.lower()))

    def create(self, username, password="", stamp=""):
        """`stamp` is the password hash at sign-in: once it changes, the session is void."""
        sid = secrets.token_urlsafe(32)
        with self.lock:
            self.items[sid] = {"username": username, "password": password, "stamp": stamp,
                               "csrf": secrets.token_urlsafe(24), "seen": time.time()}
        return sid

    def get(self, sid):
        with self.lock:
            now = time.time()
            self.items = {k: v for k, v in self.items.items() if now - v["seen"] < IDLE}
            session = self.items.get(sid)
            if session:
                session["seen"] = now
            return session

    def drop(self, sid):
        with self.lock:
            self.items.pop(sid, None)
