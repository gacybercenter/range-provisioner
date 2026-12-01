import unittest
from unittest.mock import Mock, patch
from src.utils.guacamole import session
from src.objects.connections import Connection, NewConnections, ConnectionInstance, ConnectionGroup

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

    def test_create_is_idempotent_when_connection_already_exists(self):
        mock_gconn = Mock(session)
        mock_gconn.list_connection_groups.return_value = {}
        mock_gconn.detail_connection_group_connections.return_value = {
            'identifier': 'ROOT',
            'childConnections': [
                {
                    'identifier': '42',
                    'name': 'static_box',
                    'protocol': 'rdp',
                    'parentIdentifier': 'ROOT',
                    'attributes': {},
                }
            ],
        }
        mock_gconn.detail_connection.return_value = {'hostname': '192.168.50.10'}
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={
                'connectionTemplates': {
                    'static_box': {
                        'name': 'static_box',
                        'protocol': 'rdp',
                        'parent': 'ROOT',
                        'parameters': {'hostname': '192.168.50.10'},
                    }
                }
            },
            debug=False,
        )
        mgr.create(delay=0)
        mock_gconn.manage_connection.assert_not_called()
        self.assertEqual(mgr.connections[0].identifier, '42')

    def test_update_deletes_children_before_parent_groups(self):
        mock_gconn = Mock(session)
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={'connectionTemplates': {}},
            debug=False,
        )
        stale_group = ConnectionGroup(mock_gconn, 'old_grp', 'ROOT', 'ORGANIZATIONAL', identifier='10')
        stale_conn = ConnectionInstance(mock_gconn, 'ssh', 'old_box', '10', {'hostname': '10.0.0.1'}, identifier='20')
        mgr.current_connections = {stale_group, stale_conn}

        call_order = []
        stale_conn.delete = lambda delay=0: call_order.append('conn')
        stale_group.delete = lambda delay=0: call_order.append('group')

        mgr.update(delay=0)
        self.assertEqual(call_order, ['conn', 'group'])

    def test_extract_server_ip_falls_back_to_addresses_map(self):
        mock_gconn = Mock(session)
        mock_oconn = Mock()
        mock_oconn.list_servers.return_value = [
            {
                'name': 'gravity-falls-new.attack.kali.0',
                'public_v4': None,
                'private_v4': None,
                'addresses': {
                    'gravity-falls-new.attack.network': [
                        {'addr': '172.16.1.10', 'OS-EXT-IPS:type': 'fixed'}
                    ]
                },
            }
        ]
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=mock_oconn,
            conn_data={
                'connectionTemplates': {
                    'gravity-falls-new.attack.kali': {
                        'pattern': 'gravity-falls-new.attack.kali',
                        'protocol': 'rdp',
                        'parent': 'ROOT',
                    }
                }
            },
            debug=False,
        )
        instances = [c for c in mgr.connections if isinstance(c, ConnectionInstance)]
        self.assertEqual(len(instances), 1)
        self.assertEqual(instances[0].parameters['hostname'], '172.16.1.10')

    def test_create_updates_existing_connection_when_ip_or_parameter_changes(self):
        mock_gconn = Mock(session)
        mock_gconn.list_connection_groups.return_value = {}
        mock_gconn.detail_connection_group_connections.return_value = {
            'identifier': 'ROOT',
            'childConnections': [
                {
                    'identifier': '42',
                    'name': 'static_box',
                    'protocol': 'rdp',
                    'parentIdentifier': 'ROOT',
                    'attributes': {},
                }
            ],
        }
        mock_gconn.detail_connection.return_value = {
            'hostname': '192.168.50.10',
            'port': '3389',
            'read-only': '',
        }
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={
                'connectionTemplates': {
                    'static_box': {
                        'name': 'static_box',
                        'protocol': 'rdp',
                        'parent': 'ROOT',
                        'parameters': {'hostname': '192.168.50.20', 'port': 3389},
                    }
                }
            },
            debug=False,
        )
        mgr.create(delay=0)
        mock_gconn.manage_connection.assert_called_once_with(
            'rdp',
            'static_box',
            'ROOT',
            '42',
            {'hostname': '192.168.50.20', 'port': '3389'},
            {},
        )

    def test_update_ignores_empty_guacamole_parameter_defaults(self):
        mock_gconn = Mock(session)
        mock_gconn.list_connection_groups.return_value = {}
        mock_gconn.detail_connection_group_connections.return_value = {
            'identifier': 'ROOT',
            'childConnections': [
                {
                    'identifier': '42',
                    'name': 'static_box',
                    'protocol': 'rdp',
                    'parentIdentifier': 'ROOT',
                    'attributes': {},
                }
            ],
        }
        mock_gconn.detail_connection.return_value = {
            'hostname': '192.168.50.10',
            'port': '3389',
            'read-only': '',
        }
        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={
                'connectionTemplates': {
                    'static_box': {
                        'name': 'static_box',
                        'protocol': 'rdp',
                        'parent': 'ROOT',
                        'parameters': {'hostname': '192.168.50.10', 'port': 3389},
                    }
                }
            },
            debug=False,
        )
        mgr.update(delay=0)
        mock_gconn.manage_connection.assert_not_called()

    def test_update_removes_unused_old_connections_in_group(self):
        mock_gconn = Mock(session)
        mock_gconn.list_connection_groups.return_value = {
            '1991': {
                'name': 'gravity-falls-new',
                'parentIdentifier': 'ROOT',
                'type': 'ORGANIZATIONAL',
                'attributes': {},
            }
        }
        mock_gconn.detail_connection_group_connections.return_value = {
            'identifier': '1991',
            'name': 'gravity-falls-new',
            'parentIdentifier': 'ROOT',
            'type': 'ORGANIZATIONAL',
            'attributes': {},
            'childConnections': [
                {
                    'identifier': '42',
                    'name': 'gravity-falls-new.active',
                    'protocol': 'rdp',
                    'parentIdentifier': '1991',
                    'attributes': {},
                },
                {
                    'identifier': '99',
                    'name': 'gravity-falls-new.unused_old',
                    'protocol': 'rdp',
                    'parentIdentifier': '1991',
                    'attributes': {},
                    'sharingProfiles': [
                        {
                            'identifier': '990',
                            'name': 'gravity-falls-new.unused_old.share',
                            'primaryConnectionIdentifier': '99',
                        }
                    ],
                },
            ],
        }
        mock_gconn.detail_connection.return_value = {'hostname': '192.168.50.10'}
        mock_gconn.detail_sharing_profile.return_value = {'read-only': 'true'}

        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={
                'groups': {
                    'gravity-falls-new': {'parent': 'ROOT', 'type': 'ORGANIZATIONAL'}
                },
                'connectionTemplates': {
                    'gravity-falls-new.active': {
                        'name': 'gravity-falls-new.active',
                        'protocol': 'rdp',
                        'parent': 'gravity-falls-new',
                        'parameters': {'hostname': '192.168.50.10'},
                    }
                },
            },
            debug=False,
        )
        mgr.update(delay=0)

        mock_gconn.delete_sharing_profile.assert_called_once_with('990')
        mock_gconn.delete_connection.assert_called_once_with('99')
        mock_gconn.delete_connection_group.assert_not_called()

    def test_create_removes_unused_old_connections_in_group(self):
        mock_gconn = Mock(session)
        mock_gconn.list_connection_groups.return_value = {
            '1994': {
                'name': 'gravity-falls-new',
                'parentIdentifier': 'ROOT',
                'type': 'ORGANIZATIONAL',
                'attributes': {},
            }
        }
        mock_gconn.detail_connection_group_connections.return_value = {
            'identifier': '1994',
            'name': 'gravity-falls-new',
            'parentIdentifier': 'ROOT',
            'type': 'ORGANIZATIONAL',
            'attributes': {},
            'childConnections': [
                {
                    'identifier': '42',
                    'name': 'gravity-falls-new.active',
                    'protocol': 'rdp',
                    'parentIdentifier': '1994',
                    'attributes': {},
                },
                {
                    'identifier': '99',
                    'name': 'gravity-falls-new.unused_old',
                    'protocol': 'rdp',
                    'parentIdentifier': '1994',
                    'attributes': {},
                },
            ],
        }
        mock_gconn.detail_connection.return_value = {'hostname': '192.168.50.10'}

        mgr = NewConnections(
            gconn=mock_gconn,
            oconn=None,
            conn_data={
                'groups': {
                    'gravity-falls-new': {'parent': 'ROOT', 'type': 'ORGANIZATIONAL'}
                },
                'connectionTemplates': {
                    'gravity-falls-new.active': {
                        'name': 'gravity-falls-new.active',
                        'protocol': 'rdp',
                        'parent': 'gravity-falls-new',
                        'parameters': {'hostname': '192.168.50.10'},
                    }
                },
            },
            debug=False,
        )
        mgr.create(delay=0)

        mock_gconn.delete_connection.assert_called_once_with('99')
        mock_gconn.delete_connection_group.assert_not_called()


if __name__ == '__main__':
    unittest.main()