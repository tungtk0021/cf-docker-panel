"""Paths, persistent state and secrets. Everything lives inside the project folder."""
import contextlib
import fcntl
import json
import os
import secrets
import threading
from pathlib import Path

ROOT = Path(os.environ.get("CFP_ROOT") or Path(__file__).resolve().parent.parent)
PREFIX = os.environ.get("CFP_PREFIX", "cfp")
NETWORK = f"{PREFIX}_edge"

APPS_DIR = ROOT / "apps"
WEB_DIR = ROOT / "web"
LANG_DIR = ROOT / "lang"
CONFIG = ROOT / "config"
CUSTOM_APPS = CONFIG / "apps"  # services added from the panel
SECRETS = CONFIG / "secrets"
DATA = ROOT / "data"
BACKUPS = ROOT / "backups"
STATE_FILE = CONFIG / "state.json"
SETUP_CODE_FILE = CONFIG / "setup-code"

CLOUDFLARED_UID = 65532
_thread_lock = threading.Lock()


class PanelError(Exception):
    """An error shown to the user. `key` is looked up in lang/*.json."""

    def __init__(self, key, **params):
        super().__init__(f"{key} {params}" if params else key)
        self.key = key
        self.params = params


class Busy(PanelError):
    def __init__(self):
        super().__init__("err.busy")


def init_dirs():
    for path in (CONFIG, SECRETS, DATA, BACKUPS):
        path.mkdir(parents=True, exist_ok=True)
    for path in (CONFIG, SECRETS, BACKUPS):
        path.chmod(0o700)


def write_private(path, text, uid=None, mode=0o600):
    """Atomic write that is never readable by others, not even briefly."""
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    os.chmod(tmp, mode)
    if uid is not None and os.geteuid() == 0:
        os.chown(tmp, uid, uid)
    os.replace(tmp, path)


def default_state():
    return {
        "schema": 1,
        "setup_done": False,
        "lang": "vi",
        "domain": "",
        "zone_id": "",
        "account_id": "",
        "tunnel_id": "",
        "admin": None,
        "access_emails": [],
        "panel": {"publish": False, "subdomain": "panel", "access": False},
        "apps": {},      # id -> {subdomain, access, ready, secret}
        "routes": [],    # {id, hostname, zone_id, service, access, no_tls_verify}
        "dns": {},       # hostname -> {zone_id, record_id}
        "access_apps": {},  # hostname -> Cloudflare Access application id
    }


def load():
    state = default_state()
    if STATE_FILE.exists():
        state.update(json.loads(STATE_FILE.read_text()))
    return state


def save(state):
    write_private(STATE_FILE, json.dumps(state, indent=2, ensure_ascii=False))


def read_secret(name):
    path = SECRETS / name
    return path.read_text().strip() if path.exists() else ""


def write_secret(name, value, uid=None, mode=0o600):
    write_private(SECRETS / name, value, uid=uid, mode=mode)


def setup_code():
    """One-time code that proves the visitor has shell access to this server."""
    if not SETUP_CODE_FILE.exists():
        write_private(SETUP_CODE_FILE, secrets.token_urlsafe(9))
    return SETUP_CODE_FILE.read_text().strip()


@contextlib.contextmanager
def operation_lock():
    """Only one change at a time, across the web server and the terminal CLI."""
    if not _thread_lock.acquire(blocking=False):
        raise Busy()
    try:
        with open(CONFIG / ".lock", "w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Busy() from None
            yield
    finally:
        _thread_lock.release()
