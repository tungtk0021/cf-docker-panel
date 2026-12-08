"""The internal PostgreSQL service, Adminer and the database list. No Docker or network needed."""
import contextlib
import io
import sys
from unittest import mock

import test_core
import test_users
from panel import cli, core, databases, docker, store
from panel.store import PanelError

ACCOUNT, quiet = test_core.ACCOUNT, test_core.quiet


class InternalServiceTest(test_core.CoreTest.__base__):
    setUp = test_core.CoreTest.setUp
    payload, names, ingress = test_core.CoreTest.payload, test_core.CoreTest.names, test_core.CoreTest.ingress

    def test_postgres_is_never_published(self):
        core.setup(self.payload(apps={"postgres": {"subdomain": "pg", "access": True}}), quiet)
        self.assertEqual(self.names(), ["npm.example.test", "portainer.example.test"])
        self.assertNotIn("postgres", str(self.ingress()))
        self.assertEqual(self.fake.access, {})
        core.up(quiet)
        self.assertEqual(len(self.fake.dns), 2)
        for refused in (lambda: core.configure_app("postgres", "pg", False, quiet),
                        lambda: core.set_enabled("postgres", False, quiet),
                        lambda: core.remove_app("postgres", True, quiet)):
            with self.assertRaises(PanelError):
                refused()

    def env(self, app_id):
        return (store.CONFIG / "env" / f"{app_id}.env").read_text()

    def test_new_installs_use_the_shared_database(self):
        core.setup(self.payload(), quiet)
        self.assertEqual(list(store.load()["apps"])[:2], ["postgres", "portainer"])
        self.assertIn("CFP_DB_NAME='cfp_npm'", self.env("npm"))
        core.install_app("n8n", None, False, ACCOUNT, quiet)
        self.assertIn("CFP_DB_TYPE='postgresdb'", self.env("n8n"))
        first = self.env("n8n")
        core.up(quiet)
        self.assertEqual(self.env("n8n"), first)  # same password on every start
        docker.run.reset_mock()
        core.remove_app("n8n", True, quiet)
        self.assertIn('DROP DATABASE IF EXISTS "cfp_n8n"', str(docker.run.call_args_list))

    def test_an_upgrade_adds_postgres_and_leaves_sqlite_services_alone(self):
        core.setup(self.payload(), quiet)
        state = store.load()
        del state["apps"]["postgres"]  # as installed before this version
        store.save(state)
        (store.DATA / "npm/.postgres").unlink()
        (store.DATA / "npm/data/database.sqlite").write_text("old data")
        core.up(quiet)
        self.assertTrue(store.load()["apps"]["postgres"]["ready"])
        self.assertNotIn("CFP_DB", self.env("npm"))

    def test_adminer_cannot_leave_access(self):
        core.setup(self.payload(), quiet)
        core.install_app("adminer", None, False, ACCOUNT, quiet)
        core.configure_app("adminer", "data", False, quiet)
        self.assertEqual([a["domain"] for a in self.fake.access.values()], ["data.example.test"])


def done(stdout=""):
    return mock.Mock(returncode=0, stdout=stdout, stderr="")


class DatabaseTest(test_core.CoreTest.__base__):
    def setUp(self):
        store.init_dirs()
        state = store.default_state()
        state["apps"]["postgres"] = {"subdomain": "", "access": False, "ready": True, "secret": "s"}
        store.save(state)
        patch = mock.patch.object(docker, "run", return_value=done())
        self.run_ = patch.start()
        self.addCleanup(patch.stop)

    def sql(self):
        return "".join(call.kwargs.get("input") or "" for call in self.run_.call_args_list)

    def test_add_isolates_and_keeps_the_password_off_the_command_line(self):
        made = databases.add("shop")
        self.assertIn('REVOKE ALL ON DATABASE "shop" FROM PUBLIC', self.sql())
        self.assertIn(made["password"], self.sql())
        self.assertNotIn(made["password"], str([call.args for call in self.run_.call_args_list]))
        self.assertEqual(made["url"], f"postgresql://shop:{made['password']}@cfp-postgres:5432/shop")

    def test_bad_names_never_reach_the_server(self):
        for bad in ("", "a", "Shop", "1x", 'x"; DROP DATABASE y; --', "x'y", "pg_x", "postgres", "cfp_npm", "x" * 32, None):
            with self.assertRaises(PanelError, msg=bad):
                databases.add(bad)
        self.run_.assert_not_called()

    def test_only_databases_made_here_can_be_changed(self):
        self.run_.return_value = done("cfp_npm|9 MB\nshop|8 MB\n")
        for name in ("postgres", "other", "cfp_npm"):
            for action in (databases.reset, databases.delete):
                with self.assertRaises(PanelError):
                    action(name)
        self.assertNotIn("DROP", self.sql())
        databases.delete("shop")
        self.assertIn('DROP DATABASE "shop"', self.sql())

    def test_terminal_delete_needs_the_name_typed_again(self):
        self.run_.return_value = done("shop|8 MB\n")
        with mock.patch.object(sys, "argv", ["cfp", "db", "delete", "shop"]), \
                contextlib.redirect_stdout(io.StringIO()):
            with mock.patch("builtins.input", return_value="y"), self.assertRaises(SystemExit):
                cli.database()
            self.assertNotIn("DROP", self.sql())
            def answer(prompt):
                with store.operation_lock():  # the panel stays usable while the question waits
                    return "shop"

            with mock.patch("builtins.input", side_effect=answer):
                cli.database()
        self.assertIn('DROP DATABASE "shop"', self.sql())

    def test_switched_off(self):
        store.save(store.default_state())
        with self.assertRaises(PanelError) as caught:
            databases.listing()
        self.assertEqual(caught.exception.key, "err.db_off")


class DatabaseApiTest(test_users.UsersTest.__base__):
    setUp = test_users.UsersTest.setUp
    client = test_users.UsersTest.client

    def test_admin_only_and_not_during_a_job(self):
        boss = self.client("boss")
        self.assertEqual(boss.call("GET", "/api/overview")[1]["database"], {"ready": False})
        with mock.patch.object(databases, "add", return_value={"name": "shop"}) as add:
            self.assertEqual(boss.call("POST", "/api/db/add", {"name": "shop"}), (200, {"name": "shop"}))
            with store.operation_lock():
                status, data = boss.call("POST", "/api/db/add", {"name": "shop"})
            self.assertEqual((status, data["error"]["key"]), (400, "err.busy"))
            add.assert_called_once_with("shop")
