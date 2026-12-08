"""Accounts and roles, driven through the real HTTP handler. No Docker or network needed."""
import http.client
import json
import os
import threading
import unittest
from unittest import mock

import test_core  # noqa: F401  (sets CFP_ROOT to a temporary folder before panel is imported)
from panel import auth, docker, server, store, upgrade, users
from panel.store import PanelError

PASSWORD = "Sup3r-secret-pass"
OTHER = "An0ther-long-pass"


class Client:
    def __init__(self, port):
        self.port, self.cookie, self.csrf = port, "", ""

    def call(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Cookie": self.cookie, "X-CSRF-Token": self.csrf}
        if body is not None:
            headers["Content-Type"] = "application/json"
        conn.request(method, path, None if body is None else json.dumps(body), headers)
        response = conn.getresponse()
        data = json.loads(response.read() or b"{}")
        cookie = response.getheader("Set-Cookie")
        if cookie:
            self.cookie = cookie.split(";")[0]
        conn.close()
        return response.status, data

    def login(self, name, password=PASSWORD):
        status, data = self.call("POST", "/api/login", {"username": name, "password": password})
        self.csrf = data.get("csrf", "")
        return status


class UsersTest(unittest.TestCase):
    def setUp(self):
        store.init_dirs()
        users.path().unlink(missing_ok=True)
        state = store.default_state()
        state.update(setup_done=True, domain="example.test", access_emails=["boss@example.test"],
                     apps={"vaultwarden": {"subdomain": "vault", "access": False, "ready": True, "secret": "TOP"}})
        state["admin"] = {"username": "boss", "email": "boss@example.test", "hash": auth.hash_password(PASSWORD)}
        store.save(state)
        server.SESSIONS = auth.Sessions()
        self.httpd = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)
        for patch in (mock.patch.object(server, "PLAIN_HTTP", True),
                      mock.patch.object(docker, "statuses", return_value={}),
                      mock.patch.object(upgrade, "choose")):
            patch.start()
            self.addCleanup(patch.stop)

    def client(self, name=None, password=PASSWORD):
        client = Client(self.httpd.server_port)
        if name:
            self.assertEqual(client.login(name, password), 200, name)
        return client

    def team(self):
        users.add("viv", "viv@example.test", "viewer", PASSWORD)
        users.add("opal", "opal@example.test", "operator", PASSWORD)

    def test_existing_account_becomes_the_admin(self):
        self.assertFalse(users.path().exists())
        boss = self.client("boss@example.test")  # sign in by email still works
        self.assertEqual(boss.call("GET", "/api/overview")[1]["me"]["role"], "admin")
        users.add("viv", "viv@example.test", "viewer", PASSWORD)
        self.assertEqual(sorted(users.load()), ["boss", "viv"])
        self.assertEqual(users.path().stat().st_mode & 0o777, 0o600)
        self.assertNotIn(PASSWORD, users.path().read_text())

    def test_every_action_is_checked_against_the_role(self):
        self.team()
        viewer, operator = self.client("viv"), self.client("opal")
        for path, needed in server.NEEDS.items():
            if needed != "viewer":
                self.assertEqual(viewer.call("POST", path, {})[0], 403, path)
            if needed == "admin":
                self.assertEqual(operator.call("POST", path, {})[0], 403, path)
        self.assertEqual(viewer.call("POST", "/api/nothing", {})[0], 404)
        for choice, status in (("check", 200), ("later", 200), ("install", 403), ("skip", 403)):
            self.assertEqual(operator.call("POST", "/api/upgrade", {"choice": choice})[0], status, choice)
        self.assertEqual(self.client().call("POST", "/api/backup", {})[0], 401)

    def test_only_the_admin_sees_secrets_users_and_settings(self):
        self.team()
        data = self.client("opal").call("GET", "/api/overview")[1]
        self.assertEqual((data["users"], data["routes"], data["access_emails"]), ([], [], []))
        self.assertNotIn("TOP", json.dumps(data))
        data = self.client("boss").call("GET", "/api/overview")[1]
        self.assertEqual(len(data["users"]), 3)
        self.assertIn("TOP", json.dumps(data))
        self.assertNotIn("hash", json.dumps(data))

    def test_manage_users_in_the_browser(self):
        boss = self.client("boss")
        new = {"username": "viv", "email": "viv@example.test", "role": "viewer", "password": PASSWORD}
        self.assertEqual(boss.call("POST", "/api/users/add", new)[0], 200)
        for clash in ({"username": "VIV", "email": "x@example.test"}, {"username": "x_y", "email": "BOSS@example.test"}):
            status, data = boss.call("POST", "/api/users/add", {**new, **clash})
            self.assertEqual((status, data["error"]["key"]), (400, "err.user_exists"))
        self.assertEqual(boss.call("POST", "/api/users/add", {**new, "username": "weak_one", "email": "w@x.test",
                                                              "password": "short"})[0], 400)

        viv = self.client("viv")
        change = lambda **extra: boss.call("POST", "/api/users/update", {"username": "viv", **extra})[0]
        self.assertEqual(change(role="operator"), 200)  # applies without signing in again
        self.assertEqual(viv.call("GET", "/api/overview")[1]["me"]["role"], "operator")
        self.assertEqual(change(disabled=True), 200)
        self.assertEqual(viv.call("GET", "/api/overview")[0], 401)
        self.assertEqual(viv.login("viv"), 401)
        self.assertEqual(change(disabled=False), 200)
        viv = self.client("viv")
        self.assertEqual(change(password=OTHER), 200)
        self.assertEqual(viv.call("GET", "/api/overview")[0], 401)  # old session is void
        viv = self.client("viv", OTHER)
        self.assertEqual(boss.call("POST", "/api/users/delete", {"username": "viv"})[0], 200)
        self.assertEqual(viv.call("GET", "/api/overview")[0], 401)

    def test_a_change_made_in_the_terminal_ends_the_web_session(self):
        self.team()
        opal = self.client("opal")
        users.change("opal", disabled=True)
        self.assertEqual(opal.call("POST", "/api/backup", {})[0], 401)

    def test_nobody_locks_everyone_out(self):
        boss = self.client("boss")
        for path, body in (("/api/users/delete", {}), ("/api/users/update", {"disabled": True}),
                           ("/api/users/update", {"role": "viewer"}), ("/api/users/update", {"password": OTHER})):
            status, data = boss.call("POST", path, {"username": "boss", **body})
            self.assertEqual((status, data["error"]["key"]), (400, "err.user_self"), body)
        for attempt in (lambda: users.delete("boss"), lambda: users.change("boss", disabled=True),
                        lambda: users.change("boss", role="operator")):  # the terminal too
            with self.assertRaises(PanelError) as caught:
                attempt()
            self.assertEqual(caught.exception.key, "err.last_admin")
        self.assertFalse(users.path().exists())  # nothing was saved

    def test_one_users_typos_do_not_lock_the_others_out(self):
        self.team()
        stranger = self.client()
        for _ in range(auth.MAX_PER_PEER):
            self.assertEqual(stranger.login("Viv", "wrong"), 401)
        self.assertEqual(stranger.login("viv"), 429)
        self.assertEqual(self.client().login("boss"), 200)

    def test_a_void_session_is_forgotten(self):
        self.team()
        self.client("opal")
        opal = self.client("opal")
        users.delete("opal")
        opal.call("GET", "/api/overview")
        self.assertEqual(len(server.SESSIONS.items), 1)  # the other one goes when it is next used

    def test_change_own_password(self):
        self.team()
        viv = self.client("viv")
        self.assertEqual(viv.call("POST", "/api/me/password", {"current": "wrong", "password": OTHER})[0], 400)
        self.assertEqual(viv.call("POST", "/api/me/password", {"current": PASSWORD, "password": OTHER})[0], 200)
        self.assertEqual(viv.call("GET", "/api/overview")[0], 200)  # stays signed in
        self.assertEqual(self.client().login("viv"), 401)
        self.assertEqual(self.client().login("viv", OTHER), 200)


if __name__ == "__main__":
    unittest.main()
