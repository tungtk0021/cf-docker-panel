"""Run: python3 -m unittest discover -s tests   (no Docker or network needed)."""
import contextlib
import io
import json
import os
import pty
import re
import shutil
import subprocess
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
from panel import auth, cli, cloudflare, core, custom, docker, provision, store, upgrade  # noqa: E402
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

    def test_cfp_apps_limits_the_catalog(self):
        with mock.patch.dict(os.environ, {"CFP_APPS": "portainer"}):
            self.assertEqual(list(docker.catalog()), ["cloudflared", "portainer"])
            core.setup(self.payload(), quiet)
        self.assertEqual(self.names(), ["portainer.example.test"])

    def test_ssh_service_switches_and_moves_port(self):
        port = [23979]

        def fake_port(new=None):
            port[0] = new or port[0]
            return port[0]

        with mock.patch.object(core.hostssh, "port", fake_port):
            core.setup(self.payload(), quiet)
            core.add_route({"subdomain": "old", "zone_id": "z1",
                            "service": "ssh://host.docker.internal:23979"}, quiet)
            core.install_app("ssh", "shell", False, ACCOUNT, quiet)
            rules = {r.get("hostname"): r["service"] for r in self.ingress()}
            self.assertEqual(rules["shell.example.test"], "ssh://ssh:2222")
            types = {a["domain"]: a["type"] for a in self.fake.access.values()}
            self.assertEqual(types["shell.example.test"], "ssh")  # Access forced on, browser terminal

            core.set_enabled("ssh", False, quiet)
            self.assertNotIn("shell.example.test", self.names())
            core.set_enabled("ssh", True, quiet)
            self.assertIn("shell.example.test", self.names())

            core.configure_app("ssh", "shell", True, quiet, ssh_port="2200")
            self.assertEqual(port[0], 2200)
            rules = {r.get("hostname"): r["service"] for r in self.ingress()}
            self.assertEqual(rules["old.example.test"], "ssh://host.docker.internal:2200")
            for bad in ("80", "70000", "22; reboot"):
                with self.assertRaises(PanelError):
                    core.configure_app("ssh", "shell", True, quiet, ssh_port=bad)
            self.assertEqual(port[0], 2200)

    def test_scan_service_is_chosen_at_setup_and_switches(self):
        core.setup(self.payload(apps={"scan": {"subdomain": "box-scan"}}), quiet)
        rules = {r.get("hostname"): r["service"] for r in self.ingress()}
        self.assertEqual(rules["box-scan.example.test"], "http://scan:8080")
        core.set_enabled("scan", False, quiet)
        self.assertNotIn("box-scan.example.test", self.names())
        core.set_enabled("scan", True, quiet)
        self.assertIn("box-scan.example.test", self.names())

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

    def test_cli_lists_only_removable_services_and_removes_one(self):
        core.setup(self.payload(), quiet)
        core.install_app("uptime-kuma", "status", False, ACCOUNT, quiet)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.installed()
        self.assertEqual([line.split("\t")[0] for line in out.getvalue().splitlines()], ["uptime-kuma"])
        with mock.patch.object(sys, "argv", ["cfp", "remove", "uptime-kuma", "--delete-data"]), \
                contextlib.redirect_stdout(io.StringIO()):
            cli.remove()
        self.assertNotIn("uptime-kuma", store.load()["apps"])
        self.assertNotIn("status.example.test", self.names())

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

    def test_remove_cloudflare_deletes_only_ours_and_reinstall_restores(self):
        self.fake.dns["other"] = {"id": "other", "name": "www.example.test", "type": "A", "content": "1.2.3.4"}
        core.setup(self.payload(), quiet)
        core.install_app("uptime-kuma", "status", True, ACCOUNT, quiet)
        core.remove_cloudflare(quiet)
        self.assertEqual(self.names(), ["www.example.test"])
        self.assertEqual((self.fake.tunnels, self.fake.access), ({}, {}))
        core.remove_cloudflare(quiet)  # running it again is harmless
        core.up(quiet)
        self.assertIn("status.example.test", self.names())
        self.assertEqual(len(self.fake.access), 1)

    def test_disable_unpublishes_and_enable_restores(self):
        core.setup(self.payload(), quiet)
        core.install_app("uptime-kuma", "status", True, ACCOUNT, quiet)
        core.set_enabled("uptime-kuma", False, quiet)
        self.assertNotIn("status.example.test", self.names())
        self.assertEqual(self.fake.access, {})
        docker.run.reset_mock()
        core.up(quiet)  # a reboot or upgrade must not bring it back
        self.assertNotIn("status.example.test", self.names())
        self.assertFalse(any("uptime-kuma/compose.yaml" in str(c) for c in docker.run.call_args_list))
        core.configure_app("uptime-kuma", "monitor", True, quiet)
        self.assertNotIn("monitor.example.test", self.names())
        core.set_enabled("uptime-kuma", True, quiet)
        self.assertIn("monitor.example.test", self.names())
        self.assertEqual(len(self.fake.access), 1)
        for app_id, enabled in (("npm", False), ("n8n", True)):  # required / not installed
            with self.assertRaises(PanelError):
                core.set_enabled(app_id, enabled, quiet)

    def form(self, **extra):
        return {"id": "router", "name": "Router", "kind": "image", "source": "example/router:1.0", "port": "20128",
                "data_paths": "/app/data", "env": "INITIAL_PASSWORD={{secret}}\nNOTE=a$b ${HOME}", **extra}

    def test_custom_service_lifecycle(self):
        core.setup(self.payload(), quiet)
        custom.add(self.form(), ACCOUNT, quiet)
        self.assertIn("router.example.test", self.names())
        service = json.loads((store.CUSTOM_APPS / "router/compose.yaml").read_text())["services"]["router"]
        self.assertEqual(service["volumes"], ["${CFP_DATA:?}/data:/app/data"])
        self.assertEqual(service["environment"],
                         {"INITIAL_PASSWORD": "${CFP_APP_SECRET:?}", "NOTE": "a$$b $${HOME}"})
        self.assertNotIn("ports", service)
        self.assertTrue(docker.catalog()["router"]["show_secret"])
        self.assertEqual(docker.app_dir("router"), store.CUSTOM_APPS / "router")
        core.set_enabled("router", False, quiet)
        self.assertNotIn("router.example.test", self.names())
        custom.delete("router", True, quiet)
        self.assertNotIn("router", docker.catalog())
        with self.assertRaises(PanelError):
            custom.delete("npm", True, quiet)

    def test_custom_service_from_git_and_failed_install(self):
        core.setup(self.payload(), quiet)
        docker.run.return_value = mock.Mock(returncode=1, stdout="", stderr="build failed")
        docker.run.side_effect = lambda args, **kw: (_ for _ in ()).throw(PanelError("err.docker", message="x"))
        form = self.form(kind="git", source="https://github.com/example/tool#main", env="")
        with self.assertRaises(PanelError):
            custom.add(form, ACCOUNT, quiet)
        docker.run.side_effect = None
        docker.run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
        self.assertNotIn("router.example.test", self.names())
        compose = json.loads((store.CUSTOM_APPS / "router/compose.yaml").read_text())
        self.assertEqual(compose["services"]["router"]["build"], "https://github.com/example/tool.git#main")
        docker.run.reset_mock()
        core.up(quiet)  # the broken one is skipped
        self.assertFalse(any("router/compose.yaml" in str(c) for c in docker.run.call_args_list))
        custom.delete("router", False, quiet)

    def test_custom_service_rejects_bad_input(self):
        core.setup(self.payload(), quiet)
        for bad in ({"id": "npm"}, {"id": "../x"}, {"id": "cloudflared"}, {"source": "x y"}, {"port": "0"},
                    {"data_paths": "/a/../b"}, {"data_paths": "/var/run/docker.sock:/x"}, {"env": "oops"},
                    {"kind": "git", "source": "file:///etc"}):
            with self.assertRaises(PanelError, msg=bad):
                custom.add(self.form(**bad), ACCOUNT, quiet)
        self.assertFalse(store.CUSTOM_APPS.exists())
        with self.assertRaises(PanelError) as caught:
            core.set_enabled("cloudflared", False, quiet)
        self.assertEqual(caught.exception.key, "err.required_app")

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


