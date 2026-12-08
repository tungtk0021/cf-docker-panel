"""Terminal interface: ./cfp <command>. Uses the same operations as the web panel."""
import getpass
import json
import sys

from . import auth, core, docker, store, upgrade
from .cloudflare import Cloudflare
from .store import PanelError

TEXT = {}


def load_text():
    lang = store.load()["lang"]
    for code in ("en", lang):
        path = store.LANG_DIR / f"{code}.json"
        if path.exists():
            TEXT.update(json.loads(path.read_text()))


def t(key, **params):
    text = TEXT.get(key, key)
    for name, value in params.items():
        text = text.replace("{" + name + "}", str(value))
    return text


def log(key, **params):
    print(" •", t(key, **params), flush=True)


def ask(key, default=""):
    answer = input(f"{t(key)}{f' [{default}]' if default else ''}: ").strip()
    return answer or default


def yes(key):
    return ask(key, "n").lower() in ("y", "yes", "c", "co", "có")


def new_password():
    while True:
        first = getpass.getpass(t("field.password") + ": ")
        if first == getpass.getpass(t("cli.repeat_password") + ": "):
            return first
        print(t("cli.mismatch"))


def wizard():
    state = store.load()
    if state["setup_done"]:
        raise PanelError("err.already_setup")
    codes = sorted(p.stem for p in store.LANG_DIR.glob("*.json"))
    choice = input(f"Language / Ngôn ngữ ({'/'.join(codes)}) [{state['lang']}]: ").strip()
    if choice in codes:
        state["lang"] = choice
        store.save(state)
        load_text()

    payload = {}
    if state["admin"]:
        payload.update(username=state["admin"]["username"], email=state["admin"]["email"])
        payload["password"] = getpass.getpass(t("field.password") + ": ")
        if not auth.verify_password(payload["password"], state["admin"]["hash"]):
            raise PanelError("err.bad_login")
    else:
        payload["username"] = ask("field.username", "admin_user")
        payload["email"] = ask("field.email")
        payload["password"] = new_password()
        core.check_account(payload)

    print(f"\n{t('hint.token')}")
    for key in ("perm.tunnel", "perm.dns", "perm.zone", "perm.access"):
        print("  -", t(key))
    print(f"{t('link.create_token')}: https://dash.cloudflare.com/profile/api-tokens")
    print(f"{t('link.token_docs')}: https://developers.cloudflare.com/fundamentals/api/get-started/create-token/")
    payload["api_token"] = getpass.getpass(t("field.api_token") + ": ").strip()
    zones = Cloudflare(payload["api_token"]).zones()
    if not zones:
        raise PanelError("err.zone")
    for number, zone in enumerate(zones, 1):
        print(f"  {number}. {zone['name']}")
    index = ask("field.domain", "1")
    if not index.isdigit() or not 1 <= int(index) <= len(zones):
        raise PanelError("err.zone")
    payload["zone_id"] = zones[int(index) - 1]["id"]

    payload["apps"] = {}
    for app_id, app in docker.catalog().items():
        if app.get("system"):
            continue
        if app.get("required") or yes_install(app_id, app["name"]):
            sub = ask_subdomain(app["name"], app["subdomain"])
            payload["apps"][app_id] = {"subdomain": sub}
    if yes("cli.use_access"):
        for item in payload["apps"].values():
            item["access"] = True
        payload["access_emails"] = ask("field.access_emails", payload["email"])
    payload["overwrite_dns"] = yes("field.overwrite_dns")

    if not state["admin"]:
        auth.set_admin(payload)
    core.setup(payload, log)


def yes_install(app_id, name):
    desc = docker.catalog()[app_id].get("desc") or t(f"app.{app_id}.desc")
    print(f"\n{name}: {desc}")
    return yes("cli.install_question")


def ask_subdomain(name, default):
    answer = input(f"{name} - {t('field.subdomain')} [{default}]: ").strip()
    return answer or default


def status():
    state = store.load()
    statuses = docker.statuses()
    print(t("cli.setup_done") if state["setup_done"] else t("cli.setup_pending"))
    for app_id, item in state["apps"].items():
        host = core.fqdn(item["subdomain"], state["domain"])
        if item.get("disabled"):
            print(f"  {app_id:14} {t('badge.disabled')}")
        else:
            print(f"  {app_id:14} {statuses.get(app_id, '-'):10} https://{host}")
    for route in state["routes"]:
        print(f"  {'route':14} {'':10} https://{route['hostname']} -> {route['service']}")
    notice = upgrade.info()
    if notice["show"]:
        print(t("cli.upgrade_available", version=notice["version"] or notice["latest"]))


def toggle(enabled):
    if len(sys.argv) < 3:
        sys.exit("cfp enable|disable <service>")
    core.set_enabled(sys.argv[2], enabled, log)


def installed():
    """id<TAB>name of every removable installed service, for uninstall.sh."""
    catalog = docker.catalog()
    for app_id in store.load()["apps"]:
        app = catalog.get(app_id)
        if app and not app.get("system") and not app.get("required"):
            print(f"{app_id}\t{app['name']}")


def remove():
    if len(sys.argv) < 3:
        sys.exit("cfp remove <service> [--delete-data]")
    core.remove_app(sys.argv[2], "--delete-data" in sys.argv[3:], log)


def reset_password():
    """Changes the panel password only; services keep their own."""
    state = store.load()
    if not state["admin"]:
        raise PanelError("err.not_setup")
    account = dict(state["admin"], password=new_password())
    core.check_account(account)
    auth.set_admin(account)
    log("log.done")


COMMANDS = {
    "setup": wizard,
    "status": status,
    "up": lambda: core.up(log),
    "backup": lambda: core.backup(log),
    "update": lambda: core.update(log),
    "enable": lambda: toggle(True),
    "disable": lambda: toggle(False),
    "installed": installed,
    "remove": remove,
    "remove-cloudflare": lambda: core.remove_cloudflare(log),
    "reset-password": reset_password,
    "code": lambda: print(store.setup_code() if not store.load()["admin"] else "-"),
    "is-setup": lambda: sys.exit(0 if store.load()["setup_done"] else 1),
}
READ_ONLY = {"status", "code", "is-setup", "installed"}


def main():
    store.init_dirs()
    load_text()
    name = sys.argv[1] if len(sys.argv) > 1 else "status"
    if name not in COMMANDS:
        sys.exit("cfp " + " | ".join(c for c in COMMANDS if c not in ("is-setup", "installed", "remove-cloudflare")))
    try:
        if name in READ_ONLY:
            COMMANDS[name]()
        else:
            with store.operation_lock():
                COMMANDS[name]()
    except PanelError as error:
        sys.exit(t(error.key, **error.params))
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)


if __name__ == "__main__":
    main()
