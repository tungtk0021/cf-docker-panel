"""Run: python3 -m unittest discover -s tests   (no Docker or network needed)."""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "tests")]
TMP = Path(tempfile.mkdtemp())
os.environ["CFP_ROOT"] = str(TMP)
for name in ("apps", "lang", "web"):
    shutil.copytree(REPO / name, TMP / name)

import fake_cloudflare  # noqa: E402
from panel import auth, cloudflare, core, docker, provision, store  # noqa: E402
from panel.store import PanelError  # noqa: E402

ACCOUNT = {"username": "boss", "email": "boss@example.test", "password": "Sup3r-secret-pass"}


def quiet(key, **params):
    pass


class CoreTest(unittest.TestCase):
    def setUp(self):
        for path in (store.CONFIG, store.DATA, store.BACKUPS):
            shutil.rmtree(path, ignore_errors=True)
        store.init_dirs()
        self.fake = fake_cloudflare.Fake()
        server = fake_cloudflare.serve(self.fake)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        result = mock.Mock(returncode=0, stdout="", stderr="")
        for patch in (
            mock.patch.object(cloudflare, "API", f"http://127.0.0.1:{server.server_port}"),
            mock.patch.object(docker, "run", return_value=result),
            mock.patch.dict(provision.PROVISIONERS,
                            {k: mock.Mock() for k in provision.PROVISIONERS}),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def payload(self, **extra):
        return {**ACCOUNT, "api_token": "test-token", "zone_id": "z1", "apps": {}, **extra}

    def names(self):
        return sorted(r["name"] for r in self.fake.dns.values())

    def ingress(self):
        return self.fake.ingress[store.load()["tunnel_id"]]

    def test_setup_publishes_required_apps_only(self):
        core.setup(self.payload(), quiet)
        self.assertEqual(self.names(), ["npm.example.test", "portainer.example.test"])
        self.assertEqual(self.ingress()[-1], {"service": "http_status:404"})
        self.assertEqual(self.fake.access, {})
        saved = store.STATE_FILE.read_text()
        self.assertNotIn(ACCOUNT["password"], saved)
        self.assertNotIn("test-token", saved)
        self.assertEqual((store.SECRETS / "cf_api_token").stat().st_mode & 0o777, 0o600)

    def test_existing_dns_is_not_overwritten(self):
        self.fake.dns["old"] = {"id": "old", "name": "npm.example.test", "type": "A", "content": "1.2.3.4"}
        with self.assertRaises(PanelError) as caught:
            core.setup(self.payload(), quiet)
        self.assertEqual(caught.exception.key, "err.dns_conflict")
        self.assertEqual(self.fake.tunnels, {})
        self.assertEqual(self.fake.dns["old"]["content"], "1.2.3.4")
        core.setup(self.payload(overwrite_dns=True), quiet)
        self.assertEqual(len([n for n in self.names() if n == "npm.example.test"]), 1)

    def test_failed_account_is_never_published(self):
        provision.PROVISIONERS["npm"].side_effect = PanelError("err.provision", app="npm", message="x")
        with self.assertRaises(PanelError):
            core.setup(self.payload(), quiet)
        self.assertEqual(self.fake.dns, {})
        self.assertFalse(store.load()["setup_done"])
        provision.PROVISIONERS["npm"].side_effect = None
        core.setup(self.payload(), quiet)  # retry reuses the same tunnel
        self.assertEqual(len(self.fake.tunnels), 1)

    def test_install_access_and_remove(self):
        core.setup(self.payload(), quiet)
        core.install_app("uptime-kuma", "status", True, ACCOUNT, quiet)
        self.assertIn("status.example.test", self.names())
        self.assertEqual([a["domain"] for a in self.fake.access.values()], ["status.example.test"])
        core.remove_app("uptime-kuma", True, quiet)
        self.assertNotIn("status.example.test", self.names())
        self.assertEqual(self.fake.access, {})
        with self.assertRaises(PanelError):
            core.remove_app("npm", False, quiet)

    def test_custom_route(self):
        core.setup(self.payload(), quiet)
        core.add_route({"subdomain": "nas", "service": "https://192.168.1.5:5001", "no_tls_verify": True}, quiet)
        rule = next(r for r in self.ingress() if r.get("hostname") == "nas.example.test")
        self.assertTrue(rule["originRequest"]["noTLSVerify"])
        for bad in ({"subdomain": "npm", "service": "http://x:1"}, {"subdomain": "a b", "service": "http://x:1"},
                    {"subdomain": "ok", "service": "file:///etc/passwd"}):
            with self.assertRaises(PanelError):
                core.add_route(bad, quiet)
        core.remove_route(store.load()["routes"][0]["id"], quiet)
        self.assertNotIn("nas.example.test", self.names())

    def test_rename_app_moves_dns(self):
        core.setup(self.payload(), quiet)
        core.configure_app("npm", "proxy", False, quiet)
        self.assertEqual(self.names(), ["portainer.example.test", "proxy.example.test"])

    def test_weak_password_and_hash(self):
        with self.assertRaises(PanelError):
            core.check_account(dict(ACCOUNT, password="short"))
        with self.assertRaises(PanelError):  # n8n would refuse it: no uppercase letter
            core.check_account(dict(ACCOUNT, password="lowercase-only-123"))
        core.check_account(ACCOUNT)
        stored = auth.hash_password("abc")
        self.assertTrue(auth.verify_password("abc", stored))
        self.assertFalse(auth.verify_password("abd", stored))

    def test_backup_keeps_five(self):
        core.setup(self.payload(), quiet)
        for index in range(6):
            (store.BACKUPS / f"backup-2000010{index}-000000.tar.gz").write_text("old")
        core.backup(quiet)
        self.assertEqual(len(list(store.BACKUPS.glob("backup-*.tar.gz"))), 5)


class FilesTest(unittest.TestCase):
    def test_languages_complete(self):
        data = {p.stem: json.loads(p.read_text()) for p in (REPO / "lang").glob("*.json")}
        for code, text in data.items():
            self.assertEqual(set(text), set(data["en"]), code)
        used = set()
        for path in [*(REPO / "panel").glob("*.py"), REPO / "web" / "app.js"]:
            used |= set(re.findall(r'"((?:err|log|field|btn|title|hint|confirm|cli|job|badge|perm|link)\.[a-z_0-9]+)"',
                                   path.read_text()))
        for app in docker.catalog():
            used.add(f"app.{app}.desc")
        self.assertEqual(used - set(data["en"]), set())


if __name__ == "__main__":
    unittest.main()
