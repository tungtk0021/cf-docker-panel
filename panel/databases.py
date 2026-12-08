"""Databases on the shared PostgreSQL service: one database and one login per project.

PostgreSQL itself is the list, so nothing can drift. A database made here is one whose
owner is a plain role of the same name; others (made by hand) are never touched.
SQL goes in on stdin, so passwords never appear in a process list.
"""
import re
import secrets
import string

from . import docker, store
from .store import PanelError

APP = "postgres"
HOST = "cfp-postgres"  # network alias in apps/postgres/compose.yaml
NAME = re.compile(r"^[a-z][a-z0-9_]{1,30}$")
RESERVED = {"postgres", "template0", "template1", "public"}
MANAGED = ("FROM pg_database d JOIN pg_roles r ON r.oid = d.datdba "
           "WHERE r.rolname = d.datname AND NOT r.rolsuper AND NOT d.datistemplate")


def installed():
    item = store.load()["apps"].get(APP)
    return bool(item and item.get("ready") and not item.get("disabled"))


def psql(sql, check=True):
    # A failing statement must not be copied into the server log: it may hold a password.
    return docker.compose(
        APP, "exec", "-T", APP, "psql", "-X", "-q", "-A", "-t", "-U", "postgres", "-v", "ON_ERROR_STOP=1",
        input="SET log_min_error_statement = panic;\n" + sql, timeout=60, check=check)


def query(sql):
    if not installed():
        raise PanelError("err.db_off")
    return psql(sql).stdout


def listing():
    rows = query(f"SELECT d.datname, pg_size_pretty(pg_database_size(d.oid)) {MANAGED} ORDER BY 1;")
    return [dict(zip(("name", "size"), line.split("|"))) for line in rows.splitlines() if line]


def managed(name):
    """Only names this module created; this also keeps every statement below safe."""
    if name not in [item["name"] for item in listing()]:
        raise PanelError("err.db_unknown")
    return name


def new_password():
    return "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(28))


def connection(name, password):
    return {"name": name, "user": name, "password": password, "host": HOST, "port": 5432,
            "url": f"postgresql://{name}:{password}@{HOST}:5432/{name}"}


def add(name):
    name = str(name or "").strip()
    if not NAME.match(name) or name in RESERVED or name.startswith("pg_"):
        raise PanelError("err.db_name")
    # The name matched NAME, so it is safe inside quotes.
    if query(f"SELECT 1 FROM pg_database WHERE datname = '{name}' "
             f"UNION SELECT 1 FROM pg_roles WHERE rolname = '{name}';").strip():
        raise PanelError("err.db_exists", value=name)
    password = new_password()
    query(f'CREATE ROLE "{name}" LOGIN PASSWORD \'{password}\';')
    try:
        # By default every login may connect to every database: close that.
        query(f'CREATE DATABASE "{name}" OWNER "{name}";\n'
              f'REVOKE ALL ON DATABASE "{name}" FROM PUBLIC;\n'
              "REVOKE CONNECT, TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;")
    except PanelError:
        psql(f'DROP DATABASE IF EXISTS "{name}";\nDROP ROLE IF EXISTS "{name}";', check=False)
        raise
    return connection(name, password)


def reset(name):
    """A new password; the old one is not stored anywhere, so this is how to recover it."""
    name = managed(name)
    password = new_password()
    query(f'ALTER ROLE "{name}" PASSWORD \'{password}\';')
    return connection(name, password)


def delete(name):
    name = managed(name)
    query(f'DROP DATABASE "{name}" WITH (FORCE);\nDROP ROLE "{name}";')
