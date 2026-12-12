"""HTTPS server for the setup wizard and the management panel."""
import hashlib
import hmac
import json
import os
import ssl
import subprocess
import threading
import traceback
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import auth, core, custom, databases, docker, store, upgrade, users
from .cloudflare import Cloudflare
from .store import PanelError

SESSIONS = auth.Sessions()
PLAIN_HTTP = os.environ.get("CFP_HTTP") == "1"  # development only
DUMMY_HASH = auth.hash_password("no such user")  # same work whether the name exists or not

# Lowest role allowed to call each action. A path that is not listed does not exist.
NEEDS = {
    **dict.fromkeys(("/api/logout", "/api/lang", "/api/me/password"), "viewer"),
    **dict.fromkeys(("/api/app/toggle", "/api/backup", "/api/repair", "/api/update", "/api/upgrade"), "operator"),
    **dict.fromkeys(("/api/setup", "/api/zones", "/api/settings", "/api/app/install", "/api/app/configure",
                     "/api/app/remove", "/api/custom/add", "/api/custom/delete", "/api/route/add",
                     "/api/route/remove", "/api/users/add", "/api/users/update", "/api/users/delete",
                     "/api/db/list", "/api/db/add", "/api/db/reset", "/api/db/delete"), "admin"),
}


def allowed(user, role):
    return users.ROLES.index(user["role"]) >= users.ROLES.index(role)


def current_user(session):
    """Looked up on every request, so disabling, deleting or demoting applies at once."""
    if not session:
        return None
    if not session["username"]:  # signed in with the setup code, before any account exists
        return {"username": "", "email": "", "role": "admin"} if store.load()["admin"] is None else None
    user = users.get(session["username"])
    if not user or user["disabled"] or user["hash"] != session["stamp"]:
        return None
    return user


STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


class Job:
    """The one background operation. Progress is polled by the browser."""

    def __init__(self):
        self.running = False
        self.log = []
        self.error = None
        self.number = 0
        self.lock = threading.Lock()

    def snapshot(self):
        return {"number": self.number, "running": self.running, "log": self.log, "error": self.error}

    def start(self, work):
        with self.lock:
            if self.running:
                raise store.Busy()
            self.running, self.log, self.error = True, [], None
            self.number += 1

        def log(key, **params):
            self.log.append({"key": key, "params": params})
            print("job:", key, params, flush=True)

        def run():
            try:
                with store.operation_lock():
                    work(log)
            except PanelError as error:
                self.error = {"key": error.key, "params": error.params}
                print("job failed:", error, flush=True)
            except Exception as error:  # report anything else instead of hanging the UI
                traceback.print_exc()
                self.error = {"key": "err.internal", "params": {"message": str(error)}}
            finally:
                self.running = False

        threading.Thread(target=run, daemon=True).start()


JOB = Job()


def languages():
    found = {}
    for path in sorted(store.LANG_DIR.glob("*.json")):
        found[path.stem] = json.loads(path.read_text()).get("lang.name", path.stem)
    return found


