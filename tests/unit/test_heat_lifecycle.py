"""
Unit tests for HeatStack lifecycle (rollback, timeout, environment_files)
and ProvisionEngine retry/ignore-missing behavior.
"""
import unittest
from unittest.mock import MagicMock, patch

from src.objects.heat import HeatStack
from src.provision.engine import ProvisionEngine
from src.utils.connections import openstack_connection


class TestHeatLifecycle(unittest.TestCase):
    def test_heat_stack_create_passes_rollback_timeout_and_env_files(self):
        mock_conn = MagicMock()
        mock_conn.get_stack.return_value = None
        mock_conn.create_stack.return_value = {"id": "stack-123"}

        stack = HeatStack(
            conn=mock_conn,
            name="test-stack",
            template_file="templates/main.yaml",
            parameters={"username": "kali"},
            debug=False,
            environment_files=["templates/env.yaml"],
            rollback=True,
            timeout=180.0,
        )
        res = stack.create(delay=0)

        self.assertEqual(res, {"id": "stack-123"})
        mock_conn.create_stack.assert_called_once_with(
            name="test-stack",
            template_file="templates/main.yaml",
            wait=True,
            rollback=True,
            environment_files=["templates/env.yaml"],
            timeout_mins=3,
            username="kali",
        )

    def test_heat_stack_rollback_stack(self):
        mock_conn = MagicMock()
        existing_stack = MagicMock(id="stack-123")
        mock_conn.get_stack.return_value = existing_stack
        mock_conn.orchestration.rollback_stack.return_value = existing_stack

        stack = HeatStack(conn=mock_conn, name="test-stack")
        res = stack.rollback_stack(delay=0)

        self.assertEqual(res, existing_stack)
        mock_conn.orchestration.rollback_stack.assert_called_once_with(existing_stack)

    def test_engine_execute_step_retries_and_succeeds(self):
        engine = ProvisionEngine(dry_run=False, retries=2)
        calls = {"count": 0}

        def flaky():
            calls["count"] += 1
            if calls["count"] < 3:
                raise RuntimeError("transient 503")

        with patch("src.provision.engine.time.sleep"):
            engine._execute_step("Heat", flaky)

        self.assertEqual(calls["count"], 3)

    def test_engine_execute_step_ignore_missing_on_delete(self):
        engine = ProvisionEngine(dry_run=False, ignore_missing=True)

        def delete_missing():
            raise RuntimeError("404 Resource Not Found")

        # Should not raise when ignore_missing=True and is_delete=True
        engine._execute_step("Heat", delete_missing, is_delete=True)

    @patch("src.utils.connections.connect")
    def test_openstack_connection_passes_api_timeout(self, mock_connect):
        mock_connect.return_value = MagicMock()
        openstack_connection("openstack", {"auth": {"auth_url": "http://localhost:5000/v3"}}, timeout=45.0)
        mock_connect.assert_called_once_with(cloud="openstack", api_timeout=45.0)

    @patch("src.provision.engine.guac.provision")
    @patch("src.provision.engine.connections.guacamole_connection")
    @patch("src.provision.engine.connections.openstack_connection")
    def test_engine_connects_openstack_for_guacamole_target(self, mock_os, mock_guac, mock_guac_prov):
        mock_os.return_value = MagicMock()
        mock_guac.return_value = MagicMock()
        engine = ProvisionEngine(
            globals_config={"globals": {"organization": "test"}, "heat": {"cloud": "e1337"}, "guacamole": {"cloud": "e1337-guac"}},
            clouds_config={"e1337": {"auth": {"auth_url": "http://os"}}, "e1337-guac": {"host": "http://guac"}},
            dry_run=False,
        )
        res = engine.run(target="guacamole", action="create")
        self.assertTrue(res.success)
        mock_os.assert_called_once()
        mock_guac.assert_called_once()

    def test_dry_run_discovers_mock_servers_from_guac_templates(self):
        engine = ProvisionEngine(
            globals_config={
                "globals": {"organization": "gravity-falls-new", "amount": 1},
                "heat": {"provision": False},
                "guacamole": {
                    "provision": True,
                    "conn_params": {
                        "groups": {"gravity-falls-new": {"parent": "ROOT"}},
                        "connectionTemplates": {
                            "gravity-falls-new.attack.kali": {
                                "parent": "gravity-falls-new",
                                "pattern": "gravity-falls-new.attack.kali",
                                "sharingProfiles": [{"parameters": {"read-only": "true"}}],
                            },
                            "gravity-falls-new.shack.webserver": {"parent": "gravity-falls-new", "pattern": "gravity-falls-new.shack.webserver"},
                            "gravity-falls-new.ctfd": {"parent": "gravity-falls-new", "pattern": "gravity-falls-new.ctfd"},
                        },
                        "users": {
                            "gravity-falls-new.user": {
                                "username": "gravity-falls-new.user",
                                "password": "pass",
                                "permissions": {"connectionPermissions": ["gravity-falls-new.attack.kali"]},
                            }
                        },
                    },
                },
            },
            dry_run=True,
        )
        res = engine.run(target="guacamole", action="create")
        self.assertTrue(res.success)

    def test_plan_renders_jinja_guac_template_with_amount(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            guac_path = f"{tmpdir}/guac.yaml"
            with open(guac_path, "w", encoding="utf-8") as f:
                f.write(
                    "groups:\n"
                    "  {{ organization }}:\n"
                    "    parent: ROOT\n"
                    "connectionTemplates:\n"
                    "{% for i in range(1, amount + 1) %}\n"
                    "  {{ organization }}.kali.{{ i }}:\n"
                    "    parent: {{ organization }}\n"
                    "    protocol: rdp\n"
                    "{% endfor %}\n"
                    "users:\n"
                    "  student:\n"
                    "    password: secret\n"
                )

            engine = ProvisionEngine(
                globals_config={
                    "globals": {"organization": "gravity-falls-new", "amount": 2, "template_dir": tmpdir},
                    "guacamole": {"guac_file": "guac.yaml"},
                },
                dry_run=True,
            )
            plan = engine.plan(target="full", action="create")
            self.assertEqual(plan.warnings, [])
            self.assertEqual(plan.guac_groups, ["gravity-falls-new"])
            self.assertEqual(plan.guac_connections, ["gravity-falls-new.kali.1", "gravity-falls-new.kali.2"])
            self.assertEqual(plan.guac_users, ["student"])

    def test_heat_jinja_temp_file_created_in_template_dir(self):
        import os
        import tempfile
        from src.provision import heat as heat_prov

        with tempfile.TemporaryDirectory() as tmpdir:
            tpl_dir = os.path.join(tmpdir, "templates")
            os.makedirs(os.path.join(tpl_dir, "scripts"))
            heat_path = os.path.join(tpl_dir, "main.yaml")
            with open(heat_path, "w", encoding="utf-8") as f:
                f.write(
                    "heat_template_version: 2018-03-02\n"
                    "parameters:\n"
                    "  container_name:\n"
                    "    type: string\n"
                    "resources:\n"
                    "  win:\n"
                    "    type: OS::Nova::Server\n"
                    "    properties:\n"
                    "      user_data: {get_file: scripts/windows.ps1}\n"
                )

            captured_paths = []
            mock_oconn = MagicMock()
            mock_oconn.get_stack.return_value = None

            def fake_create_stack(**kwargs):
                captured_paths.append(os.path.abspath(kwargs["template_file"]))
                return MagicMock()

            mock_oconn.create_stack.side_effect = fake_create_stack

            heat_prov.provision(
                mock_oconn,
                {"organization": "mocksoc-camellia", "template_dir": tpl_dir},
                {"provision": True, "heat_file": "main.yaml", "jinja": True, "pause": 0},
                debug=False,
            )

            self.assertEqual(len(captured_paths), 1)
            self.assertEqual(os.path.dirname(captured_paths[0]), tpl_dir)
            self.assertFalse(os.path.exists(captured_paths[0]))

    def test_heat_jinja_include_relative_to_project_root(self):
        import os
        import tempfile
        from src.provision import heat as heat_prov

        with tempfile.TemporaryDirectory() as tmpdir:
            tpl_dir = os.path.join(tmpdir, "templates")
            os.makedirs(os.path.join(tpl_dir, "seconion"))
            with open(os.path.join(tpl_dir, "seconion", "managersearch.yaml"), "w", encoding="utf-8") as f:
                f.write("  managersearch:\n    type: OS::Nova::Server\n")

            with open(os.path.join(tpl_dir, "main.yaml"), "w", encoding="utf-8") as f:
                f.write(
                    "heat_template_version: 2018-03-02\n"
                    "resources:\n"
                    "{% include 'templates/seconion/managersearch.yaml' %}\n"
                )

            rendered_templates = []
            mock_oconn = MagicMock()
            mock_oconn.get_stack.return_value = None

            def fake_create_stack(**kwargs):
                with open(kwargs["template_file"], "r", encoding="utf-8") as tf:
                    rendered_templates.append(tf.read())
                return MagicMock()

            mock_oconn.create_stack.side_effect = fake_create_stack

            heat_prov.provision(
                mock_oconn,
                {"organization": "test-org", "template_dir": tpl_dir},
                {"provision": True, "heat_file": "templates/main.yaml", "jinja": True, "pause": 0},
                debug=False,
            )

            mock_oconn.create_stack.assert_called_once()
            self.assertIn("managersearch", rendered_templates[0])

    @patch("src.provision.engine.connections.openstack_connection")
    def test_engine_delete_heat_works_when_heat_update_true_in_config(self, mock_os_conn):
        mock_oconn = MagicMock()
        mock_oconn.get_stack.return_value = {"id": "stack-uuid-1", "name": "image.dev"}
        mock_oconn.delete_stack.return_value = True
        mock_os_conn.return_value = mock_oconn

        engine = ProvisionEngine(
            globals_config={
                "globals": {"organization": "image.dev"},
                "heat": {"provision": True, "update": True, "cloud": "rsc-range-team", "pause": 0},
            },
            clouds_config={"rsc-range-team": {"auth": {"auth_url": "https://os.example.com/v3"}}},
            dry_run=False,
            ignore_missing=True,
        )
        res = engine.run(target="heat", action="delete")

        self.assertTrue(res.success, msg=res.errors)
        mock_oconn.update_stack.assert_not_called()
        mock_oconn.delete_stack.assert_called_once_with(name_or_id="stack-uuid-1", wait=True)

    def test_heat_stack_delete_falls_back_to_orchestration_stacks_on_lookup_error(self):
        mock_conn = MagicMock()
        mock_conn.get_stack.side_effect = RuntimeError("404 Not Found")
        stack_obj = MagicMock()
        stack_obj.id = "stack-uuid-2"
        stack_obj.name = "image.dev"
        stack_obj.status = "CREATE_COMPLETE"
        mock_conn.orchestration.stacks.return_value = [stack_obj]
        mock_conn.delete_stack.return_value = False

        stack = HeatStack(conn=mock_conn, name="image.dev")
        res = stack.delete(delay=0)

        self.assertTrue(res)
        mock_conn.delete_stack.assert_called_once_with(name_or_id="stack-uuid-2", wait=True)
        mock_conn.orchestration.delete_stack.assert_called_once_with(stack_obj, ignore_missing=False)


if __name__ == '__main__':
    unittest.main()
