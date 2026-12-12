"""All operations. The web server and the terminal CLI both call these functions.

`account` is {username, email, password}; the password is only ever held in memory.
`log(key, **params)` reports progress; the keys are translated from lang/*.json.
"""
import hashlib
import hmac
import os
import re
import secrets
import shutil
import socket
import tarfile
import time

from . import databases, docker, hostssh, provision, store
from .cloudflare import Cloudflare
from .store import PanelError

PANEL_PORT = 8443
KEEP_BACKUPS = 5
LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{2,31}$")
SERVICE = re.compile(r"^(http|https|tcp|ssh|rdp)://[A-Za-z0-9._\[\]:-]+(/[^\s]*)?$")


# --- validation -------------------------------------------------------------
def clean_subdomain(value):
    value = str(value or "").strip().lower()
    if value == "@" or (value and all(LABEL.match(part) for part in value.split("."))):
        return value
    raise PanelError("err.subdomain", value=value)


def fqdn(subdomain, domain):
    return domain if subdomain == "@" else f"{subdomain}.{domain}"


def clean_emails(value):
    items = value if isinstance(value, list) else re.split(r"[,\s]+", str(value or ""))
    emails = [item.strip().lower() for item in items if item.strip()]
    for email in emails:
        if not EMAIL.match(email):
            raise PanelError("err.email", value=email)
    return emails


def check_account(account):
    if not USERNAME.match(account.get("username", "")):
        raise PanelError("err.username")
    if not EMAIL.match(account.get("email", "")):
        raise PanelError("err.email", value=account.get("email", ""))
    password = account.get("password", "")
    # The union of what the services demand (n8n requires an uppercase letter and a digit).
    mixed = all(re.search(p, password) for p in (r"[a-z]", r"[A-Z]", r"\d"))
    if not 12 <= len(password) <= 64 or not mixed:
        raise PanelError("err.password_weak")


def client():
    token = store.read_secret("cf_api_token")
    if not token:
        raise PanelError("err.no_token")
    return Cloudflare(token)


def all_hostnames(state):
    """hostname -> {zone_id, service, access, no_tls_verify} for everything that should be public."""
    apps = docker.catalog()
    wanted = {}

    def add(host, zone, service, access, no_tls=False, kind="self_hosted"):
        if host in wanted:
            raise PanelError("err.hostname_used", hostname=host)
        wanted[host] = {"zone_id": zone, "service": service, "access": access, "no_tls_verify": no_tls,
                        "access_type": kind}

    for app_id, item in state["apps"].items():
        if item.get("ready") and not item.get("disabled") and app_id in apps \
                and not apps[app_id].get("internal"):
            app = apps[app_id]
            add(fqdn(item["subdomain"], state["domain"]), state["zone_id"],
                f"{app.get('scheme', 'http')}://{app_id}:{app['port']}", item.get("access", False),
                kind=app.get("access_type", "self_hosted"))
    for route in state["routes"]:
        if route.get("disabled"):
            continue
        add(route["hostname"], route["zone_id"], route["service"], route["access"], route["no_tls_verify"])
    panel = state["panel"]
    if panel["publish"]:
        add(fqdn(panel["subdomain"], state["domain"]), state["zone_id"],
            f"https://panel:{PANEL_PORT}", panel["access"], True)
    return wanted


# --- Cloudflare synchronisation ----------------------------------------------
def sync(state, log, overwrite=False):
    """Make Cloudflare match the state. Access is applied before a name goes public
    and removed only after the name is gone, so there is no unprotected window."""
    cf = client()
    account, tunnel = state["account_id"], state["tunnel_id"]
    wanted = all_hostnames(state)

    for host, item in wanted.items():
        if item["access"]:
            if not state["access_emails"]:
                raise PanelError("err.access_needs_email")
            log("log.access_on", hostname=host)
            state["access_apps"][host] = cf.put_access_app(
                account, host, state["access_emails"], state["access_apps"].get(host), item["access_type"])
            store.save(state)

    rules = []
    for host, item in wanted.items():
        rule = {"hostname": host, "service": item["service"]}
        if item["no_tls_verify"]:
            rule["originRequest"] = {"noTLSVerify": True}
        rules.append(rule)
    cf.set_ingress(account, tunnel, rules)

    for host, item in wanted.items():
        log("log.dns", hostname=host)
        record = cf.point_to_tunnel(item["zone_id"], host, tunnel, overwrite or host in state["dns"])
        state["dns"][host] = {"zone_id": item["zone_id"], "record_id": record}
        store.save(state)

    for host in [h for h in state["dns"] if h not in wanted]:
        log("log.dns_remove", hostname=host)
        cf.remove_tunnel_record(state["dns"][host]["zone_id"], host, tunnel)
        del state["dns"][host]
        store.save(state)

    for host in [h for h in state["access_apps"] if h not in wanted or not wanted[h]["access"]]:
        log("log.access_off", hostname=host)
        cf.delete_access_app(account, state["access_apps"][host])
        del state["access_apps"][host]
        store.save(state)


