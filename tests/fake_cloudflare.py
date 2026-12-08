"""In-memory stand-in for the parts of the Cloudflare API the panel uses."""
import json
import re
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN = "test-token"


class Fake:
    def __init__(self):
        self.zones = [{"id": "z1", "name": "example.test", "account": {"id": "a1"}}]
        self.tunnels, self.ingress, self.dns, self.access = {}, {}, {}, {}
        self.calls = []

    def handle(self, method, path, query, body):
        self.calls.append((method, path))
        if path == "/zones":
            return self.zones
        if m := re.fullmatch(r"/accounts/a1/cfd_tunnel", path):
            tid = str(uuid.uuid4())
            self.tunnels[tid] = body["name"]
            return {"id": tid}
        if m := re.fullmatch(r"/accounts/a1/cfd_tunnel/([^/]+)(/token|/configurations|/connections)?", path):
            tid, sub = m.groups()
            if tid not in self.tunnels:
                return None
            if method == "DELETE":
                if sub != "/connections":
                    del self.tunnels[tid]
                return {}
            if sub == "/token":
                return "fake-tunnel-token"
            if sub:
                self.ingress[tid] = body["config"]["ingress"]
                return {}
            return {"id": tid}
        if m := re.fullmatch(r"/zones/z1/dns_records(?:/(.+))?", path):
            rid = m.group(1)
            if method == "GET":
                return [r for r in self.dns.values() if r["name"] == query["name"][0]]
            if method == "DELETE":
                self.dns.pop(rid, None)
                return {}
            rid = rid or uuid.uuid4().hex
            self.dns[rid] = dict(body, id=rid)
            return self.dns[rid]
        if m := re.fullmatch(r"/accounts/a1/access/apps(?:/(.+))?", path):
            aid = m.group(1)
            if method == "DELETE":
                self.access.pop(aid, None)
                return {}
            aid = aid or uuid.uuid4().hex
            self.access[aid] = body
            return {"id": aid}
        return None


def serve(fake, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self):
            url = urlparse(self.path)
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length)) if length else None
            if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                status, result = 403, None
            else:
                result = fake.handle(self.command, url.path, parse_qs(url.query), body)
                status = 404 if result is None else 200
            data = json.dumps({"success": status == 200, "result": result,
                               "errors": [] if status == 200 else [{"message": "refused"}]}).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PUT = do_DELETE = reply

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


if __name__ == "__main__":
    server = serve(Fake(), 8799)
    print("fake Cloudflare on 127.0.0.1:8799")
    threading.Event().wait()
