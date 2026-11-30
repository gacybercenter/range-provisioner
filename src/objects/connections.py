"""
Connection Classes
"""
from time import sleep
from typing import Dict, Any, List
import ipaddress
import os
import re
import openstack.connection
import guacamole
from utils import msg_format, parse


def _is_ip_address(value: Any) -> bool:
    """Return True if value is a valid IPv4 or IPv6 address."""
    if not value:
        return False
    try:
        ipaddress.ip_address(str(value).strip())
        return True
    except ValueError:
        return False


def _extract_server_ip(server: dict, network: str | None = None, ip_type: str | None = None) -> str:
    """Select an IP address from a Nova server dict, optionally filtered by network and IP type."""
    addrs_map = server.get('addresses') or {}
    if network and network in addrs_map:
        candidates = addrs_map[network] or []
        if ip_type:
            for entry in candidates:
                if entry.get('OS-EXT-IPS:type') == ip_type and entry.get('addr'):
                    return entry['addr']
        for entry in candidates:
            if entry.get('addr'):
                return entry['addr']

    if ip_type:
        for entries in addrs_map.values():
            for entry in entries or []:
                if entry.get('OS-EXT-IPS:type') == ip_type and entry.get('addr'):
                    return entry['addr']

    ip_addr = server.get('public_v4') or server.get('private_v4')
    if ip_addr:
        return ip_addr

    for entries in addrs_map.values():
        for entry in entries or []:
            if entry.get('addr'):
                return entry['addr']

    return ''


class Connection:
    """
    Connection Template Object for Guacamole

    Args:
        gconn: Specific type of Connection object
        name: Name of the connection
        protocol: Protocol of the connection
        identifier: Identifier of the connection
        debug: Debug mode
    """

    def __init__(self,
                 gconn: guacamole.session,
                 name: str,
                 parent_identifier: str = "ROOT",
                 identifier: str | None = None,
                 debug: bool = False):

        self.gconn = gconn
        self.name = name
        self.parent_identifier = parent_identifier
        self.identifier = identifier
        self.debug = debug
        self.endpoint = "Guacamole"

    @staticmethod
    def _clean_empty_values(d: Dict[str, Any] | List[str]) -> Dict[str, Any]:
        """
        Removes None and empty values from a dictionary or a list,
        and returns a sorted object.
        """
        if not isinstance(d, (dict, list)):
            return {}

        if isinstance(d, list):
            return sorted([
                str(item)
                for item in d
                if item
            ])

        return_dict = {}
        for key, value in sorted(d.items()):
            if value:
                value = str(value) if isinstance(value, int) else value
                return_dict[str(key)] = value

        return return_dict

    def __hash__(self):
        return hash(
            tuple(sorted(vars(self)))
        )

    def __eq__(self, other):
        if not isinstance(other, self.__class__):
            return False

        return vars(self) == vars(other)

    def __str__(self):
        class_name = type(self).__name__
        output = f'{class_name}(\n'
        for key, value in self.__dict__.items():
            output += f'{key}: {value}\n'
        output += ')'
        return output

    def __repr__(self):
        return self.__str__()

    def create(self, delay: float = 0):
        """
        Creates a connection
        """
        if self.identifier:
            msg_format.error_msg(
                f"Counld not create'{self.name}'. {type(self).__name__} already exists.",
                self.endpoint
            )
            return None

        if not self.parent_identifier:
            msg_format.error_msg(
                f"Counld not create'{self.name}'. {type(self).__name__} parent not set.",
                self.endpoint
            )
            return None

        msg_format.general_msg(
            f"Creating {type(self).__name__} '{self.name}' under '{self.parent_identifier}'...",
            self.endpoint
        )

        response = self._create_connection()

        if isinstance(response, dict):
            self.identifier = response.get('identifier', self.identifier)

        msg_format.info_msg(response,
                            self.endpoint,
                            self.debug)
        sleep(delay)

        return response

    def delete(self, delay: float = 0):
        """
        Deletes a connection
        """
        if not self.identifier:
            msg_format.error_msg(
                f"Counld not delete'{self.name}'. {type(self).__name__} does not exist.",
                self.endpoint
            )
            return None

        msg_format.general_msg(
            f"Deleting {type(self).__name__} '{self.name}'...",
            self.endpoint
        )

        response = self._delete_connection()

        msg_format.info_msg(response,
                            self.endpoint,
                            self.debug)
        sleep(delay)

        return response

    def update(self, delay: float = 0):
        """
        Updates a connection
        """
        if not self.identifier:
            msg_format.error_msg(
                f"Counld not update'{self.name}'. {type(self).__name__} does not exist.",
                self.endpoint
            )
            return None

        if not self.parent_identifier:
            msg_format.error_msg(
                f"Counld not update'{self.name}'. {type(self).__name__} parent not set.",
                self.endpoint
            )
            return None

        msg_format.general_msg(
            f"Updating {type(self).__name__} '{self.name}' under '{self.parent_identifier}'...",
            self.endpoint
        )

        response = self._update_connection()

        if response:
            msg_format.error_msg(response,
                                 self.endpoint)
        sleep(delay)

        return response

    def _create_connection(self):
        """
        Default implementation for creating a connection
        """
        raise NotImplementedError("Create must be implemented in child class")

    def _delete_connection(self):
        """
        Default implementation for deleting a connection
        """
        raise NotImplementedError("Delete must be implemented in child class")

    def _update_connection(self):
        """
        Default implementation for updating a connection
        """
        raise NotImplementedError("Update must be implemented in child class")

    def detail(self):
        """
        Returns a detailed connection
        """
        raise NotImplementedError("Must be implemented in child class")