def check_conflicts(cf, state, hosts):
    """Fail early, before anything is installed, if a DNS name is already in use."""
    taken = []
    for host, zone in hosts:
        if host not in state["dns"] and cf.dns_records(zone, host):
            taken.append(host)
    if taken:
        raise PanelError("err.dns_conflict", hostname=", ".join(taken))


# --- services ------------------------------------------------------------------
def prepare_dirs(app):
    base = store.DATA / app["id"]
    for name in app.get("data_dirs", ["data"]):
        path = base / name
        new = not path.exists()
        path.mkdir(parents=True, exist_ok=True)
        if new and "owner" in app and os.geteuid() == 0:
            os.chown(path, app["owner"], app["owner"])


def database_env(app, secret):
    """A service that can use PostgreSQL gets the shared one. An installation that already
    has its own SQLite file stays on it: nothing is moved, so nothing seems to vanish."""
    if not app.get("database"):
        return {}
    base = store.DATA / app["id"]
    marker = base / ".postgres"
    if not marker.exists() and (base / app["database"]).exists():
        return {}
    # Derived, so nothing more to store; a reinstall has a new secret and sets it again.
    password = hmac.new(secret.encode(), b"database", hashlib.sha256).hexdigest()
    values = databases.ensure(app["id"], password)
    marker.write_text("This service keeps its data in the shared PostgreSQL.\n")
    return values


def start_app(state, app_id, log, pull=False):
    app = docker.catalog()[app_id]
    item = state["apps"].get(app_id, {})
    hostname = fqdn(item["subdomain"], state["domain"]) if item.get("subdomain") else ""
    prepare_dirs(app)
    extra_env = database_env(app, item.get("secret", ""))
    if app.get("host_ssh"):
        item["ssh_port"] = hostssh.port()  # it may have been changed on the machine itself
        store.save(state)
        extra_env["CFP_SSH_PORT"] = item["ssh_port"]
    docker.write_env(app_id, hostname, item.get("secret", ""), extra_env)
    # Services built from a git repository have nothing to pull: rebuild them instead.
    slow = {"timeout": 3600} if app.get("build") else {}
    if pull:
        log("log.pull", app=app["name"])
        docker.compose(app_id, *(("build", "--pull") if app.get("build") else ("pull", "-q")), **slow)
    log("log.start", app=app["name"])
    # The tunnel token is a mounted file: recreate so a replaced file is picked up.
    extra = ["--force-recreate"] if app_id == "cloudflared" else []
    docker.compose(app_id, "up", "-d", "--remove-orphans", *extra, **slow)  # pulls or builds if missing


def deploy_app(state, app_id, account, log):
    """Start, create the account, and only then mark the service publishable."""
    app = docker.catalog()[app_id]
    start_app(state, app_id, log)
    provisioner = provision.PROVISIONERS.get(app.get("provision"))
    if provisioner:
        log("log.account", app=app["name"])
        provisioner(account, state["apps"][app_id]["secret"])
    state["apps"][app_id]["ready"] = True
    store.save(state)


def app_entry(app, subdomain, access):
    """An internal service has no name at all; "require_access" cannot be switched off."""
    internal = app.get("internal")
    return {"subdomain": "" if internal else clean_subdomain(subdomain or app["subdomain"]),
            "access": not internal and bool(access or app.get("require_access")),
            "ready": False, "secret": secrets.token_urlsafe(32)}


def public_hosts(state, item):
    """[(hostname, zone)] of an installed service: none for an internal one."""
    return [(fqdn(item["subdomain"], state["domain"]), state["zone_id"])] if item["subdomain"] else []


