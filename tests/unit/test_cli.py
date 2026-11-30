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


if __name__ == "__main__":
    unittest.main()


