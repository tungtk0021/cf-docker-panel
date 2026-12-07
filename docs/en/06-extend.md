# Extending

## Add a service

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
