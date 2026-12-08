"""Services the user adds from the panel: a Docker image or a git repository with a Dockerfile.

They live in config/apps/<id>/ (not in the git checkout, so upgrades are not blocked,
and included in backups). The compose file is generated, never taken from the source:
no host ports, no privileges, and volumes only under data/<id>/.
"""
import json
import re
import shutil

from . import core, docker, store
from .store import PanelError

APP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
IMAGE = re.compile(r"^[a-z0-9][A-Za-z0-9._/:@-]{0,200}$")
GIT = re.compile(r"^https://[A-Za-z0-9.-]+(:\d+)?/[A-Za-z0-9._/~-]+(#[A-Za-z0-9._/-]*(:[A-Za-z0-9._/-]+)?)?$")
DATA_PATH = re.compile(r"^/[A-Za-z0-9._/-]+$")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
RESERVED = {"panel", "cloudflared"}


def git_context(url):
    """Docker only treats an https URL as a git repository when the path ends in .git."""
    base, mark, ref = url.partition("#")
    base = base.rstrip("/")
    if not base.endswith(".git"):
        base += ".git"
    return base + mark + ref


def environment(text):
    """KEY=VALUE lines. {{secret}} and {{hostname}} are filled in per install."""
    values, secret = {}, False
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, mark, value = line.partition("=")
        if not mark or not ENV_NAME.match(name.strip()):
            raise PanelError("err.custom_env", value=name.strip()[:40])
        value = value.strip().replace("$", "$$")  # compose must not interpolate user text
        secret = secret or "{{secret}}" in value
        value = value.replace("{{secret}}", "${CFP_APP_SECRET:?}").replace("{{hostname}}", "${CFP_HOSTNAME:?}")
        values[name.strip()] = value
    return values, secret


def build(payload):
    """Validate the form and return (id, app.json, compose) without touching the disk."""
    app_id = str(payload.get("id", "")).strip().lower()
    if not APP_ID.match(app_id) or app_id in RESERVED:
        raise PanelError("err.custom_id")
    if app_id in docker.catalog():
        raise PanelError("err.custom_exists", value=app_id)
    source = str(payload.get("source", "")).strip()
    from_git = payload.get("kind") == "git"
    if not (GIT if from_git else IMAGE).match(source):
        raise PanelError("err.custom_git" if from_git else "err.custom_image")
    port = str(payload.get("port", "")).strip()
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise PanelError("err.custom_port")
    paths = [p for p in re.split(r"[,\s]+", str(payload.get("data_paths", ""))) if p]
    if any(not DATA_PATH.match(p) or ".." in p.split("/") or p == "/" for p in paths):
        raise PanelError("err.custom_path")
    owner = str(payload.get("owner", "")).strip()
    if owner and not (owner.isdigit() and int(owner) < 2 ** 31):
        raise PanelError("err.custom_owner")
    env, secret = environment(payload.get("env"))

    dirs = ["data" if number == 0 else f"data{number + 1}" for number in range(len(paths))]
    meta = {"name": str(payload.get("name", "")).strip()[:60] or app_id, "order": 50,
            "subdomain": core.clean_subdomain(payload.get("subdomain") or app_id), "port": int(port),
            "data_dirs": dirs, "desc": source}
    if owner:
        meta["owner"] = int(owner)
    if secret:
        meta["show_secret"] = True
    service = {"restart": "unless-stopped", "security_opt": ["no-new-privileges:true"], "networks": ["edge"]}
    if from_git:
        meta["build"] = True
        service["build"] = git_context(source)
    else:
        service["image"] = source
    if env:
        service["environment"] = env
    if paths:
        service["volumes"] = [f"${{CFP_DATA:?}}/{name}:{path}" for name, path in zip(dirs, paths)]
    compose = {"services": {app_id: service},
               "networks": {"edge": {"external": True, "name": "${CFP_NETWORK:?}"}}}
    return app_id, meta, compose


def add(payload, account, log):
    """Define the service, then install it like any other. A failed install keeps the
    definition, so it can be retried or deleted from the panel."""
    core.require_setup()
    app_id, meta, compose = build(payload)
    folder = store.CUSTOM_APPS / app_id
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    # JSON is valid YAML, and the encoder takes care of all quoting.
    store.write_private(folder / "compose.yaml", json.dumps(compose, indent=2))
    store.write_private(folder / "app.json", json.dumps(meta, indent=2, ensure_ascii=False))
    core.install_app(app_id, meta["subdomain"], payload.get("access"), account, log,
                     bool(payload.get("overwrite_dns")))


def delete(app_id, delete_data, log):
    """Uninstall if needed and forget the definition. Built-in services cannot be deleted."""
    app = docker.catalog().get(app_id)
    if not app or not app.get("custom"):
        raise PanelError("err.unknown_app")
    if app_id in store.load()["apps"]:
        core.remove_app(app_id, delete_data, log)
    elif delete_data:
        shutil.rmtree(store.DATA / app_id, ignore_errors=True)
    shutil.rmtree(store.CUSTOM_APPS / app_id)
