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


if __name__ == '__main__':
    unittest.main()