class UpgradeNoticeTest(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(store.CONFIG, ignore_errors=True)
        store.init_dirs()
        upgrade.DIR.mkdir()
        (upgrade.DIR / "status").write_text("available=1\nlatest=abc1234def\nversion=2.0\nchecked_at=5\nerror=\n")

    def test_skip_hides_only_that_version(self):
        self.assertTrue(upgrade.info()["show"])
        upgrade.choose("skip")
        self.assertFalse(upgrade.info()["show"])
        self.assertTrue(upgrade.info()["available"])
        (upgrade.DIR / "status").write_text("available=1\nlatest=fff\n")
        self.assertTrue(upgrade.info()["show"])

    def test_later_install_and_bad_choice(self):
        upgrade.choose("later")
        self.assertFalse(upgrade.info()["show"])
        upgrade.choose("install")
        self.assertEqual((upgrade.DIR / "request").read_text(), "apply")
        with self.assertRaises(PanelError):
            upgrade.choose("rm -rf /")


@unittest.skipUnless(os.geteuid() == 0 and shutil.which("git"), "needs root and git")
class UpgradeScriptTest(unittest.TestCase):
    """upgrade.sh against two local repositories, with a stand-in install.sh."""

    def setUp(self):
        base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, base)
        self.source, self.server = base / "source", base / "server"
        self.source.mkdir()
        self.git(self.source, "init", "-q", "-b", "main")
        shutil.copy(REPO / "upgrade.sh", self.source)
        (self.source / ".gitignore").write_text("/config/\n")
        self.commit("1.0", "git rev-parse HEAD > config/update/installed")
        self.git(base, "clone", "-q", str(self.source), str(self.server))

    def git(self, where, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args],
                       cwd=where, check=True, capture_output=True)

    def commit(self, version, install):
        (self.source / "VERSION").write_text(version + "\n")
        (self.source / "install.sh").write_text(install + "\n")
        self.git(self.source, "add", "-A")
        self.git(self.source, "commit", "-q", "-m", f"release {version}")

    def run_script(self, action, request=None):
        if request:
            (self.server / "config/update").mkdir(parents=True, exist_ok=True)
            (self.server / "config/update/request").write_text(request)
        return subprocess.run(["bash", str(self.server / "upgrade.sh"), action],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def read(self, name):
        return (self.server / "config/update" / name).read_text()

    def test_check_then_install_requested_by_panel(self):
        self.run_script("check")
        self.assertIn("available=0", self.read("status"))
        self.commit("2.0", "git rev-parse HEAD > config/update/installed")
        self.run_script("ask")  # no terminal: must not install anything
        self.assertIn("available=1", self.read("status"))
        self.assertIn("release 2.0", self.read("notes"))
        self.assertEqual((self.server / "VERSION").read_text(), "1.0\n")
        self.assertEqual(self.run_script("request", "apply").returncode, 0)
        self.assertEqual((self.server / "VERSION").read_text(), "2.0\n")
        self.assertEqual(self.read("result"), "ok\n")
        self.assertIn("available=0", self.read("status"))
        self.assertFalse((self.server / "config/update/request").exists())

    def test_failed_install_stays_available(self):
        self.run_script("check")
        (self.server / "config/update/installed").write_text(
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.server, text=True))
        self.commit("2.0", "exit 1")
        self.assertNotEqual(self.run_script("apply").returncode, 0)
        self.assertEqual(self.read("result"), "failed\n")
        self.run_script("check")  # pulled but not installed
        self.assertIn("available=1", self.read("status"))

    def test_local_changes_are_kept(self):
        self.commit("2.0", "true")
        (self.server / "VERSION").write_text("mine\n")
        self.assertNotEqual(self.run_script("apply").returncode, 0)
        self.assertEqual((self.server / "VERSION").read_text(), "mine\n")


