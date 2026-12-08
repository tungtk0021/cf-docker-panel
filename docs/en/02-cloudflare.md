# Cloudflare

## Create the API token

Cloudflare's official guide: <https://developers.cloudflare.com/fundamentals/api/get-started/create-token/>

Open <https://dash.cloudflare.com/profile/api-tokens> → **Create Token** → **Start from scratch**, with **two policies**:

| Policy | Scope | Permission | Level |
| --- | --- | --- | --- |
| 1 | Account | Cloudflare Tunnel | Edit |
| 1 | Account | Access: Apps and Policies (only for Access) | Edit |
| 2 | Your domain | DNS | Edit |
| 2 | Your domain | Zone | Read |

- Account permissions do not appear while the scope is a domain.
- `DNS Settings` and `DNS Views` are **not** the `DNS` permission.
- Never use the Global API Key.
- The token is shown once. If it leaks, **Roll** it and paste the new value into **Replace API token**.

The Cloudflare UI changes from time to time; match the permission names. The **Check token** button only confirms the domain is readable; other permissions are exercised during deployment.

## What the panel does in Cloudflare

- Creates its own tunnel named `cfp-<server>-<id>`.
- Sets the tunnel routes and a proxied `CNAME` per hostname, commented `managed-by:cf-docker-panel`.
- Creates or removes Access applications for protected pages.

It never overwrites a DNS record it did not create unless you tick **Overwrite**. Tunnel routes are owned by the panel: manual edits are replaced on the next change.

## Cloudflare Access

Visitors must enter an emailed code before they see the service's own login page. **Off** by default. Requires **Zero Trust** to be enabled (a free plan exists) with the **One-time PIN** login method.

Recommended for the panel (if published), Portainer, Nginx Proxy Manager, Dozzle and SSH. Access also blocks mobile apps, webhooks and API clients, so avoid it for n8n webhooks or Bitwarden apps using Vaultwarden.
