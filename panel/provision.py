"""Create the shared admin account inside each service.

A service is only published to the Internet after its provisioner succeeds, so an
unclaimed setup screen is never exposed. Provisioners are safe to run again: if an
account already exists (for example after moving to a new server) they do nothing.
"""
import json
import time
import urllib.error
import urllib.request

from . import databases, docker, store
from .store import PanelError


def http(method, url, body=None, headers=None):
    req = urllib.request.Request(
        url, method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def wait_for(url, app_id, seconds=240, ready=lambda body: True):
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            status, body = http("GET", url)
            if status < 500 and ready(body):
                return status, body
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            pass
        time.sleep(2)
    raise PanelError("err.app_not_ready", app=app_id)


def need(account, app_id):
    if not account.get("password"):
        raise PanelError("err.need_password", app=app_id)


def check(status, body, app_id):
    if status >= 300:
        raise PanelError("err.provision", app=app_id, message=body.decode(errors="replace")[:200])


def portainer(account, secret):
    base = f"http://{docker.address('portainer')}:9000/api"
    wait_for(f"{base}/system/status", "portainer")
    status, _ = wait_for(f"{base}/users/admin/check", "portainer")
    if status == 204:
        return
    if status != 404:  # setup window (5 minutes) has expired: restart to reopen it
        docker.compose("portainer", "restart")
        base = f"http://{docker.address('portainer')}:9000/api"
        wait_for(f"{base}/system/status", "portainer")
    need(account, "portainer")
    check(*http("POST", f"{base}/users/admin/init",
                {"Username": account["username"], "Password": account["password"]},
                {"X-Setup-Token": secret}), "portainer")


def npm(account, secret):
    base = f"http://{docker.address('npm')}:81/api"
    status, body = wait_for(f"{base}/", "npm")
    if status == 200 and json.loads(body).get("setup"):
        return
    need(account, "npm")
    check(*http("POST", f"{base}/users", {
        "name": account["username"], "nickname": account["username"], "email": account["email"],
        "auth": {"type": "password", "secret": account["password"]},
    }), "npm")


def n8n(account, secret):
    base = f"http://{docker.address('n8n')}:5678/rest"
    # While migrating, n8n answers 200 with a plain "starting up" page: wait for JSON.
    status, body = wait_for(f"{base}/settings", "n8n", seconds=420,
                            ready=lambda body: body.lstrip().startswith(b"{"))
    check(status, body, "n8n")
    management = json.loads(body).get("data", {}).get("userManagement", {})
    if management.get("showSetupOnFirstLoad") is False:
        return
    need(account, "n8n")
    check(*http("POST", f"{base}/owner/setup", {
        "email": account["email"], "firstName": account["username"], "lastName": "Admin",
        "password": account["password"],
    }), "n8n")


def dozzle(account, secret):
    users = store.DATA / "dozzle" / "data" / "users.yml"
    if users.exists():
        return
    need(account, "dozzle")
    result = docker.compose(
        "dozzle", "run", "--rm", "--no-deps", "-T", "dozzle", "generate", account["username"],
        "--password", account["password"], "--email", account["email"], "--name", account["username"],
    )
    if "users:" not in result.stdout:
        raise PanelError("err.provision", app="dozzle", message="unexpected output")
    store.write_private(users, result.stdout[result.stdout.index("users:"):])
    docker.compose("dozzle", "restart")


def filebrowser(account, secret):
    marker = store.DATA / "filebrowser" / "config" / ".account-created"
    if marker.exists():
        return
    need(account, "filebrowser")
    # The database is locked while the server runs, so stop it first.
    docker.compose("filebrowser", "stop")
    base = ["run", "--rm", "--no-deps", "-T", "--entrypoint", "filebrowser", "filebrowser"]
    db = ["--database", "/database/filebrowser.db"]
    docker.compose("filebrowser", *base, "config", "init", *db, check=False)
    docker.compose("filebrowser", *base, "config", "set", "--address", "0.0.0.0", "--port", "80",
                   "--root", "/srv", *db)
    added = docker.compose("filebrowser", *base, "users", "add", account["username"],
                           account["password"], "--perm.admin", *db, check=False)
    if added.returncode != 0:
        docker.compose("filebrowser", *base, "users", "update", account["username"],
                       "--password", account["password"], "--perm.admin", *db)
    # The first start created an "admin" user and printed its password to the log: remove it.
    if account["username"] != "admin":
        docker.compose("filebrowser", *base, "users", "rm", "admin", *db, check=False)
    store.write_private(marker, "ok\n")
    marker.chmod(0o644)
    docker.compose("filebrowser", "up", "-d")


def postgres(account, secret):
    """No panel account here. Wait until it answers, then make the shown password true:
    the image only reads it on the very first start, and a reinstall has a new one."""
    # -h: the temporary server of the first start listens on the socket only.
    deadline = time.time() + 120
    while docker.compose("postgres", "exec", "-T", "postgres", "pg_isready", "-q", "-h", "127.0.0.1",
                         check=False).returncode != 0:
        if time.time() > deadline:
            raise PanelError("err.app_not_ready", app="postgres")
        time.sleep(2)
    quoted = secret.replace("'", "''")
    databases.psql(f"ALTER ROLE postgres PASSWORD '{quoted}';")


PROVISIONERS = {"portainer": portainer, "npm": npm, "n8n": n8n, "dozzle": dozzle,
                "filebrowser": filebrowser, "postgres": postgres}
