import unittest
from unittest.mock import Mock, patch
from guacamole import session
from src.objects.connections import Connection, NewConnections, ConnectionInstance

class TestConnection(unittest.TestCase):

    def setUp(self):
        self.mock_gconn = Mock(session)
        self.connection = Connection(
            gconn=self.mock_gconn,
            name='TestConnection',
            parent_identifier='ROOT',
            identifier=None,
            debug=False
        )

    def test_init(self):
        self.assertEqual(self.connection.name, 'TestConnection')
        self.assertEqual(self.connection.parent_identifier, 'ROOT')
        self.assertIsNone(self.connection.identifier)
        self.assertFalse(self.connection.debug)

    def test_eq(self):
        other = Connection(
            gconn=self.mock_gconn,
            name='TestConnection',
            parent_identifier='ROOT',
            identifier=None,
            debug=False
        )
        self.assertEqual(self.connection, other)

    def test_not_implemented_methods(self):
        with self.assertRaises(NotImplementedError):
            self.connection._create_connection()
        with self.assertRaises(NotImplementedError):
            self.connection._delete_connection()
        with self.assertRaises(NotImplementedError):
            self.connection._update_connection()
        with self.assertRaises(NotImplementedError):
            self.connection.detail()

    @patch('src.objects.connections.sleep')
    @patch('src.objects.connections.Connection._create_connection')
    def test_create(self, mock_create_connection: Mock, mock_sleep: Mock):
        test_delay = 0.1
        result = self.connection.create(test_delay)
        self.assertIsNotNone(result)
        mock_create_connection.assert_called_once()
        mock_sleep.assert_called_once_with(test_delay)

    @patch('src.objects.connections.sleep')
    @patch('src.objects.connections.Connection._delete_connection')
    def test_delete(self, mock_delete_connection: Mock, mock_sleep: Mock):
        test_delay = 0.1
        self.connection.identifier = 'existing_id'
        result = self.connection.delete(test_delay)
        self.assertIsNotNone(result)
        mock_delete_connection.assert_called_once()
        mock_sleep.assert_called_once_with(test_delay)

    @patch('src.objects.connections.sleep')
    @patch('src.objects.connections.Connection._update_connection')
    def test_update(self, mock_update_connection: Mock, mock_sleep: Mock):
        test_delay = 0.1
        self.connection.identifier = 'existing_id'
        result = self.connection.update(test_delay)
        self.assertIsNotNone(result)
        mock_update_connection.assert_called_once()
        mock_sleep.assert_called_once_with(test_delay)

    @patch('src.objects.connections.msg_format')
    def test_create_with_identifier(self, mock_msg_format: Mock):
        self.connection.identifier = 'existing_id'
        result = self.connection.create()
        self.assertIsNone(result)
        mock_msg_format.error_msg.assert_called_once()

    @patch('src.objects.connections.msg_format')
    def test_create_without_parent(self, mock_msg_format: Mock):
        self.connection.parent_identifier = None
        result = self.connection.create()
        self.assertIsNone(result)
        mock_msg_format.error_msg.assert_called_once()

    @patch('src.objects.connections.msg_format')
    def test_delete_without_identifier(self, mock_msg_format: Mock):
        result = self.connection.delete()
        self.assertIsNone(result)
        mock_msg_format.error_msg.assert_called_once()

    @patch('src.objects.connections.msg_format')
    def test_update_without_identifier(self, mock_msg_format: Mock):
        result = self.connection.update()
        self.assertIsNone(result)
        mock_msg_format.error_msg.assert_called_once()

    @patch('src.objects.connections.msg_format')
    def test_update_without_parent(self, mock_msg_format: Mock):
        self.connection.parent_identifier = None
        result = self.connection.update()
        self.assertIsNone(result)
        mock_msg_format.error_msg.assert_called_once()


class TestConnectionManagerIPs(unittest.TestCase):

    def _make_manager(self, templates: dict) -> NewConnections:
        mock_gconn = Mock(session)
        mock_oconn = Mock()
        conn_data = {'connectionTemplates': templates}
        return NewConnections(
            gconn=mock_gconn,
            oconn=mock_oconn,
            conn_data=conn_data,
            debug=False,
        )

    def test_hardset_hostname_and_guacd_hostname_ips_without_servers(self):
        mgr = self._make_manager({
            'static_box': {
                'name': 'static_box',
                'protocol': 'rdp',
                'parent': 'ROOT',
                'parameters': {'hostname': '192.168.50.10'},
                'attributes': {'guacd-hostname': '10.20.30.40'},
            }
        })
        instances = [c for c in mgr.connections if isinstance(c, ConnectionInstance)]
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].parameters['hostname'], '192.168.50.10')
        self.assertEqual(instances[0].attributes['guacd-hostname'], '10.20.30.40')

    def test_hardset_hostname_ip_not_overwritten_when_server_matches(self):
        mock_gconn = Mock(session)
        mock_oconn = Mock()
        mock_oconn.list_servers.return_value = [
            {'name': 'kali-1', 'public_v4': '10.1.1.5', 'addresses': {}},
            {'name': 'guacd-node', 'public_v4': '10.1.1.2', 'addresses': {}},
        ]
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=mock_oconn,
            conn_data={
                'connectionTemplates': {
                    'kali_box': {
                        'pattern': 'kali',
                        'protocol': 'ssh',
                        'parent': 'ROOT',
                        'parameters': {'hostname': '172.16.0.99'},
                        'attributes': {'guacd-hostname': '10.0.0.2'},
                    }
                }
            },
            debug=False,
        )
        instances = [c for c in mgr.connections if isinstance(c, ConnectionInstance)]
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].parameters['hostname'], '172.16.0.99')
        self.assertEqual(instances[0].attributes['guacd-hostname'], '10.0.0.2')

    def test_top_level_guacd_and_network_ip_selection(self):
        mock_gconn = Mock(session)
        mock_oconn = Mock()
        mock_oconn.list_servers.return_value = [
            {
                'name': 'kali-1',
                'public_v4': '203.0.113.10',
                'private_v4': '10.1.0.10',
                'addresses': {
                    'mgmt': [{'addr': '10.99.0.10', 'OS-EXT-IPS:type': 'fixed'}],
                    'target': [{'addr': '172.16.5.10', 'OS-EXT-IPS:type': 'fixed'}],
                },
            }
        ]
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=mock_oconn,
            conn_data={
                'guacd': {'hostname': '10.50.0.5', 'port': 4822},
                'connectionTemplates': {
                    'kali': {
                        'pattern': 'kali',
                        'protocol': 'rdp',
                        'parent': 'ROOT',
                        'network': 'mgmt',
                        'ip_type': 'fixed',
                    }
                },
            },
            debug=False,
        )
        instances = [c for c in mgr.connections if isinstance(c, ConnectionInstance)]
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].parameters['hostname'], '10.99.0.10')
        self.assertEqual(instances[0].attributes['guacd-hostname'], '10.50.0.5')
        self.assertEqual(instances[0].attributes['guacd-port'], '4822')


if __name__ == '__main__':
    unittest.main()