# Management

Sign in to the panel. Sessions expire after 30 idle minutes. One operation runs at a time.

## Services

| Service | Default subdomain | Purpose | Account |
| --- | --- | --- | --- |
| Portainer | `portainer` | Container management | automatic |
| Nginx Proxy Manager | `npm` | Extra proxy rules | automatic |
| Uptime Kuma | `status` | Monitoring and alerts | manual |
| Dozzle | `logs` | Container logs | automatic |
| File Browser | `files` | Files (`data/filebrowser/files`) | automatic |
| Vaultwarden | `vault` | Password manager | invite via `/admin` |
| n8n | `n8n` | Automation | automatic |
| PostgreSQL | none (internal) | [Shared database](#databases) | made in the Database tab |
| Adminer | `db` | Browse PostgreSQL data | sign in with a database login |

- **Install:** flip the switch of a service that is not installed. Open **Configure** first to change its subdomain or Access. Flip again after a failure.
- **Off / on:** flip the switch. Off stops the service and removes its domain and Access from Cloudflare; data and settings stay, and reboots or upgrades do not turn it back on. PostgreSQL, Portainer and NPM cannot be turned off.
- **Save:** (under **Configure**) change the subdomain or Access.
- **Remove:** keeps `data/<service>/` unless you tick **Also delete its data**. PostgreSQL, Portainer and NPM cannot be removed.

A service is published only after its account was created. Change service passwords inside each service.

### Vaultwarden

1. Press **Show** to reveal the admin token.
2. Open `https://vault.<domain>/admin`, enter it and invite your email.
3. Register on the Vaultwarden home page with that email.

## Databases

PostgreSQL runs internally only: no domain, no port open to the outside.

1. PostgreSQL is always installed, along with Cloudflare Tunnel, Portainer and NPM.
2. **Database** tab (admins only): enter a name, press **Create database**. One database per project or person.
3. Copy the connection string `postgresql://name:password@cfp-postgres:5432/name` at once. The password is not stored; if lost, use **Set a new password**.

- A database login cannot open any other database (it can still see the *names* of other databases and logins).
- `cfp-postgres` resolves only for containers on the panel's network (n8n, services you add, or `sudo docker network connect cfp_edge CONTAINER_NAME`).
- **Browse data:** switch **Adminer** on, open the link on its card (PostgreSQL and `cfp-postgres` are preselected) and sign in with the database name and password, **putting the same name in the Database field** (left empty, it reports no permission for `postgres`). The **Adminer** link on each row of the Database tab fills everything but the password. Adminer is always behind Cloudflare Access, which cannot be turned off; [enable Access on Cloudflare](02-cloudflare.md) first. Whoever passes Access reaches the Adminer sign-in page and can try other hosts on Adminer's network from it, so allow trusted people only.
- The `postgres` superuser sees every database: its password is under **PostgreSQL → Configure → Show**.
- The panel's **backup** includes the databases (the service pauses while copying). The copy stays on this server: move it elsewhere yourself.
- This project uses PostgreSQL 18. Do not change to another major version in `compose.yaml`: the data would not open; dump and restore instead.

### Which services use the shared database

| Service | Keeps its data in |
| --- | --- |
| Nginx Proxy Manager, n8n, Vaultwarden | PostgreSQL (database `cfp_<service>`, made and managed by the panel) |
| Portainer, Uptime Kuma, Dozzle, File Browser | their own store in `data/<service>/` (no PostgreSQL support) |
| The panel | files in `config/` |

- A service **installed earlier** that already has SQLite data **stays on SQLite** after an upgrade: nothing is moved for you. Its card says which one it uses.
- n8n and Vaultwarden: to move to PostgreSQL, export what you need, **Remove** with **Also delete its data**, reinstall and import. NPM is required, so the panel cannot remove it.
- Removing a service with **Also delete its data** deletes its database too.

In the terminal:

```bash
sudo ./cfp db list
sudo ./cfp db add my_project
sudo ./cfp db reset my_project
sudo ./cfp db delete my_project
```

## Domain mappings

| Target | Address |
| --- | --- |
| Another machine | `http://192.168.1.10:8080` |
| A program on this server | `http://host.docker.internal:3000` (it must not listen on `127.0.0.1` only) |
| Another container | connect it, then `http://<container>:<port>` |
| Nginx Proxy Manager | `http://npm:80`, then add a Proxy Host with the same name in NPM |

```bash
sudo docker network connect cfp_edge CONTAINER_NAME
```

Tick the self-signed option for HTTPS targets with their own certificate.

### SSH through the tunnel

Map `ssh://host.docker.internal:22`, **turn on Access**, install `cloudflared` on your computer:

```bash
ssh -o ProxyCommand="cloudflared access ssh --hostname ssh.example.com" user@ssh.example.com
```

## Security

The panel controls Docker, which is close to root. Publish it only with Access on. Reset the panel password (service passwords are unchanged):

```bash
sudo ./cfp reset-password
```

## Users and roles

The **Users** tab (admins only) adds users, changes roles, disables (the switch), resets passwords and deletes (tick to confirm). The account made at setup is the first admin.

| Role | May |
| --- | --- |
| Admin | Everything |
| Operator | Switch installed services on or off, back up, update images, repair, check for upgrades |
| Viewer | See service status and links |

- Everyone can change their own password.
- If the panel is published behind Cloudflare Access, add the new email under **Security → allowed emails**, or they cannot reach the sign-in page. That list also opens every service that has Access on.
- An email cannot be edited; delete the user and add them again.
- Disabling, deleting, changing a role or resetting a password applies at once, to signed-in users too.
- One enabled admin must remain; nobody can disable or delete themselves in the browser.
- These are panel accounts only. A service gets the account of the admin who installs it; disabling or deleting a user here does **not** change accounts inside services.

In the terminal (also the way back in if you are locked out):

```bash
sudo ./cfp user list
sudo ./cfp user add lan lan@example.com operator
sudo ./cfp user disable lan
sudo ./cfp user role lan viewer
sudo ./cfp reset-password lan
```

## Terminal commands

| Command | Effect |
| --- | --- |
| `sudo ./cfp status` | Status and addresses |
| `sudo ./cfp setup` | Asks: set up in the terminal or in the browser. Browser: runs the installer and opens the panel by IP (`CFP_BIND=0.0.0.0`). Skip the question with `--terminal`, `--web` |
| `sudo ./cfp up` | Re-apply the saved configuration |
| `sudo ./cfp backup` | Back up |
| `sudo ./cfp disable <service>` / `enable` | Turn a service off or on |
| `sudo ./cfp update` | Back up, then update services |
| `sudo ./cfp upgrade` | Check for and install a new version of this project |
| `sudo ./cfp db list` | [Databases](#databases): `add`, `reset`, `delete` |
| `sudo ./cfp code` | Show the setup code |

## Updates

Versions are pinned in `apps/*/compose.yaml`. **Update services** pulls those versions, so newer releases arrive with new code (`sudo git pull`, then `sudo ./install.sh`) or by editing the tag. Read release notes before major upgrades.

## Upgrading this project

The server checks the tracked Git branch once a day, and again when you open the web page if the last check is over 10 minutes old. When there is something newer, the page (first setup included) shows it with three choices:

- **Install new version:** pull the code and run the installer again (it backs up first). The panel restarts; sign in again.
- **Skip this version:** stay quiet until an even newer one appears.
- **Remind me later:** ask again in 24 hours.

In the terminal:

```bash
sudo ./cfp upgrade
```

The terminal asks in two steps: **download the new version** (or skip it, or later), then **install now** or later. Downloaded but not installed, the panel keeps running the old backend until it restarts while the web interface is already new, so install soon.

Nothing is installed until you choose it, and an upgrade stops if the code has uncommitted changes. If it fails, read the log:

```bash
sudo journalctl -u cfp-upgrade.service
```

## Uninstall

```bash
sudo ./cfp uninstall
```

You get a tick list. Type numbers to tick or untick (several, separated by spaces), `a` for all, Enter to continue, `q` to quit:

- each installed service: removes its containers and its own domain;
- **EVERYTHING:** the panel, all services, tunnel, network and upgrade check;
- clean up the tunnel, DNS and Access on Cloudflare (ticked already, only applies with everything);
- delete the data of what you chose, for good;
- delete the Docker images of what you chose;
- delete the code folder (implies everything plus data, **backups in that folder included**; copy `backups/` elsewhere first if you want them).

It then summarises what it will do and asks you to **tick a confirmation**; deleting data needs a second tick. Nothing happens unless all are ticked.

If you keep the data, `sudo ./install.sh` brings everything back, domains included (a new tunnel is created). Docker itself is not removed.

Unattended (add `--yes`):

| Command | Effect |
| --- | --- |
| `sudo ./cfp uninstall --yes` | remove everything, keep data |
| `sudo ./cfp uninstall --service n8n --yes` | remove one service (repeat `--service` for more) |
| `sudo ./cfp uninstall --purge --yes` | remove it all: data, images, code folder |
| `--delete-data`, `--images`, `--remove-code` | each part on its own |
| `--keep-cloudflare` | leave Cloudflare alone (for example after moving to another server) |

If the Cloudflare step fails, nothing on the server has been removed: fix it and run again.