@unittest.skipUnless(os.geteuid() == 0, "needs root")
class UninstallScriptTest(unittest.TestCase):
    """uninstall.sh with a stand-in docker that only records what it was asked to do."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        shutil.copy(REPO / "uninstall.sh", self.root)
        (self.root / ".env").write_text("CFP_PREFIX=cfptest\n")
        for name in ("config", "data", "backups", "apps/npm", "bin", "units"):
            (self.root / name).mkdir(parents=True)
        (self.root / "units/cfptest-upgrade.path").write_text("x")
        for extra in ("compose.yaml", "install.sh"):
            (self.root / extra).write_text("x")
        docker_stub = ('echo "$*" >> "$LOG"\n'
                       'case "$*" in *"panel.cli installed") printf "n8n\\tn8n\\nvaultwarden\\tVaultwarden\\n"; exit 0;; esac\n'
                       '[ "$1" = compose ] && exit "${CF_EXIT:-0}"\n'
                       'case "$*" in *--format*) echo "img-$$";; *) [ "$1" = ps ] && echo id1;; esac\nexit 0')
        for name, body in (("docker", docker_stub), ("systemctl", "exit 0")):
            path = self.root / "bin" / name
            path.write_text(f"#!/bin/sh\n{body}\n")
            path.chmod(0o755)

    def run_script(self, *args, **env):
        env = {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
               "LOG": str(self.root / "log"), "CFP_UNIT_DIR": str(self.root / "units"), **env}
        return subprocess.run(["bash", str(self.root / "uninstall.sh"), *args], env=env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def calls(self):
        return (self.root / "log").read_text()

    def run_terminal(self, answers, *args):
        """Same script on a real terminal, typing one answer at each "> " prompt."""
        env = {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}",
               "LOG": str(self.root / "log"), "CFP_UNIT_DIR": str(self.root / "units")}
        pid, fd = pty.fork()
        if pid == 0:
            os.execvpe("bash", ["bash", str(self.root / "uninstall.sh"), *args], env)
        out, answers = b"", list(answers)
        while True:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            out += chunk
            if out.endswith(b"> ") and answers:
                os.write(fd, (answers.pop(0) + "\n").encode())
        os.close(fd)
        return os.waitpid(pid, 0)[1], out.decode()

    def test_tick_one_service_then_confirm(self):
        # items: 1 n8n, 2 Vaultwarden, 3 everything, 4 Cloudflare, 5 data, 6 images, 7 code
        code, out = self.run_terminal(["1 5 6", "", "1 2", ""])
        self.assertEqual(code, 0, out)
        self.assertIn("panel.cli remove n8n --delete-data", self.calls())
        self.assertNotIn("remove vaultwarden", self.calls())
        self.assertNotIn("remove-cloudflare", self.calls())
        self.assertIn("image rm img-", self.calls())
        self.assertTrue((self.root / "data").exists())  # only that service's data, via the panel

    def test_unticked_confirmation_removes_nothing(self):
        for answers in (["3 5", "", "1", ""], ["3", "", "q"], ["q"], [""]):
            code, out = self.run_terminal(answers)
            self.assertEqual(code, 0, out)
        self.assertNotIn("rm -f", self.calls())
        self.assertNotIn("panel.cli remove", self.calls())
        self.assertTrue((self.root / "data").exists())

    def test_service_flag_and_unknown_service(self):
        self.assertEqual(self.run_script("--yes", "--service", "vaultwarden").returncode, 0)
        self.assertIn("panel.cli remove vaultwarden\n", self.calls())
        self.assertNotEqual(self.run_script("--yes", "--service", "nope").returncode, 0)
        self.assertNotIn("rm -f id1", self.calls())

    def test_purge_deletes_the_folder(self):
        result = self.run_script("--yes", "--purge")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.root.exists())

    def test_keeps_data_by_default(self):
        self.assertEqual(self.run_script("--yes").returncode, 0)
        self.assertIn("remove-cloudflare", self.calls())
        self.assertIn("rm -f id1", self.calls())
        self.assertIn("network rm cfptest_edge", self.calls())
        self.assertFalse((self.root / "units/cfptest-upgrade.path").exists())
        self.assertTrue((self.root / "data").exists())

    def test_delete_data_and_keep_cloudflare(self):
        self.assertEqual(self.run_script("--yes", "--delete-data", "--keep-cloudflare").returncode, 0)
        self.assertNotIn("remove-cloudflare", self.calls())
        for name in ("config", "data", "backups", ".env"):
            self.assertFalse((self.root / name).exists(), name)

    def test_nothing_removed_when_cloudflare_fails_or_unconfirmed(self):
        self.assertNotEqual(self.run_script("--yes", "--delete-data", CF_EXIT="1").returncode, 0)
        self.assertNotEqual(self.run_script().returncode, 0)  # no terminal, no --yes
        self.assertNotIn("rm -f", self.calls())
        self.assertTrue((self.root / "data").exists())


@unittest.skipUnless(os.geteuid() == 0, "needs root")
class SetupChoiceTest(unittest.TestCase):
    """cfp setup with a stand-in installer and docker."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        shutil.copy(REPO / "cfp", self.root)
        (self.root / "bin").mkdir()
        for path, body in ((self.root / "install.sh", 'echo "install $CFP_SETUP ${CFP_BIND:-}" >> log\n'
                                                      'echo CFP_PREFIX=cfptest > .env'),
                           (self.root / "bin/docker", 'case "$*" in *" ps "*) echo "$RUNNING";; '
                                                      '*) echo "docker $*" >> log;; esac')):
            path.write_text(f"#!/bin/sh\n{body}\n")
            path.chmod(0o755)

    def run_setup(self, *args, **env):
        env = {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ['PATH']}", "RUNNING": "", **env}
        env.pop("CFP_BIND", None)
        return subprocess.run(["bash", str(self.root / "cfp"), "setup", *args], env=env,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)

    def log(self):
        return (self.root / "log").read_text()

    def test_web_installs_and_opens_by_ip(self):
        self.assertEqual(self.run_setup("--web").returncode, 0)
        self.assertEqual(self.log(), "install web 0.0.0.0\n")

    def test_terminal_installs_only_when_needed(self):
        self.assertEqual(self.run_setup("--terminal").returncode, 0)
        self.assertIn("install terminal \n", self.log())
        self.assertIn("panel python -m panel.cli setup", self.log())
        (self.root / "log").unlink()
        self.assertEqual(self.run_setup("--terminal", RUNNING="abc").returncode, 0)
        self.assertNotIn("install", self.log())

    def test_asks_nothing_without_a_terminal(self):
        self.assertNotEqual(self.run_setup().returncode, 0)
        self.assertFalse((self.root / "log").exists())


class FilesTest(unittest.TestCase):
    def test_languages_complete(self):
        data = {p.stem: json.loads(p.read_text()) for p in (REPO / "lang").glob("*.json")}
        for code, text in data.items():
            self.assertEqual(set(text), set(data["en"]), code)
        used = set()
        for path in [*(REPO / "panel").glob("*.py"), REPO / "web" / "app.js"]:
            used |= set(re.findall(r'"((?:err|log|field|btn|title|hint|confirm|cli|job|badge|perm|link|tab|stat)\.[a-z_0-9]+)"',
                                   path.read_text()))
        for app in (a for a, meta in docker.catalog().items() if not meta["custom"]):
            used.add(f"app.{app}.desc")
        self.assertEqual(used - set(data["en"]), set())


if __name__ == "__main__":
    unittest.main()