def ensure_tunnel(cf, state, log):
    if not (state["tunnel_id"] and cf.tunnel_exists(state["account_id"], state["tunnel_id"])):
        server = os.environ.get("CFP_SERVER_NAME") or socket.gethostname()
        name = f"{store.PREFIX}-{server[:20]}-{secrets.token_hex(3)}"
        log("log.tunnel_create", name=name)
        state["tunnel_id"] = cf.create_tunnel(state["account_id"], name)
        state["dns"] = {}
        store.save(state)
    token = cf.tunnel_token(state["account_id"], state["tunnel_id"])
    store.write_secret("tunnel_token", token, uid=store.CLOUDFLARED_UID, mode=0o400)


def find_zone(cf, zone_id):
    for zone in cf.zones():
        if zone["id"] == zone_id:
            return zone
    raise PanelError("err.zone")


# --- operations ------------------------------------------------------------------
def setup(payload, log):
    """First installation. Safe to run again after a failure."""
    state = store.load()
    if state["setup_done"]:
        raise PanelError("err.already_setup")
    account = {k: str(payload.get(k, "")).strip() for k in ("username", "email")}
    account["password"] = str(payload.get("password", ""))
    check_account(account)
    token = str(payload.get("api_token", "")).strip() or store.read_secret("cf_api_token")
    cf = Cloudflare(token)
    log("log.verify_token")
    zone = find_zone(cf, payload.get("zone_id"))

    if state["account_id"] != zone["account_id"]:
        state["tunnel_id"] = ""
    state.update(domain=zone["name"], zone_id=zone["id"], account_id=zone["account_id"],
                 access_emails=clean_emails(payload.get("access_emails")) or [account["email"].lower()])

    catalog = docker.catalog()
    chosen = payload.get("apps") or {}
    previous = state["apps"]
    state["apps"] = {}
    for app_id, app in catalog.items():
        if app.get("system") or not (app.get("required") or app_id in chosen):
            continue
        option = chosen.get(app_id) or {}
        entry = app_entry(app, option.get("subdomain"), option.get("access"))
        if app_id in previous:
            entry["secret"] = previous[app_id]["secret"]
        state["apps"][app_id] = entry
    panel = payload.get("panel") or {}
    state["panel"] = {"publish": bool(panel.get("publish")), "access": bool(panel.get("access")),
                      "subdomain": clean_subdomain(panel.get("subdomain") or "panel")}

    names = [item["subdomain"] for item in state["apps"].values() if item["subdomain"]]
    if state["panel"]["publish"]:
        names.append(state["panel"]["subdomain"])
    if len(names) != len(set(names)):
        raise PanelError("err.hostname_used", hostname=", ".join(sorted(names)))
    overwrite = bool(payload.get("overwrite_dns"))
    if not overwrite:
        check_conflicts(cf, state, [(fqdn(n, zone["name"]), zone["id"]) for n in names])

    store.write_secret("cf_api_token", token)
    store.save(state)

    docker.ensure_network()
    ensure_tunnel(cf, state, log)
    start_app(state, "cloudflared", log)
    for app_id in state["apps"]:
        deploy_app(state, app_id, account, log)
    sync(state, log, overwrite)
    state["setup_done"] = True
    store.save(state)
    log("log.done")


def require_setup():
    state = store.load()
    if not state["setup_done"]:
        raise PanelError("err.not_setup")
    return state


def install_app(app_id, subdomain, access, account, log, overwrite=False):
    state = require_setup()
    app = docker.catalog().get(app_id)
    if not app or app.get("system"):
        raise PanelError("err.unknown_app")
    entry = app_entry(app, subdomain, access)
    old = state["apps"].get(app_id)
    if old:
        if old.get("ready"):
            raise PanelError("err.already_installed")
        entry["secret"] = old["secret"]
    state["apps"][app_id] = entry
    if entry["access"] and not state["access_emails"]:
        raise PanelError("err.access_needs_email")
    probe = dict(state, apps={**state["apps"], app_id: dict(entry, ready=True)})
    all_hostnames(probe)  # raises if the name is already taken here
    if not overwrite:
        check_conflicts(client(), state, public_hosts(state, entry))
    store.save(state)
    deploy_app(state, app_id, account, log)
    sync(state, log, overwrite)
    log("log.done")