def overview(session, user):
    admin = allowed(user, "admin")
    state = store.load()
    statuses = docker.statuses()
    apps = []
    for app_id, app in docker.catalog().items():
        item = state["apps"].get(app_id)
        entry = {"id": app_id, "name": app["name"], "system": app.get("system", False),
                 "required": app.get("required", False), "default_subdomain": app.get("subdomain", ""),
                 "auto_account": bool(app.get("provision")), "manual_account": app.get("manual_account", False),
                 "custom": app["custom"], "desc": app.get("desc", ""), "internal": app.get("internal", False),
                 "require_access": app.get("require_access", False), "path": app.get("path", ""),
                 "status": statuses.get(app_id), "installed": bool(item)}
        if item:
            entry.update(subdomain=item["subdomain"], access=item["access"], ready=item["ready"],
                         enabled=not item.get("disabled"))
            if app.get("database"):
                entry["storage"] = "postgres" if (store.DATA / app_id / ".postgres").exists() else "sqlite"
            if admin and app.get("show_secret"):
                entry["secret"] = item["secret"]
        if app.get("host_ssh"):
            entry.update(host_ssh=True, ssh_port=(item or {}).get("ssh_port"))
        if app.get("system"):
            entry["installed"] = state["setup_done"]
        apps.append(entry)
    return {
        "setup_done": state["setup_done"], "domain": state["domain"], "apps": apps,
        "me": {k: user[k] for k in ("username", "email", "role")},
        "users": users.public() if admin else [],
        "zone_id": state["zone_id"] if admin else "",
        "access_emails": state["access_emails"] if admin else [],
        "panel": state["panel"] if admin else store.default_state()["panel"],
        "routes": state["routes"] if admin else [],
        "has_token": admin and bool(store.read_secret("cf_api_token")),
        "backups": sorted((p.name for p in store.BACKUPS.glob("backup-*.tar.gz")), reverse=True),
        "has_password": bool(session.get("password")), "job": JOB.snapshot(),
        "database": {"ready": databases.installed()} if admin else None,
        "upgrade": upgrade.info(),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "cfp"
    sys_version = ""
    timeout = 30

    def log_message(self, fmt, *args):
        pass

    # --- helpers ---------------------------------------------------------
    def send(self, status, body, content_type="application/json", cookie=None):
        if content_type == "application/json":
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if not PLAIN_HTTP:
            self.send_header("Strict-Transport-Security", "max-age=86400")
        if cookie is not None:
            secure = "" if PLAIN_HTTP else "; Secure"
            self.send_header("Set-Cookie", f"cfp={cookie}; Path=/; HttpOnly; SameSite=Strict{secure}")
        self.end_headers()
        self.wfile.write(body)

    def session_id(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie["cfp"].value if "cfp" in cookie else ""

    def signed_in(self):
        """(session, user). A void session is dropped, with the password it holds."""
        session = SESSIONS.get(self.session_id())
        user = current_user(session)
        if session and not user:
            SESSIONS.drop(self.session_id())
        return session, user

    def body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 <= length <= 65536:
            raise PanelError("err.bad_request")
        raw = self.rfile.read(length)  # always drain, or the client sees a reset
        # JSON content type forces a CORS preflight, which cross-site pages fail.
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            raise PanelError("err.bad_request")
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise PanelError("err.bad_request") from None
        if not isinstance(data, dict):
            raise PanelError("err.bad_request")
        return data

    # --- routes ----------------------------------------------------------
    def do_GET(self):
        try:
            path = self.path.split("?")[0]
            if path in STATIC:
                name, kind = STATIC[path]
                return self.send(200, (store.WEB_DIR / name).read_bytes(), kind)
            if path == "/api/health":
                return self.send(200, {"ok": True})
            if path == "/api/languages":
                return self.send(200, languages())
            if path.startswith("/api/lang/"):
                code = path.rsplit("/", 1)[1]
                if code not in languages():
                    return self.send(404, {})
                return self.send(200, json.loads((store.LANG_DIR / f"{code}.json").read_text()))
            session, user = self.signed_in()
            if path == "/api/session":
                state = store.load()
                return self.send(200, {
                    "first_run": state["admin"] is None, "logged_in": bool(user),
                    "csrf": session["csrf"] if user else "", "lang": state["lang"],
                })
            if not user:
                return self.send(401, {"error": {"key": "err.login_required"}})
            if path == "/api/overview":
                return self.send(200, overview(session, user))
            if path == "/api/job":
                return self.send(200, JOB.snapshot())
            return self.send(404, {})
        except PanelError as error:
            self.send(400, {"error": {"key": error.key, "params": error.params}})

    def do_POST(self):
        try:
            data = self.body()
            if self.path == "/api/login":
                return self.login(data)
            session, user = self.signed_in()
            if not user or not hmac.compare_digest(
                    session["csrf"], self.headers.get("X-CSRF-Token", "")):
                return self.send(401, {"error": {"key": "err.login_required"}})
            if self.path not in NEEDS:
                return self.send(404, {})
            if not allowed(user, NEEDS[self.path]):
                return self.send(403, {"error": {"key": "err.forbidden"}})
            return self.action(self.path, data, session, user)
        except PanelError as error:
            self.send(400, {"error": {"key": error.key, "params": error.params}})

    def login(self, data):
        peer = self.client_address[0]
        login = str(data.get("username", "")).strip()[:200]
        if SESSIONS.locked(peer, login):
            return self.send(HTTPStatus.TOO_MANY_REQUESTS, {"error": {"key": "err.locked"}})
        first_run = store.load()["admin"] is None
        secret = str(data.get("password", ""))[:200]
        if first_run:
            ok = hmac.compare_digest(secret.strip().encode(), store.setup_code().encode())
            username, password, stamp = "", "", ""
        else:
            user = users.find(login)
            password_ok = auth.verify_password(secret, user["hash"] if user else DUMMY_HASH)
            ok = bool(password_ok and user and not user["disabled"])
            username, password, stamp = (user["username"], secret, user["hash"]) if ok else ("", "", "")
        if not ok:
            SESSIONS.fail(peer, login)
            return self.send(401, {"error": {"key": "err.bad_login"}})
        sid = SESSIONS.create(username, password, stamp)
        self.send(200, {"csrf": SESSIONS.get(sid)["csrf"]}, cookie=sid)

    def action(self, path, data, session, user):
        state = store.load()
        if path == "/api/logout":
            SESSIONS.drop(self.session_id())
            return self.send(200, {}, cookie="")
        if path == "/api/lang":
            if allowed(user, "admin") and data.get("lang") in languages() and not JOB.running:
                state["lang"] = data["lang"]
                store.save(state)
            return self.send(200, {})
        if path == "/api/zones":
            token = str(data.get("api_token", "")).strip() or store.read_secret("cf_api_token")
            if not token:
                raise PanelError("err.no_token")
            return self.send(200, {"zones": Cloudflare(token).zones()})

        if path == "/api/me/password":
            if not auth.verify_password(str(data.get("current", ""))[:200], user.get("hash") or DUMMY_HASH):
                raise PanelError("err.bad_password")
            users.change(user["username"], password=data.get("password"))
            session.update(password=str(data.get("password")), stamp=users.get(user["username"])["hash"])
            return self.send(200, {})
        if path.startswith("/api/users/"):
            name = str(data.get("username", ""))
            if path == "/api/users/add":
                users.add(name, data.get("email"), data.get("role"), data.get("password"))
            elif path == "/api/users/delete":
                users.delete(name, user["username"])
            else:
                if name == user["username"] and data.get("password") is not None:
                    raise PanelError("err.user_self")  # own password: /api/me/password
                users.change(name, user["username"], data.get("role"), data.get("disabled"), data.get("password"))
            return self.send(200, {"users": users.public()})

        if path == "/api/db/list":
            return self.send(200, {"databases": databases.listing()})
        if path.startswith("/api/db/"):
            # Answered directly, but never while a job runs: a backup stops the database.
            with store.operation_lock():
                if path == "/api/db/add":
                    return self.send(200, databases.add(data.get("name")))
                if path == "/api/db/reset":
                    return self.send(200, databases.reset(data.get("name")))
                if path == "/api/db/delete":
                    databases.delete(data.get("name"))
                return self.send(200, {"databases": databases.listing()})

        if path == "/api/upgrade":
            if data.get("choice") not in ("check", "later") and not allowed(user, "admin"):
                return self.send(403, {"error": {"key": "err.forbidden"}})
            if data.get("choice") == "install" and JOB.running:
                raise store.Busy()
            upgrade.choose(data.get("choice"))
            return self.send(200, upgrade.info())

        account = {"username": user["username"], "email": user["email"], "password": session.get("password", "")}
        if path == "/api/setup":
            if state["setup_done"]:
                raise PanelError("err.already_setup")
            if state["admin"]:  # retry after a failed run: the account is already fixed
                if not session.get("password"):
                    raise PanelError("err.login_required")
                data.update(username=account["username"], email=account["email"],
                            password=session["password"])
            else:
                new = {k: str(data.get(k, "")).strip() for k in ("username", "email")}
                new["password"] = str(data.get("password", ""))
                core.check_account(new)
                auth.set_admin(new)
                session.update(username=new["username"], password=new["password"],
                               stamp=users.get(new["username"])["hash"])
            JOB.start(lambda log: core.setup(data, log))
        elif path == "/api/app/install":
            JOB.start(lambda log: core.install_app(
                data.get("id"), data.get("subdomain"), data.get("access"), account, log,
                bool(data.get("overwrite_dns"))))
        elif path == "/api/app/configure":
            JOB.start(lambda log: core.configure_app(
                data.get("id"), data.get("subdomain"), data.get("access"), log,
                bool(data.get("overwrite_dns")), data.get("ssh_port")))
        elif path == "/api/app/toggle":
            JOB.start(lambda log: core.set_enabled(data.get("id"), bool(data.get("enabled")), log))
        elif path == "/api/custom/add":
            JOB.start(lambda log: custom.add(data, account, log))
        elif path == "/api/custom/delete":
            JOB.start(lambda log: custom.delete(data.get("id"), bool(data.get("delete_data")), log))
        elif path == "/api/app/remove":
            JOB.start(lambda log: core.remove_app(data.get("id"), bool(data.get("delete_data")), log))
        elif path == "/api/route/add":
            JOB.start(lambda log: core.add_route(data, log))
        elif path == "/api/route/toggle":
            JOB.start(lambda log: core.set_route_enabled(data.get("id"), bool(data.get("enabled")), log))
        elif path == "/api/route/remove":
            JOB.start(lambda log: core.remove_route(data.get("id"), log))
        elif path == "/api/settings":
            JOB.start(lambda log: core.settings(data, log))
        elif path == "/api/repair":
            JOB.start(core.up)
        elif path == "/api/backup":
            JOB.start(core.backup)
        elif path == "/api/update":
            JOB.start(core.update)
        else:
            return self.send(404, {})
        self.send(202, JOB.snapshot())


class Server(ThreadingHTTPServer):
    daemon_threads = True
    context = None

    def finish_request(self, request, client_address):
        # Runs in the per-connection thread, so a slow TLS handshake blocks nobody else.
        if self.context:
            try:
                request.settimeout(15)
                request = self.context.wrap_socket(request, server_side=True)
            except (ssl.SSLError, OSError):
                return
        super().finish_request(request, client_address)
        if self.context:
            request.close()


def tls_context():
    tls = store.CONFIG / "tls"
    cert, key = tls / "cert.pem", tls / "key.pem"
    if not cert.exists() or not key.exists():
        tls.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825",
             "-subj", "/CN=cf-docker-panel", "-keyout", str(key), "-out", str(cert)],
            check=True, capture_output=True)
        key.chmod(0o600)
    digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest().upper()
    print("TLS SHA-256:", ":".join(digest[i:i + 2] for i in range(0, 64, 2)), flush=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context


def main():
    store.init_dirs()
    host = os.environ.get("CFP_LISTEN", "0.0.0.0")
    port = int(os.environ.get("CFP_LISTEN_PORT", core.PANEL_PORT))
    server = Server((host, port), Handler)
    if not PLAIN_HTTP:
        server.context = tls_context()
    if store.load()["admin"] is None:
        store.setup_code()
    print(f"cf-docker-panel listening on {host}:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