class ConnectionGroup(Connection):
    """
    Group of connections

    Args:
        gconn: Connection object
        name: Name of the group
        parent_identifier: Identifier of the parent group
        group_type: Type of the group
        attributes: Attributes of the group
        identifier: Identifier of the group
    """

    def __init__(self,
                 gconn: object,
                 name: str,
                 parent_identifier: str = "ROOT",
                 group_type: str = "ORGANIZATIONAL",
                 attributes: dict | None = None,
                 identifier: str | None = None,
                 debug: bool = False):

        super().__init__(gconn,
                         name,
                         parent_identifier,
                         identifier,
                         debug)

        self.type = group_type
        self.attributes = self._clean_empty_values(attributes)

    def _create_connection(self):
        """
        Default implementation for creating a connection group
        """
        return self.gconn.create_connection_group(self.name,
                                                  self.type,
                                                  self.parent_identifier,
                                                  self.attributes)

    def _delete_connection(self):
        """
        Default implementation for deleting a connection group
        """
        return self.gconn.delete_connection_group(self.identifier)

    def _update_connection(self):
        """
        Default implementation for updating a connection group
        """
        return self.gconn.update_connection_group(self.identifier,
                                                  self.name,
                                                  self.type,
                                                  self.parent_identifier,
                                                  self.attributes)

    def detail(self):
        """
        Gets details of a connection group
        """
        return self.gconn.detail_connection_group_connections(self.identifier)


class ConnectionInstance(Connection):
    """
    Connections

    Args:
        gconn: Connection object
        name: Name of the group
        parent_identifier: Identifier of the parent group
        group_type: Type of the group
        attributes: Attributes of the group
        identifier: Identifier of the group
    """

    def __init__(self,
                 gconn: object,
                 protocol: str,
                 name: str,
                 parent_identifier: str,
                 parameters: dict | None = None,
                 attributes: dict | None = None,
                 identifier: str | None = None,
                 debug: bool = False):

        super().__init__(gconn,
                         name,
                         parent_identifier,
                         identifier,
                         debug)

        self.protocol = protocol
        self.attributes = self._clean_empty_values(attributes)
        self.parameters = self._clean_empty_values(parameters)

    def _create_connection(self):
        """
        Default implementation for creating a connection
        """
        return self.gconn.manage_connection(self.protocol,
                                            self.name,
                                            self.parent_identifier,
                                            None,
                                            self.parameters,
                                            self.attributes)

    def _delete_connection(self):
        """
        Default implementation for deleting a connection
        """
        return self.gconn.delete_connection(self.identifier)

    def _update_connection(self):
        """
        Default implementation for updating a connection
        """
        return self.gconn.manage_connection(self.protocol,
                                            self.name,
                                            self.parent_identifier,
                                            self.identifier,
                                            self.parameters,
                                            self.attributes)

    def detail(self):
        """
        Gets details of a connection
        """
        self.parameters = self.gconn.detail_connection(
            self.identifier, 'parameters'
        )
        return self.parameters