def change_ssh_port(state, item, value, log):
    """Move the machine's sshd, and every custom route that pointed at the old port with it."""
    value = str(value).strip()
    if not (value.isdigit() and (int(value) == 22 or 1024 <= int(value) <= 65535)):
        raise PanelError("err.ssh_port", message="22, 1024-65535")
    old = hostssh.port()
    if int(value) == old:
        return
    item["ssh_port"] = hostssh.port(int(value))
    log("log.ssh_port", port=item["ssh_port"])
    for route in state["routes"]:
        if route["service"] == f"ssh://host.docker.internal:{old}":
            route["service"] = f"ssh://host.docker.internal:{item['ssh_port']}"
    store.save(state)


def configure_app(app_id, subdomain, access, log, overwrite=False, ssh_port=None):
    state = require_setup()
    item = state["apps"].get(app_id)
    app = docker.catalog().get(app_id)
    if not item or not app or app.get("internal"):
        raise PanelError("err.unknown_app")
    item["subdomain"] = clean_subdomain(subdomain or item["subdomain"])
    item["access"] = bool(access or app.get("require_access"))
    all_hostnames(state)
    if not overwrite:
        check_conflicts(client(), state, public_hosts(state, item))
    store.save(state)
    if ssh_port and app.get("host_ssh"):
        change_ssh_port(state, item, ssh_port, log)
    if not item.get("disabled"):
        start_app(state, app_id, log)
    sync(state, log, overwrite)
    log("log.done")


def set_enabled(app_id, enabled, log):
    """Switch an installed service off (stopped and unpublished, data kept) or on again."""
    state = require_setup()
    app = docker.catalog().get(app_id)
    item = state["apps"].get(app_id)
    if app and app.get("system"):  # turning the tunnel off would cut every domain
        raise PanelError("err.required_app")
    if not app or not item or not item.get("ready"):
        raise PanelError("err.unknown_app")
    if app.get("required") and not enabled:
        raise PanelError("err.required_app")
    item["disabled"] = not enabled
    all_hostnames(state)  # the name may have been given to something else meanwhile
    if enabled:
        check_conflicts(client(), state, public_hosts(state, item))
    store.save(state)
    if enabled:
        start_app(state, app_id, log)
        sync(state, log)
    else:
        sync(state, log)  # unpublish before stopping
        log("log.stop", app=app["name"])
        docker.write_env(app_id, "", item["secret"])
        docker.compose(app_id, "stop")
    log("log.done")


def remove_app(app_id, delete_data, log):
    state = require_setup()
    app = docker.catalog().get(app_id)
    if not app or app_id not in state["apps"]:
        raise PanelError("err.unknown_app")
    if app.get("required"):
        raise PanelError("err.required_app")
    state["apps"][app_id]["ready"] = False  # unpublish first
    store.save(state)
    sync(state, log)
    log("log.stop", app=app["name"])
    docker.write_env(app_id, "", state["apps"][app_id]["secret"])
    docker.compose(app_id, "down", "--remove-orphans")
    if delete_data:
        log("log.delete_data", app=app["name"])
        if (store.DATA / app_id / ".postgres").exists():
            databases.drop(app_id)
        shutil.rmtree(store.DATA / app_id, ignore_errors=True)
    del state["apps"][app_id]
    store.save(state)
    log("log.done")


def add_route(payload, log):
    state = require_setup()
    zone = find_zone(client(), payload.get("zone_id") or state["zone_id"])
    if zone["account_id"] != state["account_id"]:
        raise PanelError("err.zone")
    service = str(payload.get("service", "")).strip()
    if not SERVICE.match(service):
        raise PanelError("err.service")
    route = {
        "id": secrets.token_hex(4),
        "hostname": fqdn(clean_subdomain(payload.get("subdomain")), zone["name"]),
        "zone_id": zone["id"],
        "service": service,
        "access": bool(payload.get("access")),
        "no_tls_verify": bool(payload.get("no_tls_verify")),
    }
    state["routes"].append(route)
    all_hostnames(state)
    overwrite = bool(payload.get("overwrite_dns"))
    if not overwrite:
        check_conflicts(client(), state, [(route["hostname"], zone["id"])])
    if route["access"] and not state["access_emails"]:
        raise PanelError("err.access_needs_email")
    store.save(state)
    sync(state, log, overwrite)
    log("log.done")


def set_route_enabled(route_id, enabled, log):
    """Turn one mapping off (DNS and tunnel route go away) or back on."""
    state = require_setup()
    route = next((r for r in state["routes"] if r["id"] == route_id), None)
    if not route:
        raise PanelError("err.service")
    route["disabled"] = not enabled
    store.save(state)
    sync(state, log)
    log("log.done")


