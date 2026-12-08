"""Panel accounts and roles, in config/users.json.

Not part of state.json: long jobs save their own copy of the state and would undo a
change made meanwhile. Until the first change the file does not exist and the account
created at setup (state["admin"]) is the only user, an admin.
"""
import contextlib
import fcntl
import json
import threading

from . import auth, core, store
from .store import PanelError

ROLES = ("viewer", "operator", "admin")  # each one may do everything the one before may
_lock = threading.Lock()


def path():
    return store.CONFIG / "users.json"


def load():
    if path().exists():
        return json.loads(path().read_text())
    admin = store.load()["admin"]
    if not admin:
        return {}
    return {admin["username"]: {"email": admin["email"], "hash": admin["hash"], "role": "admin", "disabled": False}}


def get(username):
    user = load().get(username)
    return dict(user, username=username) if user else None


def find(login):
    """By username or email address, as typed on the sign-in page."""
    for name, user in load().items():
        if login == name or login.lower() == user["email"].lower():
            return dict(user, username=name)
    return None


def public():
    return [{"username": name, "email": u["email"], "role": u["role"], "disabled": u["disabled"]}
            for name, u in load().items()]


@contextlib.contextmanager
def editing():
    """Change users safely across the web server and the terminal. Saved only if nothing raised."""
    with _lock, open(store.CONFIG / ".users.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        users = load()
        yield users
        if not any(u["role"] == "admin" and not u["disabled"] for u in users.values()):
            raise PanelError("err.last_admin")
        store.write_private(path(), json.dumps(users, indent=2, ensure_ascii=False))


def check_role(role):
    if role not in ROLES:
        raise PanelError("err.bad_request")


def add(username, email, role, password):
    account = {"username": str(username).strip(), "email": str(email).strip(), "password": str(password)}
    core.check_account(account)
    check_role(role)
    with editing() as users:
        if any(account["username"].lower() == name.lower() or account["email"].lower() == u["email"].lower()
               for name, u in users.items()):
            raise PanelError("err.user_exists")
        users[account["username"]] = {"email": account["email"], "hash": auth.hash_password(account["password"]),
                                      "role": role, "disabled": False}


def change(username, actor=None, role=None, disabled=None, password=None):
    """`actor` is the signed-in user; the terminal passes none and may change anyone."""
    with editing() as users:
        user = users.get(username)
        if not user:
            raise PanelError("err.user_unknown")
        if actor == username and (disabled or role not in (None, user["role"])):
            raise PanelError("err.user_self")
        if role is not None:
            check_role(role)
            user["role"] = role
        if disabled is not None:
            user["disabled"] = bool(disabled)
        if password is not None:
            core.check_account({"username": username, "email": user["email"], "password": str(password)})
            user["hash"] = auth.hash_password(str(password))


def delete(username, actor=None):
    with editing() as users:
        if username not in users:
            raise PanelError("err.user_unknown")
        if actor == username:
            raise PanelError("err.user_self")
        del users[username]
