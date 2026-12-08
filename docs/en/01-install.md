# Installation

## Requirements

- Ubuntu or Debian on an architecture Docker supports (tested on Ubuntu 26.04 amd64).
- `sudo`, Internet access, a correct server clock.
- A domain already on Cloudflare and an [API token](02-cloudflare.md).
- Disk space: Nginx Proxy Manager alone is about 2 GB; n8n and Uptime Kuma need 1–2 GB each.

No router ports or public IP are needed.

## Download or update the code

Works on a new server and where the code is already there: it clones or pulls. It does not install anything.

```bash
sudo bash -c 'set -e
apt-get update && apt-get install -y git
D=/opt/cf-docker-panel
if [ -d $D/.git ]; then git -C $D pull --ff-only; else git clone https://github.com/tungtk0021/cf-docker-panel.git $D; fi'
```

If the repository is private, add the server's SSH key (`sudo` runs as `root`) to the repository's **Deploy keys**, then use `git@github.com:tungtk0021/cf-docker-panel.git` instead.

## Run the installer

```bash
cd /opt/cf-docker-panel && sudo ./install.sh
```

It checks the OS and clock, installs Docker if missing, builds and starts the panel, prints the address, certificate fingerprint and **setup code**, then asks whether to continue in the browser (Enter) or in the terminal (`2`).

### Where the panel listens

The installer detects the server IP:

| Server address | What the installer does | How to reach it |
| --- | --- | --- |
| Private (10.x, 192.168.x, 172.16–31.x) | listens on all interfaces | `https://IP:8443` |
| Anything else | asks: server only (Enter) or open by IP | SSH tunnel as printed, or `https://IP:8443` |

You can change it any time, also after installing (the choice is remembered):

```bash
sudo CFP_BIND=0.0.0.0 ./install.sh
```

`0.0.0.0` opens by IP, for trusted networks only; `127.0.0.1` is the server only. Change the port with `CFP_PORT=9443`. Once setup is done, running the installer again backs up and restarts the services.

Show the server IP:

```bash
ip -4 route get 1.1.1.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p'
```

The browser warns about the self-signed certificate: choose **Advanced → Proceed**.

## Web wizard

1. Enter the **setup code** (`sudo ./cfp code` shows it again).
2. **Shared account:** username of 3–32 characters starting with a letter; email; password of 12–64 characters with a lowercase letter, an uppercase letter and a digit. Save it.
3. **Cloudflare:** paste the token, press **Check token and load domains**, pick the domain.
4. **Services:** PostgreSQL (internal), Portainer and Nginx Proxy Manager are always installed. Tick others, adjust subdomains, enable Access if wanted.
5. **Security:** emails allowed through Access; whether to publish the panel.
6. Press **Deploy**.

If it fails, fix what the message says and press **Deploy** again; the tunnel is reused. On a DNS conflict pick another subdomain. Tick **Overwrite** only when you want that name moved to this installation.

## Signing in to services

| Service | Sign in with |
| --- | --- |
| Panel | username or email |
| Portainer, Dozzle, File Browser | username |
| Nginx Proxy Manager, n8n | email |
| Uptime Kuma | created on first visit — do it right away |
| Vaultwarden | see [Management](03-manage.md#vaultwarden) |

## Upgrading

```bash
sudo git pull
```

```bash
sudo ./install.sh
```

On an existing install it backs up first, then applies the new version.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Installer reports clock skew | Run the suggested command (`sudo chronyc makestep` with chrony). VMs drift after being suspended. |
| Cannot open `https://IP:8443` | Check `docker ps` for `cfp-panel-panel-1`; see *Where the panel listens*. |
| Cloudflare refused (403) | Missing token permission, see [Cloudflare](02-cloudflare.md). |
| Locked after failed sign-ins | Wait 15 minutes or `sudo docker restart cfp-panel-panel-1`. |
