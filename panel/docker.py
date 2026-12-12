"""Service catalog (apps/<id>/) and the docker commands that run it."""
import json
import os
import subprocess

from . import store
from .store import PanelError


def catalog():
    """Every folder in apps/ with an app.json is a service. No code change needed to add one."""
    apps = {}
    # CFP_APPS keeps a small server small: only these built-in services (and the tunnel) exist.
    only = [name for name in os.environ.get("CFP_APPS", "").split(",") if name]
    for folder, custom in ((store.APPS_DIR, False), (store.CUSTOM_APPS, True)):
        for meta_file in folder.glob("*/app.json"):
            if meta_file.parent.name in apps:
                continue  # a built-in service wins over a user one with the same name
            meta = json.loads(meta_file.read_text())
            if only and not (custom or meta.get("system") or meta_file.parent.name in only):
                continue
            meta.update(id=meta_file.parent.name, custom=custom)
            apps[meta["id"]] = meta
    return dict(sorted(apps.items(), key=lambda item: (item[1].get("order", 99), item[0])))


def run(args, timeout=900, check=True, input=None):
    try:
        result = subprocess.run(["docker", *args], input=input, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise PanelError("err.docker", message=f"timeout: docker {args[0]}") from None
    if check and result.returncode != 0:
        tail = "\n".join((result.stderr or result.stdout).strip().splitlines()[-6:])
        raise PanelError("err.docker", message=tail)
    return result


def ensure_network():
    if run(["network", "inspect", store.NETWORK], check=False).returncode != 0:
        run(["network", "create", store.NETWORK])


def write_env(app_id, hostname="", app_secret="", extra=None):
    """Regenerated from state every time, so a copied folder works at any path."""
    env_dir = store.CONFIG / "env"
    env_dir.mkdir(exist_ok=True)
    values = {
        "CFP_NETWORK": store.NETWORK,
        "CFP_DATA": str(store.DATA / app_id),
        "CFP_SECRETS": str(store.SECRETS),
        "CFP_HOSTNAME": hostname or "localhost",
        "CFP_APP_SECRET": app_secret or "unused",
        "TZ": os.environ.get("TZ", "UTC"),
        **(extra or {}),
    }
    store.write_private(env_dir / f"{app_id}.env", "".join(f"{k}='{v}'\n" for k, v in values.items()))


def project(app_id):
    return f"{store.PREFIX}-{app_id}"


def app_dir(app_id):
    built_in = store.APPS_DIR / app_id
    return built_in if (built_in / "compose.yaml").exists() else store.CUSTOM_APPS / app_id


def compose(app_id, *args, **kwargs):
    return run(
        ["compose", "-p", project(app_id),
         "--env-file", str(store.CONFIG / "env" / f"{app_id}.env"),
         "-f", str(app_dir(app_id) / "compose.yaml"), *args],
        **kwargs,
    )


def statuses():
    """app id -> container state ('running', 'exited', ...)."""
    result = run(["ps", "-a", "--format", '{{.Label "com.docker.compose.project"}}\t{{.State}}'],
                 timeout=20, check=False)
    found = {}
    for line in result.stdout.splitlines():
        name, _, state = line.partition("\t")
        if name.startswith(store.PREFIX + "-"):
            found[name[len(store.PREFIX) + 1:]] = state
    return found


def address(app_id):
    """Host name of a service on the shared network (IP lookup when not in a container)."""
    if os.environ.get("CFP_RESOLVE") != "ip":
        return app_id
    container = compose(app_id, "ps", "-q", app_id).stdout.strip()
    template = '{{(index .NetworkSettings.Networks "%s").IPAddress}}' % store.NETWORK
    return run(["inspect", "-f", template, container]).stdout.strip()