class SharingProfile(Connection):
    """
    Sharing connections

    Args:
        gconn: Connection object
        name: Name of the group
        parent_identifier: Identifier of the parent group
        group_type: Type of the group
        attributes: Attributes of the group
        identifier: Identifier of the group
    """

    def __init__(self,
                 gconn: object,
                 name: str,
                 parent_identifier: str,
                 parameters: dict | None = None,
                 identifier: str | None = None,
                 debug: bool = False):

        super().__init__(gconn,
                         name,
                         parent_identifier,
                         identifier,
                         debug)

        self.parameters = self._clean_empty_values(parameters)

    def _create_connection(self):
        """
        Default implementation for creating a connection
        """
        return self.gconn.create_sharing_profile(self.parent_identifier,
                                                 self.name,
                                                 self.parameters,)

    def _delete_connection(self):
        """
        Default implementation for deleting a connection
        """
        return self.gconn.delete_sharing_profile(self.identifier)

    def _update_connection(self):
        """
        Default implementation for updating a connection
        """
        return self.gconn.update_sharing_profile(self.parent_identifier,
                                                 self.name,
                                                 self.identifier,
                                                 self.parameters,)

    def detail(self):
        """
        Gets details of a sharing profile
        """
        self.parameters = self.gconn.detail_sharing_profile(
            self.identifier, 'parameters'
        )
        return self.parameters


class CurrentConnections():
    """
    An object that holds connection groups, instances and sharing profiles
    """

    def __init__(self,
                 gconn: guacamole.session,
                 parent_identifier: str = 'ROOT',
                 names: list | str | None = None,
                 debug: bool = False):

        self.gconn = gconn
        self.parent_identifier = parent_identifier or 'ROOT'
        self.debug = debug
        self.endpoint = "Guacamole"


        msg_format.general_msg(f"Getting current connections under ID '{parent_identifier}'",
                               self.endpoint)
        self.tree = gconn.detail_connection_group_connections(
            parent_identifier
        )

        connections = self.extract_connections(self.tree)
        if isinstance(names, str):
            self.connections = [
                conn
                for conn in connections
                if names == conn.name
            ]
        elif isinstance(names, list):
            self.connections = [
                conn
                for conn in connections
                if any(name == conn.name for name in names)
            ]
        else:
            self.connections = connections

    def extract_connections(self,
                            obj: dict,
                            parent='ROOT') -> list[Connection]:
        """
        Recursively walks through an object and extracts connection groups,
        connections, and sharing groups.

        Parameters:
        obj (dict): The object to extract groups and connections from.

        Returns:
        object: The extracted connection groups, connections, and sharing groups.
        """
        conns = []

        if isinstance(obj, dict):
            if obj.get('name'):
                conn = obj.copy()
                conn['parent'] = parent
                if conn.get('childConnectionGroups'):
                    del conn['childConnectionGroups']
                if conn.get('childConnections'):
                    del conn['childConnections']
                if conn.get('sharingProfiles'):
                    del conn['sharingProfiles']

                conn_object = self.conn_object(conn)
                if conn_object:
                    conns.append(conn_object)

            for value in obj.values():
                if isinstance(value, (dict, list)):
                    child_conns = self.extract_connections(value,
                                                           parent)
                    conns.extend(child_conns)

        elif isinstance(obj, list):
            for item in obj:
                if isinstance(item, (dict, list)):
                    child_conns = self.extract_connections(item,
                                                           parent)
                    conns.extend(child_conns)
        return conns

    def conn_object(self,
                    dictionary: dict) -> Connection | None:
        """
        Returns a connection object from a dictionary
        """
        if dictionary.get('identifier') == 'ROOT':
            return None

        conn = None
        if dictionary.get('type'):
            conn = ConnectionGroup(self.gconn,
                                   dictionary['name'],
                                   dictionary['parentIdentifier'],
                                   dictionary['type'],
                                   dictionary.get('attributes'),
                                   dictionary['identifier'],
                                   debug=self.debug)
        if dictionary.get('protocol'):
            conn = ConnectionInstance(self.gconn,
                                      dictionary['protocol'],
                                      dictionary['name'],
                                      dictionary['parentIdentifier'],
                                      dictionary.get('parameters'),
                                      dictionary.get('attributes'),
                                      dictionary['identifier'],
                                      debug=self.debug)
            conn.detail()
        if dictionary.get('primaryConnectionIdentifier'):
            conn = SharingProfile(self.gconn,
                                  dictionary['name'],
                                  dictionary['primaryConnectionIdentifier'],
                                  dictionary.get('parameters'),
                                  dictionary['identifier'],
                                  debug=self.debug)
            conn.detail()

        msg_format.info_msg(f"Found {type(conn).__name__} '{conn.name}'",
                            self.endpoint,
                            self.debug)
        return conn

    def delete(self,
               delay: float = 0):
        """
        Deletes the Guacamole connections
        """
        msg_format.general_msg("Deleting connections...",
                               self.endpoint)
        for conn in self.connections:
            conn.delete(delay=delay)
            
        msg_format.success_msg("Deleted connections.",
                               self.endpoint)


