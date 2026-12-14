"""
Unit tests for Click CLI commands
"""
import json
import unittest
from click.testing import CliRunner
from src.cli import cli


class TestCLI(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_cli_version(self):
        result = self.runner.invoke(cli, ["--version"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("range-provisioner", result.output)

    def test_cli_help(self):
        result = self.runner.invoke(cli, ["--help"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("provision", result.output)
        self.assertIn("validate", result.output)
        self.assertIn("inspect", result.output)
        self.assertIn("serve", result.output)

    def test_cli_validate(self):
        result = self.runner.invoke(cli, ["validate", "--config", "globals.yaml"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("Validation Report", result.output)
        self.assertIn("Valid", result.output)

    def test_cli_inspect(self):
        result = self.runner.invoke(cli, ["inspect", "--config", "globals.yaml"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("Cyber Range", result.output)

    def test_cli_provision_dry_run(self):
        result = self.runner.invoke(cli, ["provision", "--dry-run", "--config", "globals.yaml"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("DRY-RUN SIMULATION", result.output)
        self.assertIn("Range provisioning completed successfully in", result.output)

    def test_cli_plan_json(self):
        result = self.runner.invoke(cli, ["plan", "--config", "globals.yaml", "--json"])
        self.assertEqual(result.exit_code, 0)
        data = json.loads(result.output)
        self.assertEqual(data["target"], "full")
        self.assertIn("stacks_to_create", data)

    def test_cli_validate_json(self):
        result = self.runner.invoke(cli, ["validate", "--config", "globals.yaml", "--json"])
        self.assertEqual(result.exit_code, 0)
        data = json.loads(result.output)
        self.assertTrue(data["is_valid"])

    def test_cli_provision_dry_run_json(self):
        result = self.runner.invoke(cli, ["provision", "--dry-run", "--config", "globals.yaml", "--json"])
        self.assertEqual(result.exit_code, 0)
        data = json.loads(result.output)
        self.assertTrue(data["success"])
        self.assertTrue(data["dry_run"])

    def test_cli_provision_rollback_dry_run_json(self):
        result = self.runner.invoke(cli, ["provision", "--target", "heat", "--action", "rollback", "--rollback", "--dry-run", "--config", "globals.yaml", "--json"])
        self.assertEqual(result.exit_code, 0)
        data = json.loads(result.output)
        self.assertTrue(data["success"])
        self.assertEqual(data["action"], "rollback")

    def test_cli_test_connection_with_config(self):
        import tempfile
        from unittest.mock import MagicMock, patch
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = f"{tmpdir}/globals.yaml"
            clouds_path = f"{tmpdir}/clouds.yaml"
            with open(cfg_path, "w", encoding="utf-8") as f:
                f.write(
                    "heat:\n"
                    "  cloud: my-os\n"
                    "  provision: true\n"
                    "guacamole:\n"
                    "  cloud: my-guac\n"
                    "  provision: true\n"
                )
            with open(clouds_path, "w", encoding="utf-8") as f:
                f.write(
                    "clouds:\n"
                    "  my-os:\n"
                    "    auth:\n"
                    "      auth_url: https://os.example.com:5000/v3\n"
                    "  my-guac:\n"
                    "    host: https://guac.example.com\n"
                    "    data_source: mysql\n"
                    "    username: admin\n"
                    "    password: secret\n"
                )
            with patch("src.utils.connections.openstack_connection", return_value=MagicMock()) as mock_os, \
                 patch("src.utils.connections.guacamole_connection", return_value=MagicMock()) as mock_guac:
                result = self.runner.invoke(cli, ["test-connection", "--config", cfg_path, "--clouds", clouds_path])
                self.assertEqual(result.exit_code, 0, msg=result.output)
                mock_os.assert_called_once()
                mock_os.return_value.authorize.assert_called_once()
                mock_guac.assert_called_once()

    def test_cli_test_connection_invalid_os_token_exits_3(self):
        import os
        from unittest.mock import MagicMock, patch

        mock_conn = MagicMock()
        mock_conn.authorize.side_effect = RuntimeError("401 Unauthorized: invalid token")
        with patch.dict(os.environ, {"OS_TOKEN": "bad-token", "OS_AUTH_URL": "https://os.example.com:5000/v3"}, clear=False), \
             patch("src.utils.connections.openstack_connection", return_value=mock_conn):
            result = self.runner.invoke(cli, ["test-connection", "--type", "openstack", "--clouds", "nonexistent-clouds.yaml"])
            self.assertEqual(result.exit_code, 3, msg=result.output)
            self.assertIn("authentication failed", result.output.lower())

    def test_cli_test_connection_unreachable_os_exits_1(self):
        import os
        from unittest.mock import MagicMock, patch

        mock_conn = MagicMock()
        mock_conn.authorize.side_effect = RuntimeError("Unable to establish connection: Connection refused")
        with patch.dict(os.environ, {"OS_TOKEN": "tok", "OS_AUTH_URL": "https://os.example.com:5000/v3"}, clear=False), \
             patch("src.utils.connections.openstack_connection", return_value=mock_conn):
            result = self.runner.invoke(cli, ["test-connection", "--type", "openstack", "--clouds", "nonexistent-clouds.yaml"])
            self.assertEqual(result.exit_code, 1, msg=result.output)
            self.assertIn("failed", result.output.lower())

    def test_cli_test_connection_guacamole_auth_failure_exits_3(self):
        import os
        from unittest.mock import patch
        from src.utils.guacamole import GuacamoleAPIError

        with patch.dict(
            os.environ,
            {"GUAC_HOST": "https://guac.example.com", "GUAC_USERNAME": "admin", "GUAC_PASSWORD": "bad"},
            clear=False,
        ), patch(
            "src.utils.connections.guacamole_connection",
            side_effect=GuacamoleAPIError("HTTP 401 Unauthorized", status_code=401),
        ):
            result = self.runner.invoke(cli, ["test-connection", "--type", "guacamole", "--clouds", "nonexistent-clouds.yaml"])
            self.assertEqual(result.exit_code, 3, msg=result.output)
            self.assertIn("authentication failed", result.output.lower())


if __name__ == "__main__":
    unittest.main()


