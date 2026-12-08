"""Upgrade notice. upgrade.sh on the host does the git work; the panel only reads
its result files in config/update/ and records what the user chose."""
import time

from . import store
from .store import PanelError

DIR = store.CONFIG / "update"
LATER_SECONDS = 86400


def read(name):
    path = DIR / name
    return path.read_text().strip() if path.exists() else ""


def info():
    status = dict(line.split("=", 1) for line in read("status").splitlines() if "=" in line)
    latest = status.get("latest", "")
    available = status.get("available") == "1"
    later = read("later")
    snoozed = later.isdigit() and time.time() < int(later)
    return {
        "available": available,
        "show": available and latest != read("skip") and not snoozed,
        "version": status.get("version", ""),
        "latest": latest[:7],
        "notes": read("notes").splitlines(),
        "checked_at": int(status.get("checked_at") or 0),
        "error": status.get("error", ""),
        "result": read("result"),
        "pending": (DIR / "request").exists(),
    }


def choose(choice):
    DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    if choice in ("install", "check"):
        if choice == "install":
            (DIR / "result").unlink(missing_ok=True)
        # A systemd path unit on the host picks this up.
        store.write_private(DIR / "request", "apply" if choice == "install" else "check")
    elif choice == "skip":
        latest = dict(line.split("=", 1) for line in read("status").splitlines() if "=" in line)
        store.write_private(DIR / "skip", latest.get("latest", ""))
    elif choice == "later":
        store.write_private(DIR / "later", str(int(time.time()) + LATER_SECONDS))
    else:
        raise PanelError("err.bad_request")
