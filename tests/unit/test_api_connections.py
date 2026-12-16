"""

"""

import os
import unittest
from unittest.mock import patch, MagicMock
from src.utils.connections import openstack_connection, guacamole_connection, build_openstack_token_kwargs

class TestConnections(unittest.TestCase):
    """
    Tests the OpenStack and Guacamole connectionss.
    """
    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_successful(self,
                                             mock_error_msg,
                                             mock_success_msg,
                                             mock_info_msg,
                                             mock_general_msg,
                                             mock_connect):
        """
        Test for successful openstack connection.

        Args:
            self: the object itself
            mock_error_msg: MagicMock for error message patch
            mock_success_msg: MagicMock for success message patch
            mock_info_msg: MagicMock for info message patch
            mock_general_msg: MagicMock for general message patch
            mock_connect: MagicMock for connect patch

        Returns:
            None
        """
        mock_connect.return_value = MagicMock()

        cloud = 'test_cloud'
        openstack_clouds = {
            'auth': {
                'auth_url': 'http://example.com'
            }
        }
        debug = True

        result = openstack_connection(cloud, openstack_clouds, debug)

        self.assertEqual(result, mock_connect.return_value)
        mock_general_msg.assert_called_once()
        mock_success_msg.assert_called_once()
        mock_info_msg.assert_called_once()
        mock_error_msg.assert_not_called()

    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_failure(self,
                                          mock_error_msg,
                                          mock_success_msg,
                                          mock_info_msg,
                                          mock_general_msg,
                                          mock_connect):
        """
        Test for unsuccessful openstack connection.

        Args:
            self: the object itself
            mock_error_msg: MagicMock for error message patch
            mock_success_msg: MagicMock for success message patch
            mock_info_msg: MagicMock for info message patch
            mock_general_msg: MagicMock for general message patch
            mock_connect: MagicMock for connect patch

        Returns:
            None
        """
        mock_connect.return_value = None

        cloud = 'test_cloud'
        openstack_clouds = {
            'auth': {
                'auth_url': 'http://example.com'
            }
        }
        debug = True

        result = openstack_connection(cloud, openstack_clouds, debug)

        self.assertEqual(result, mock_connect.return_value)
        mock_general_msg.assert_called_once()
        mock_error_msg.assert_called_once()
        mock_success_msg.assert_not_called()
        mock_info_msg.assert_not_called()

    @patch('src.utils.connections.session')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_guacamole_connection_successful(self,
                                             mock_error_msg,
                                             mock_success_msg,
                                             mock_info_msg,
                                             mock_general_msg,
                                             mock_session):
        """
        Test for successful guacamole connection.

        Args:
            self: the object itself
            mock_error_msg: MagicMock for error message patch
            mock_success_msg: MagicMock for success message patch
            mock_info_msg: MagicMock for info message patch
            mock_general_msg: MagicMock for general message patch
            mock_connect: MagicMock for connect patch

        Returns:
            None
        """
        mock_session.return_value = MagicMock()

        cloud = 'test_cloud'
        guacamole_clouds = {
            'host': 'guacamole.example.com',
            'data_source': 'mysql',
            'username': 'user',
            'password': 'pass'
        }
        debug = True

        result = guacamole_connection(cloud, guacamole_clouds, debug)

        self.assertEqual(result, mock_session.return_value)
        mock_general_msg.assert_called_once()
        mock_success_msg.assert_called_once()
        mock_error_msg.assert_not_called()
        mock_info_msg.assert_called_once()

    @patch('src.utils.connections.session')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_guacamole_connection_failure(self,
                                          mock_error_msg,
                                          mock_success_msg,
                                          mock_info_msg,
                                          mock_general_msg,
                                          mock_session):
        """
        Test for successful openstack connection.

        Args:
            self: the object itself
            mock_error_msg: MagicMock for error message patch
            mock_success_msg: MagicMock for success message patch
            mock_info_msg: MagicMock for info message patch
            mock_general_msg: MagicMock for general message patch
            mock_connect: MagicMock for connect patch

        Returns:
            None
        """
        mock_session.return_value = None

        cloud = 'test_cloud'
        guacamole_clouds = {
            'host': 'guacamole.example.com',
            'data_source': 'mysql',
            'username': 'user',
            'password': 'pass'
        }
        debug = True

        result = guacamole_connection(cloud, guacamole_clouds, debug)

        self.assertEqual(result, mock_session.return_value)
        mock_general_msg.assert_called_once()
        mock_error_msg.assert_called_once()
        mock_success_msg.assert_not_called()
        mock_info_msg.assert_not_called()

    @patch.dict(os.environ, {"OS_TOKEN": "test-token-123", "OS_USER_DOMAIN_NAME": "Default"}, clear=False)
    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_with_os_token_strips_unsupported_token_args(self,
                                                                              mock_error_msg,
                                                                              mock_success_msg,
                                                                              mock_info_msg,
                                                                              mock_general_msg,
                                                                              mock_connect):
        """Test that OS_TOKEN uses token auth when cloud uses token/no credentials and strips user_domain_name."""
        mock_connect.return_value = MagicMock()
        openstack_clouds = {
            'auth_type': 'token',
            'auth': {
                'auth_url': 'http://example.com:5000/v3',
                'username': 'admin',
                'password': 'secret',
                'user_domain_name': 'Default',
                'project_name': 'demo',
                'project_domain_name': 'Default',
            },
            'region_name': 'RegionOne',
        }

        result = openstack_connection('openstack', openstack_clouds, debug=True)

        self.assertEqual(result, mock_connect.return_value)
        mock_connect.assert_called_once_with(
            auth_type='token',
            auth={
                'auth_url': 'http://example.com:5000/v3',
                'project_name': 'demo',
                'project_domain_name': 'Default',
                'token': 'test-token-123',
            },
            region_name='RegionOne',
            load_envvars=False,
            load_yaml_config=False,
        )
        mock_success_msg.assert_called_once()
        mock_error_msg.assert_not_called()

    @patch.dict(os.environ, {"OS_TOKEN": "test-token-123"}, clear=False)
    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_skips_os_token_for_password_and_app_cred_clouds(self,
                                                                                  mock_error_msg,
                                                                                  mock_success_msg,
                                                                                  mock_info_msg,
                                                                                  mock_general_msg,
                                                                                  mock_connect):
        """Test that OS_TOKEN is ignored when cloud config uses password or application credentials."""
        mock_connect.return_value = MagicMock()
        password_cloud = {
            'auth': {
                'auth_url': 'http://example.com:5000/v3',
                'username': 'admin',
                'password': 'secret',
                'user_domain_name': 'Default',
                'project_name': 'demo',
            },
            'region_name': 'RegionOne',
        }
        openstack_connection('range_team', password_cloud, debug=False)
        mock_connect.assert_called_with(cloud='range_team')

        mock_connect.reset_mock()
        app_cred_cloud = {
            'auth_type': 'v3applicationcredential',
            'auth': {
                'auth_url': 'http://example.com:5000/v3',
                'application_credential_id': 'cred-id',
                'application_credential_secret': 'cred-secret',
            },
        }
        openstack_connection('app_cloud', app_cred_cloud, debug=False, timeout=30.0)
        mock_connect.assert_called_with(cloud='app_cloud', api_timeout=30.0)

    @patch.dict(os.environ, {"OS_TOKEN": "test-token-123", "OS_USER_DOMAIN_NAME": "Default"}, clear=False)
    def test_token_kwargs_load_cleanly_in_openstacksdk(self):
        """Ensure Token.__init__ accepts all keys produced by build_openstack_token_kwargs."""
        from openstack import connect as real_connect

        kwargs = build_openstack_token_kwargs({
            'auth_type': 'token',
            'auth': {
                'auth_url': 'http://example.com:5000/v3',
                'user_domain_name': 'Default',
                'project_name': 'demo',
                'project_domain_name': 'Default',
            },
        })
        conn = real_connect(**kwargs)
        self.assertIsNotNone(conn)

    @patch.dict(os.environ, {"OS_TOKEN": "env-token-456", "OS_AUTH_URL": "http://env.example.com:5000/v3"}, clear=False)
    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_with_os_token_env_only(self,
                                                         mock_error_msg,
                                                         mock_success_msg,
                                                         mock_info_msg,
                                                         mock_general_msg,
                                                         mock_connect):
        """Test that OS_TOKEN works when openstack_clouds is empty."""
        mock_connect.return_value = MagicMock()

        result = openstack_connection('openstack', {}, debug=True)

        self.assertEqual(result, mock_connect.return_value)
        mock_connect.assert_called_once_with(
            auth_type='token',
            auth={
                'token': 'env-token-456',
                'auth_url': 'http://env.example.com:5000/v3',
            },
            load_envvars=False,
            load_yaml_config=False,
        )
        mock_info_msg.assert_called_once_with('Endpoint: http://env.example.com:5000/v3', 'Connections', True)
        mock_success_msg.assert_called_once()
        mock_error_msg.assert_not_called()

    @patch.dict(os.environ, {
        "GUAC_HOST": "https://guac.env.local",
        "GUAC_DATA_SOURCE": "postgresql",
        "GUAC_USERNAME": "guacadmin",
        "GUAC_PASSWORD": "secret",
    }, clear=False)
    @patch('src.utils.connections.session')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_guacamole_connection_env_vars(self,
                                           mock_error_msg,
                                           mock_success_msg,
                                           mock_info_msg,
                                           mock_general_msg,
                                           mock_session):
        """Test that GUAC_* env vars allow connecting without clouds.yaml."""
        mock_session.return_value = MagicMock()

        result = guacamole_connection('guacamole', {}, debug=True)

        self.assertEqual(result, mock_session.return_value)
        mock_session.assert_called_once_with(
            'https://guac.env.local',
            'postgresql',
            'guacadmin',
            'secret',
        )
        mock_success_msg.assert_called_once()
        mock_error_msg.assert_not_called()


if __name__ == '__main__':
    unittest.main()
