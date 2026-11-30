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

    @patch.dict(os.environ, {"OS_TOKEN": "test-token-123"}, clear=False)
    @patch('src.utils.connections.connect')
    @patch('src.utils.connections.general_msg')
    @patch('src.utils.connections.info_msg')
    @patch('src.utils.connections.success_msg')
    @patch('src.utils.connections.error_msg')
    def test_openstack_connection_with_os_token_strips_password(self,
                                                                 mock_error_msg,
                                                                 mock_success_msg,
                                                                 mock_info_msg,
                                                                 mock_general_msg,
                                                                 mock_connect):
        """Test that OS_TOKEN uses token auth and strips username/password from cloud config."""
        mock_connect.return_value = MagicMock()
        openstack_clouds = {
            'auth': {
                'auth_url': 'http://example.com:5000/v3',
                'username': 'admin',
                'password': 'secret',
                'project_name': 'demo',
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
                'token': 'test-token-123',
            },
            region_name='RegionOne',
        )
        mock_success_msg.assert_called_once()
        mock_error_msg.assert_not_called()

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
