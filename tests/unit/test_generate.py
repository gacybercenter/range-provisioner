import unittest
from src.utils.generate import generate_names, update_heat_params

class TestGenerate(unittest.TestCase):
    """
    Test the generate.py functions.
    """
    def test_generate_names(self):
        """
        Test the generate_names function for a single range
        and multiple ranges.
        """

        test_cases = [
            {
                'ranges': 1,
                'prefix': 'test',
                'expected_names': ['test']
            },
            {
                'ranges': 2,
                'prefix': 'test',
                'expected_names': ['test.1', 'test.2']
            }
        ]

        for test_case in test_cases:
            range_names = generate_names(test_case['ranges'],
                                         test_case['prefix'])
            self.assertEqual(range_names, test_case['expected_names'])

    def test_update_heat_params_with_env_precedence(self):
        heat_params = {
            'username': {'default': 'kali'},
            'count': {'default': 2},
            'nameserver': {'default': '10.100.10.3'},
        }
        env_data = {
            'parameter_defaults': {'nameserver': '1.1.1.1'},
            'parameters': {'username': 'env_user', 'count': 4},
        }
        heat_globals = {
            'parameters': [{'username': 'global_override'}]
        }
        merged = update_heat_params(heat_globals, heat_params, env_data=env_data)
        self.assertEqual(merged['username'], 'global_override')
        self.assertEqual(merged['count'], 4)
        self.assertEqual(merged['nameserver'], '1.1.1.1')

    def test_update_heat_params_missing_param_warns_not_errors(self):
        from unittest.mock import patch
        with patch('src.utils.generate.msg_format.warning_msg') as mock_warn, \
             patch('src.utils.generate.msg_format.error_msg') as mock_err:
            merged = update_heat_params(
                {'parameters': [{'nonexistent': 'val'}]},
                {},
            )
        self.assertEqual(merged, {})
        mock_warn.assert_called_once()
        mock_err.assert_not_called()

    def test_update_heat_params_globals_and_heat_precedence(self):
        heat_params = {
            'username': {'default': 'default_u'},
            'password': {'default': 'default_p'},
        }
        merged = update_heat_params(
            {'parameters': [{'password': 'heat_p'}]},
            heat_params,
            global_params=[{'username': 'global_u'}, {'password': 'global_p'}],
        )
        self.assertEqual(merged['username'], 'global_u')
        self.assertEqual(merged['password'], 'heat_p')


if __name__ == '__main__':
    unittest.main()
