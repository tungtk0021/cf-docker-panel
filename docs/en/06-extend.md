# Extending

## Add a service from the panel

**Services** tab → **Add a service**. Pick the source:

- **Docker image**, for example `owner/image:1.0` (pin a version).
- **Git repository** `https://…` with a `Dockerfile` at its root (add `#branch` or `#branch:folder` if needed). It must be public.

Give the web port inside the container, the data folders and environment variables (`{{secret}}` = random password, `{{hostname}}` = its domain). The new service gets a card and a switch like the built-in ones.

- The definition lives in `config/apps/<id>/`: it is part of backups and does not block upgrades.
- The compose file is generated: no host ports, no privileges, volumes only under `data/<id>/`. The source repository's compose file is not used, so a service needing its own database has to be added by hand (below).
- Updating services pulls the image tag you gave, or rebuilds the git repository.
- A failed install keeps the card: open **Configure**, **Delete from the list**, add it again.
- **That code runs on your server.** Add only what you trust.

## Add a service by hand (part of the source)

Create `apps/<id>/` (lowercase, digits, `-`) with two files. No code changes.

`app.json`:

```json
{"name": "Whoami", "order": 20, "subdomain": "whoami", "port": 80, "data_dirs": []}
```

`compose.yaml` — **the service name must equal `<id>`**:

```yaml
services:
  whoami:
    image: traefik/whoami:v1.11.0
    restart: unless-stopped
    security_opt: ["no-new-privileges:true"]
    networks: [edge]
networks:
  edge:
    external: true
    name: ${CFP_NETWORK:?}
```

Add `"app.whoami.desc"` to every file in `lang/` and reload the page.

| app.json field | Meaning |
| --- | --- |
| `name`, `order` | Label and position |
| `subdomain`, `port` | Suggested subdomain, HTTP port inside the container |
| `database` | Path of the SQLite file the service would use itself (under `data/<id>/`). When set, a new install uses the shared PostgreSQL through `CFP_DB_HOST`, `CFP_DB_NAME` (also the login), `CFP_DB_PASSWORD`, `CFP_DB_URL`, `CFP_DB_TYPE` |
| `internal` | `true`: internal only, no domain (leave `subdomain` empty, omit `port`) |
| `require_access` | `true`: Cloudflare Access is always on |
| `path` | Appended to the domain in the link on the service card |
| `data_dirs` | Folders created under `data/<id>/` (default `["data"]`) |
| `owner` | UID owning the data folders |
| `provision` | Account function in `panel/provision.py` |
| `manual_account` | Warn that the account is created by hand |
| `show_secret` | Reveal `CFP_APP_SECRET`; also add `app.<id>.secret` |
| `required` | Always installed, cannot be removed |

Compose variables: `CFP_DATA`, `CFP_NETWORK`, `CFP_HOSTNAME`, `CFP_APP_SECRET`, `TZ`. Pin image versions and do not publish host ports. Put a database in the same file on a private network.

## Candidate services

Not packaged or tested yet: Homepage, Homarr, Nextcloud, Immich, Paperless-ngx, Syncthing, Gitea, code-server, WordPress + MariaDB, Ghost, Memos, Stirling-PDF, Grafana + Prometheus, Beszel, Home Assistant, Jellyfin (check Cloudflare's terms on proxying video).

A web app that already runs needs no packaging: use **Domain mappings**.

## Add a language

Copy `lang/en.json` to `lang/<code>.json`, translate the values, set `lang.name`, keep keys and `{...}` placeholders, reload.

## Tests

```bash
python3 -m unittest discover -s tests
```