class NewConnections():
    """
    An object that holds connection groups, instances and sharing profiles
    """

    def __init__(self,
                 gconn: guacamole.session,
                 oconn: openstack.connection.Connection,
                 conn_data: dict,
                 debug: bool = False):

        self.gconn = gconn
        self.oconn = oconn
        self.conn_data = conn_data
        self.debug = debug
        self.endpoint = "Guacamole"

        self.parent_groups: set[ConnectionGroup] = set()
        self.connections: List[Connection] = []
        self.current_connections: set[Connection] = set()
        self.defaults = conn_data.get('defaults') or {}
        self._find_current_conns()
        self._create_connection_groups()

        addresses = {}
        self._server_objects: Dict[str, dict] = {}
        templates = conn_data.get('connectionTemplates') or {}
        needs_openstack = any(
            not _is_ip_address((t or {}).get('parameters', {}).get('hostname'))
            for t in templates.values()
            if isinstance(t, dict)
        )
        if oconn and needs_openstack:
            try:
                servers = oconn.list_servers(filters={"status": "ACTIVE"})
                for server in servers:
                    self._server_objects[server['name']] = server
                    addresses[server['name']] = _extract_server_ip(server)
                msg_format.info_msg(
                    f"Discovered {len(addresses)} active OpenStack servers: {addresses}",
                    self.endpoint,
                    self.debug,
                )
            except Exception as e:
                msg_format.warning_msg(f"Could not query OpenStack server list: {e}", self.endpoint)
        elif needs_openstack and not oconn:
            msg_format.warning_msg(
                "No OpenStack connection available; cannot resolve dynamic server IPs for Guacamole.",
                self.endpoint,
            )
        self._create_connections(addresses)

    def _sync_connections(self,
                          prune_stale: bool = False,
                          delay: float = 0) -> None:
        """
        Idempotently create or update Guacamole groups, connections, and sharing profiles.
        When ``prune_stale`` is True, removes existing objects not in ``self.connections``
        (children before parents).
        """
        conns_by_ids = {}
        conn_map = {'ROOT': 'ROOT'}
        active_ids = set()

        for conn in self.current_connections:
            if conn.identifier:
                conns_by_ids[conn.identifier] = conn
                conn_map.setdefault(conn.name, conn.identifier)

        for conn in self.connections:
            if not conn.parent_identifier:
                conn.parent_identifier = 'ROOT'
            elif not str(conn.parent_identifier).isnumeric():
                conn.parent_identifier = conn_map.get(conn.parent_identifier, 'ROOT')

            existing_id = conn_map.get(conn.name)
            if existing_id:
                conn.identifier = existing_id
                active_ids.add(existing_id)
                old_conn = conns_by_ids.get(existing_id)
                if prune_stale:
                    if old_conn == conn:
                        msg_format.general_msg(
                            f"No changes needed for {type(conn).__name__} '{conn.name}'",
                            self.endpoint,
                        )
                    else:
                        conn.update(delay=delay)
                else:
                    msg_format.info_msg(
                        f"{type(conn).__name__} '{conn.name}' already exists (id={existing_id}); reusing.",
                        self.endpoint,
                        self.debug,
                    )
            else:
                conn.create(delay=delay)
                if conn.identifier:
                    active_ids.add(conn.identifier)

            if conn.identifier:
                conn_map[conn.name] = conn.identifier

        if prune_stale:
            # Delete children (SharingProfile -> ConnectionInstance -> ConnectionGroup) before parents
            delete_order = {SharingProfile: 0, ConnectionInstance: 1, ConnectionGroup: 2}
            stale = sorted(
                (c for c in self.current_connections if c.identifier and c.identifier not in active_ids),
                key=lambda c: delete_order.get(type(c), 1),
            )
            for conn in stale:
                conn.delete(delay=delay)

    def create(self,
               delay: float = 0):
        """
        Idempotently creates the Guacamole connections.
        """
        msg_format.general_msg("Creating connections...",
                               self.endpoint)
        self._sync_connections(prune_stale=False, delay=delay)
        msg_format.success_msg("Created connections.",
                               self.endpoint)

    def delete(self, delay: float = 0):
        """
        Deletes the Guacamole connections and groups.
        """
        msg_format.general_msg("Deleting connections...",
                               self.endpoint)
        for group in self.parent_groups:
            group.delete(delay=delay)
        for conn in self.current_connections:
            if isinstance(conn, ConnectionInstance) and conn.parent_identifier == 'ROOT':
                conn.delete(delay=delay)

        msg_format.success_msg("Deleted connections.",
                               self.endpoint)

    def update(self,
               delay: float = 0):
        """
        Updates the Guacamole connections and prunes stale items.
        """
        msg_format.general_msg("Updating connections...",
                               self.endpoint)
        self._sync_connections(prune_stale=True, delay=delay)
        msg_format.success_msg("Updated connections.",
                               self.endpoint)

    def _find_current_conns(self) -> dict:
        new_groups = self.conn_data.get('groups') or self.conn_data.get('stacks')
        if new_groups:
            conn_groups = self.gconn.list_connection_groups()
            for identifier, group in conn_groups.items():
                if group['name'] in new_groups and group['parentIdentifier'] == 'ROOT':
                    parent_group = ConnectionGroup(self.gconn,
                                                   group['name'],
                                                   'ROOT',
                                                   group['type'],
                                                   group.get('attributes'),
                                                   identifier,
                                                   debug=self.debug)
                    current_conns = CurrentConnections(self.gconn,
                                                       identifier,
                                                       None,
                                                       debug=self.debug).connections
                    self.current_connections.update(current_conns)
                    self.parent_groups.add(parent_group)

        # Also inspect ROOT-level connections for templates targeting ROOT
        root_templates = [
            (tdata or {}).get('name', tname)
            for tname, tdata in (self.conn_data.get('connectionTemplates') or {}).items()
            if (tdata or {}).get('parent', 'ROOT') == 'ROOT' or not new_groups
        ]
        if root_templates:
            root_conns = CurrentConnections(self.gconn,
                                            'ROOT',
                                            root_templates,
                                            debug=self.debug).connections
            self.current_connections.update(root_conns)

    def _create_connection_groups(self) -> None:
        if not self.conn_data.get('groups'):
            msg_format.general_msg("No connection groups specified.",
                                   self.endpoint)
            return

        msg_format.general_msg("Generating new connection groups...",
                               self.endpoint)
        defaults = self.defaults.get('groups') or {}
        for name, data in self.conn_data['groups'].items():
            new_data = parse.recursive_update(defaults, data)
            conn_group = self._create_connection_group(new_data, name)
            self.connections.append(conn_group)

    def _create_connections(self,
                            addresses: dict) -> None:
        if not self.conn_data.get('connectionTemplates'):
            msg_format.general_msg("No connection instances specified.",
                                   self.endpoint)
            return

        msg_format.general_msg("Generating new connections...",
                               self.endpoint)
        defaults = self.defaults.get('connectionTemplates') or {}
        global_guacd = self.conn_data.get('guacd') or {}
        for template, data in self.conn_data['connectionTemplates'].items():
            new_data = parse.recursive_update(defaults, data)
            attributes = new_data.get('attributes') or {}
            parameters = new_data.get('parameters') or {}
            hardset_hostname = parameters.get('hostname')
            has_hardset_ip = _is_ip_address(hardset_hostname)
            guacd_name = (
                attributes.get('guacd-hostname')
                or global_guacd.get('hostname')
                or os.environ.get('GUACD_HOST')
            )
            guacd_port = (
                attributes.get('guacd-port')
                or global_guacd.get('port')
                or os.environ.get('GUACD_PORT')
            )
            if guacd_port and 'guacd-port' not in attributes:
                attributes = {**attributes, 'guacd-port': str(guacd_port)}
                new_data = {**new_data, 'attributes': attributes}

            guacd_ip = self._get_guacd_ip(guacd_name,
                                          addresses) if guacd_name else ""
            net_name = new_data.get('network')
            ip_type = new_data.get('ip_type')

            found = False
            pattern = re.compile(new_data.get("pattern", template))
            for name, address in addresses.items():
                if pattern.search(name):
                    if has_hardset_ip:
                        target_addr = str(hardset_hostname).strip()
                    elif (net_name or ip_type) and hasattr(self, '_server_objects') and name in self._server_objects:
                        target_addr = _extract_server_ip(self._server_objects[name], net_name, ip_type) or address
                    else:
                        target_addr = address
                    conn_instances = self._create_connection_instances(new_data,
                                                                       name,
                                                                       target_addr,
                                                                       guacd_ip)
                    self.connections.extend(conn_instances)
                    found = True
            if not found and has_hardset_ip:
                conn_name = new_data.get('name', template)
                conn_instances = self._create_connection_instances(new_data,
                                                                   conn_name,
                                                                   str(hardset_hostname).strip(),
                                                                   guacd_ip)
                self.connections.extend(conn_instances)
                found = True
            if not found:
                msg_format.info_msg(f"No device with pattern '{pattern}' was found.",
                                    self.endpoint,
                                    self.debug)

    def _create_connection_group(self,
                                 data: dict,
                                 name: str) -> ConnectionGroup:
        group = ConnectionGroup(self.gconn,
                                data.get('name', name),
                                data.get('parent'),
                                data.get('type', 'ORGANIZATIONAL'),
                                data.get('attributes'),
                                None,
                                debug=self.debug)
        msg_format.info_msg(group,
                            self.endpoint,
                            self.debug)
        return group

    def _create_connection_instances(self,
                                     data: dict,
                                     name: str,
                                     address: str,
                                     guacd_host: str) -> List[ConnectionInstance]:
        attributes = data.get('attributes') or {}
        parameters = data.get('parameters') or {}
        sharings = data.get('sharingProfiles') or {}
        hardset_hostname = parameters.get('hostname')
        resolved_hostname = str(hardset_hostname).strip() if _is_ip_address(hardset_hostname) else address
        param_copy = {
            **parameters,
            'hostname': resolved_hostname
        }
        attr_copy = {
            **attributes,
            'guacd-hostname': guacd_host
        }
        instance = ConnectionInstance(self.gconn,
                                      data.get('protocol', 'ssh'),
                                      data.get('name', name),
                                      data.get('parent', 'ROOT'),
                                      param_copy,
                                      attr_copy,
                                      debug=self.debug)
        msg_format.info_msg(instance,
                            self.endpoint,
                            self.debug)
        instances = [instance]
        if sharings:
            if isinstance(sharings, dict):
                sharings = [sharings]
            instances.extend(
                self._create_sharing_profiles(sharings, name)
            )
        return instances

    def _get_guacd_ip(self,
                      guacd_host: str,
                      addresses: dict) -> str:

        if guacd_host:
            if _is_ip_address(guacd_host):
                return str(guacd_host).strip()
            return next(
                (
                    addr
                    for name, addr in addresses.items()
                    if re.search(guacd_host, name)
                ), guacd_host
            )
        msg_format.warning_msg(f"Guacd host '{guacd_host}' not found in {addresses}.",
                               self.endpoint)
        return ''

    def _create_sharing_profiles(self,
                                 sharings: List[dict],
                                 name: str) -> List[SharingProfile]:
        sharing_profiles = []
        for sharing in sharings:
            profile = SharingProfile(self.gconn,
                                     sharing.get('name', f"{name}.share"),
                                     name,
                                     sharing.get('parameters'),
                                     debug=self.debug)
            msg_format.info_msg(profile,
                                self.endpoint,
                                self.debug)
            sharing_profiles.append(profile)

        return sharing_profiles
