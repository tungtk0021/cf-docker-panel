"""Minimal Cloudflare API v4 client (standard library only)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from .store import PanelError

API = os.environ.get("CFP_CF_API", "https://api.cloudflare.com/client/v4")
MARK = "managed-by:cf-docker-panel"


class Cloudflare:
    def __init__(self, token):
        self.token = token

    def request(self, method, path, body=None, query=None):
        url = API + path + (f"?{urllib.parse.urlencode(query)}" if query else "")
        req = urllib.request.Request(
            url,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as error:
            try:
                payload = json.load(error)
                message = "; ".join(e.get("message", "") for e in payload.get("errors", []))
            except ValueError:
                message = error.reason
            key = "err.cf_permission" if error.code in (401, 403) else "err.cf_api"
            raise PanelError(key, call=f"{method} {path}", status=error.code, message=message) from None
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            raise PanelError("err.cf_network", message=str(getattr(error, "reason", error))) from None
        return payload.get("result")

    # --- zones -----------------------------------------------------------
    def zones(self):
        result = self.request("GET", "/zones", query={"per_page": 50}) or []
        return [{"id": z["id"], "name": z["name"], "account_id": z["account"]["id"]} for z in result]

    # --- tunnel ----------------------------------------------------------
    def create_tunnel(self, account, name):
        result = self.request(
            "POST", f"/accounts/{account}/cfd_tunnel", {"name": name, "config_src": "cloudflare"}
        )
        return result["id"]

    def tunnel_exists(self, account, tunnel):
        try:
            result = self.request("GET", f"/accounts/{account}/cfd_tunnel/{tunnel}")
        except PanelError as error:
            if error.params.get("status") == 404:
                return False
            raise
        return not result.get("deleted_at")

    def delete_tunnel(self, account, tunnel):
        base = f"/accounts/{account}/cfd_tunnel/{tunnel}"
        try:
            self.request("DELETE", f"{base}/connections")  # stale connections block deletion
            self.request("DELETE", base)
        except PanelError as error:
            if error.params.get("status") != 404:
                raise

    def tunnel_token(self, account, tunnel):
        return self.request("GET", f"/accounts/{account}/cfd_tunnel/{tunnel}/token")

    def set_ingress(self, account, tunnel, rules):
        self.request(
            "PUT",
            f"/accounts/{account}/cfd_tunnel/{tunnel}/configurations",
            {"config": {"ingress": rules + [{"service": "http_status:404"}]}},
        )

    # --- DNS -------------------------------------------------------------
    def dns_records(self, zone, hostname):
        result = self.request("GET", f"/zones/{zone}/dns_records", query={"name": hostname, "per_page": 100})
        return [r for r in result or [] if r["name"].lower() == hostname.lower()
                and r["type"] in ("A", "AAAA", "CNAME")]

    def point_to_tunnel(self, zone, hostname, tunnel, overwrite=False):
        """Create or update the proxied CNAME. Never replaces a foreign record unless asked."""
        target = f"{tunnel}.cfargotunnel.com"
        body = {"type": "CNAME", "name": hostname, "content": target, "proxied": True, "comment": MARK}
        records = self.dns_records(zone, hostname)
        mine = [r for r in records if r["content"] == target or r.get("comment") == MARK]
        if len(mine) != len(records) and not overwrite:
            raise PanelError("err.dns_conflict", hostname=hostname)
        if len(records) == 1:
            record = records[0]
            if record["content"] != target or not record.get("proxied"):
                self.request("PUT", f"/zones/{zone}/dns_records/{record['id']}", body)
            return record["id"]
        for record in records:
            self.request("DELETE", f"/zones/{zone}/dns_records/{record['id']}")
        return self.request("POST", f"/zones/{zone}/dns_records", body)["id"]

    def remove_tunnel_record(self, zone, hostname, tunnel):
        for record in self.dns_records(zone, hostname):
            if record["content"] == f"{tunnel}.cfargotunnel.com":
                self.request("DELETE", f"/zones/{zone}/dns_records/{record['id']}")

    # --- Access (Zero Trust) ---------------------------------------------
    def put_access_app(self, account, hostname, emails, app_id=None, kind="self_hosted"):
        body = {
            "name": f"cf-docker-panel {hostname}",
            "domain": hostname,
            "type": kind,  # "ssh" gives the terminal in the browser
            "session_duration": "24h",
            "policies": [{
                "name": f"allow {hostname}",
                "decision": "allow",
                "include": [{"email": {"email": email}} for email in emails],
                "precedence": 1,
            }],
        }
        base = f"/accounts/{account}/access/apps"
        if app_id:
            try:
                return self.request("PUT", f"{base}/{app_id}", body)["id"]
            except PanelError as error:
                if error.params.get("status") != 404:  # deleted in the dashboard: recreate
                    raise
        return self.request("POST", base, body)["id"]

    def delete_access_app(self, account, app_id):
        try:
            self.request("DELETE", f"/accounts/{account}/access/apps/{app_id}")
        except PanelError as error:
            if error.params.get("status") != 404:
                raise
