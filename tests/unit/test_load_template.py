import unittest
from unittest.mock import patch
from src.utils import load_template

class TestTemplateLoader(unittest.TestCase):
    
    def setUp(self):
        self.template_content = 'key: value'
        self.yaml_content = 'key: value'
        self.template_name = 'template.j2'
        self.yaml_file_name = 'main.yaml'
        self.invalid_yaml_file_name = 'main.txt'
        self.nonexistent_file_name = 'nonexistent.yaml'


    @patch('src.utils.load_template.load_template', return_value={'key': 'value'})
    @patch('src.utils.load_template.os.path.exists', return_value=True)
    @patch('src.utils.load_template.os.path.getsize', return_value=10)
    def test_load_yaml_file_success(self, mock_getsize, mock_exists, mock_load_template):
        result = load_template.load_yaml_file(self.yaml_file_name)
        self.assertEqual(result, {'key': 'value'})
    
    @patch('src.utils.load_template.os.path.exists', return_value=True)
    @patch('src.utils.load_template.os.path.getsize', return_value=0)
    def test_load_yaml_file_empty(self, mock_getsize, mock_exists):
        result = load_template.load_yaml_file(self.nonexistent_file_name)
        self.assertEqual(result, {})
    
    def test_load_yaml_file_invalid_extension(self):
        result = load_template.load_yaml_file(self.invalid_yaml_file_name)
        self.assertEqual(result, {})
    
    @patch('src.utils.load_template.safe_load', return_value={'key': 'value'})
    @patch('src.utils.load_template.Environment.get_template')
    def test_load_template_success(self, mock_template, mock_safe_load):
        mock_template.return_value.render.return_value = self.template_content
        result = load_template.load_template(self.template_name)
        self.assertEqual(result, {'key': 'value'})
    
    @patch('src.utils.load_template.Environment.get_template')
    def test_load_template_syntax_error(self, mock_get_template):
        mock_render = mock_get_template.return_value.render
        mock_render.side_effect = load_template.TemplateSyntaxError(message='error', lineno=1)
        with self.assertRaises(ValueError):
            result = load_template.load_template(self.template_name)
            self.assertEqual(result, {})

    def test_build_guac_context_and_placeholder_substitution(self):
        ctx = load_template.build_guac_context(
            globals_dict={'organization': 'fallback'},
            guacamole_globals={'org_name': 'gravity-falls-2'},
            heat_globals={
                'amount': 3,
                'parameters': [
                    {'username': 'user'},
                    {'password': 'passw0rd'},
                    {'rootpass': 'p@ssw0rd'},
                ],
            },
        )
        raw = "org: __ORGANIZATION_NAME__\namount: __AMOUNT__\nuser: __USERNAME__\npass: __PASSWORD__\nroot: __ROOTPASS__"
        rendered = load_template._substitute_placeholders(raw, ctx)
        self.assertIn("org: gravity-falls-2", rendered)
        self.assertIn("amount: 3", rendered)
        self.assertIn("user: user", rendered)
        self.assertIn("pass: passw0rd", rendered)
        self.assertIn("root: p@ssw0rd", rendered)

    def test_build_guac_context_precedence(self):
        ctx = load_template.build_guac_context(
            globals_dict={
                'organization': 'base_org',
                'parameters': [
                    {'username': 'global_user'},
                    {'password': 'global_pass'},
                    {'rootpass': 'global_root'},
                ],
            },
            heat_globals={
                'amount': 2,
                'parameters': [
                    {'password': 'heat_pass'},
                    {'rootpass': 'heat_root'},
                ],
            },
            guacamole_globals={
                'org_name': 'guac_org',
                'parameters': [
                    {'password': 'guac_pass'},
                ],
            },
        )
        self.assertEqual(ctx['username'], 'global_user')
        self.assertEqual(ctx['rootpass'], 'heat_root')
        self.assertEqual(ctx['password'], 'guac_pass')
        self.assertEqual(ctx['org_name'], 'guac_org')

    def test_build_heat_context_precedence(self):
        ctx = load_template.build_heat_context(
            globals_dict={
                'organization': 'my-org',
                'amount': 3,
                'parameters': [
                    {'username': 'global_user'},
                    {'password': 'global_pass'},
                    {'domain': 'global.local'},
                ],
            },
            heat_globals={
                'stack_name': 'custom-stack',
                'parameters': [
                    {'password': 'heat_pass'},
                ],
            },
            env_data={
                'parameters': {
                    'password': 'env_pass',
                    'domain': 'env.local',
                }
            },
        )
        self.assertEqual(ctx['organization'], 'my-org')
        self.assertEqual(ctx['stack_name'], 'custom-stack')
        self.assertEqual(ctx['amount'], 3)
        self.assertEqual(ctx['username'], 'global_user')
        self.assertEqual(ctx['domain'], 'env.local')
        self.assertEqual(ctx['password'], 'heat_pass')

    def test_guacamole_settings_jinja_defaults_true(self):
        from src.config.models import GuacamoleSettings
        self.assertTrue(GuacamoleSettings().jinja)
        self.assertFalse(GuacamoleSettings(jinja=False).jinja)

    def test_load_yaml_file_resolves_project_root_and_template_dir_includes(self):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tpl_dir = os.path.join(tmpdir, "templates")
            sub_dir = os.path.join(tpl_dir, "seconion")
            nested_dir = os.path.join(tpl_dir, "nested")
            os.makedirs(sub_dir)
            os.makedirs(nested_dir)

            with open(os.path.join(sub_dir, "managersearch.yaml"), "w", encoding="utf-8") as f:
                f.write("  managersearch:\n    type: OS::Nova::Server\n")

            with open(os.path.join(tpl_dir, "main.yaml"), "w", encoding="utf-8") as f:
                f.write(
                    "heat_template_version: 2018-03-02\n"
                    "resources:\n"
                    "{% include 'templates/seconion/managersearch.yaml' %}\n"
                )

            with open(os.path.join(nested_dir, "child.yaml"), "w", encoding="utf-8") as f:
                f.write(
                    "heat_template_version: 2018-03-02\n"
                    "resources:\n"
                    "{% include 'seconion/managersearch.yaml' %}\n"
                )

            # Absolute template_dir + root-relative heat_file outside CWD
            loaded_abs = load_template.load_yaml_file("templates/main.yaml", tpl_dir)
            self.assertIn("managersearch", loaded_abs["resources"])

            # Relative template_dir + root-relative heat_file from CWD
            orig_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)
                loaded_rel = load_template.load_yaml_file("templates/main.yaml", "templates")
                self.assertIn("managersearch", loaded_rel["resources"])

                loaded_nested = load_template.load_yaml_file("templates/nested/child.yaml", "templates")
                self.assertIn("managersearch", loaded_nested["resources"])
            finally:
                os.chdir(orig_cwd)


if __name__ == '__main__':
    unittest.main()