def remove_route(route_id, log):
    state = require_setup()
    state["routes"] = [r for r in state["routes"] if r["id"] != route_id]
    store.save(state)
    sync(state, log)
    log("log.done")


def settings(payload, log):
    state = require_setup()
    token = str(payload.get("api_token", "")).strip()
    if token:
        find_zone(Cloudflare(token), state["zone_id"])
        store.write_secret("cf_api_token", token)
    if "access_emails" in payload:
        state["access_emails"] = clean_emails(payload["access_emails"])
    if "panel" in payload:
        panel = payload["panel"]
        state["panel"] = {"publish": bool(panel.get("publish")), "access": bool(panel.get("access")),
                          "subdomain": clean_subdomain(panel.get("subdomain") or "panel")}
    all_hostnames(state)
    store.save(state)
    sync(state, log)
    log("log.done")


def up(log, pull=False):
    """Bring everything back from the saved state (reboot, new server, upgrade)."""
    state = require_setup()
    docker.ensure_network()
    ensure_tunnel(client(), state, log)
    start_app(state, "cloudflared", log, pull)
    catalog = docker.catalog()  # in "order": the database before the services that use it
    for app_id, app in catalog.items():
        item = state["apps"].get(app_id)
        # A required internal service may have appeared with an upgrade: install it now.
        if app.get("required") and app.get("internal") and not (item and item.get("ready")):
            state["apps"].setdefault(app_id, app_entry(app, None, False))
            deploy_app(state, app_id, {}, log)
    for app_id in catalog:
        item = state["apps"].get(app_id)
        # A half-installed service is not published and must not break the whole run.
        if item and item.get("ready") and not item.get("disabled"):
            start_app(state, app_id, log, pull)
    sync(state, log)
    log("log.done")


def backup(log):
    """Consistent snapshot of config/ and data/: services are paused while copying."""
    state = store.load()
    name = f"backup-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    statuses = docker.statuses()
    running = [a for a in docker.catalog() if statuses.get(a) == "running" and a in state["apps"]]
    try:
        for app_id in reversed(running):  # the database stops last and starts first
            log("log.stop", app=app_id)
            docker.compose(app_id, "stop")
        log("log.backup", name=name)
        partial = store.BACKUPS / f".{name}.partial"
        with os.fdopen(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as handle:
            with tarfile.open(fileobj=handle, mode="w:gz") as tar:
                for path in (store.CONFIG, store.DATA):
                    tar.add(path, arcname=path.name,
                            filter=lambda info: None if info.isdev() else info)
        partial.rename(store.BACKUPS / name)
    finally:
        for app_id in running:
            log("log.start", app=app_id)
            docker.compose(app_id, "start")
    for old in sorted(store.BACKUPS.glob("backup-*.tar.gz"))[:-KEEP_BACKUPS]:
        old.unlink()
    log("log.done")


def remove_cloudflare(log):
    """Delete what this install created on Cloudflare (used by uninstall.sh).
    State is saved after each step, so it can be run again. Services, routes and the
    token stay in the state, so a later install publishes them again."""
    state = store.load()
    tunnel, account = state["tunnel_id"], state["account_id"]
    if not (tunnel or state["dns"] or state["access_apps"]):
        log("log.done")
        return
    cf = client()
    for host in list(state["dns"]):
        log("log.dns_remove", hostname=host)
        cf.remove_tunnel_record(state["dns"][host]["zone_id"], host, tunnel)
        del state["dns"][host]
        store.save(state)
    if tunnel:
        docker.write_env("cloudflared")
        log("log.stop", app="cloudflared")
        docker.compose("cloudflared", "down")
        log("log.tunnel_delete")
        cf.delete_tunnel(account, tunnel)
        state["tunnel_id"] = ""
        store.save(state)
    # Access goes last: the names no longer resolve, so nothing is left unprotected.
    for host in list(state["access_apps"]):
        log("log.access_off", hostname=host)
        cf.delete_access_app(account, state["access_apps"][host])
        del state["access_apps"][host]
        store.save(state)
    log("log.done")


def update(log):
    """Back up, then pull the versions pinned in apps/*/compose.yaml and recreate."""
    require_setup()
    backup(log)
    up(log, pull=True)
