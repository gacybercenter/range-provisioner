"""
User Classes
"""

import re
from time import sleep
from secrets import choice
from string import ascii_letters, digits
from typing import List, Dict, Set, Tuple, Any
from objects.connections import ConnectionGroup, ConnectionInstance, SharingProfile, Connection
from utils import guacamole, msg_format, parse


def _fetch_user_permissions(gconn: Any, username: str) -> dict:
    """Fetch existing Guacamole permissions for ``username``, returning ``{}`` if unavailable."""
    try:
        raw_perms = gconn.detail_user_permissions(username)
    except Exception as exc:
        if getattr(exc, 'status_code', None) in (403, 404):
            return {}
        raise
    if isinstance(raw_perms, dict):
        return parse.clean_dict(raw_perms)
    return {}


class User:
    """
    User

    Args:
        gconn: Connection object
        username: Name of the user
        password: Password of the user
        attributes: Attributes of the user
        permissions: Permissions of the user
    """

    def __init__(self,
                 gconn: guacamole.session,
                 username: str,
                 password: str | None = None,
                 attributes: dict | None = None,
                 permissions: dict | None = None,
                 debug: bool = False):

        self.gconn = gconn
        self.username = username
        self.password = password if password else self._generate_password(16)
        self.attributes = self._clean_empty_values(attributes)
        self.permissions = self._flatten_permissions(
            self._clean_empty_values(permissions)
        )
        self.permissions['userPermissions'] = [username]
        self.debug = debug
        self.endpoint = "Guacamole"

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

    @staticmethod
    def _generate_password(length: int = 16) -> str:
        """
        Generate a random password consisting of 16 characters.

        Returns:
            str: The generated password.
        """
        alphabet = ascii_letters + digits
        return ''.join(
            choice(alphabet) for _ in range(length)
        )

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

    @staticmethod
    def _flatten_permissions(permissions: dict) -> dict:
        """
        Flattens permissions to a single level.
        """
        if not isinstance(permissions, dict):
            return {}

        flattened_permissions = {}

        for category, permission in permissions.items():
            flattened_permissions[category] = sorted([
                perm
                for perm in permission
                if perm
            ])

        return flattened_permissions

    def create(self,
               delay: float = 0):
        """
        Creates a user and assigns permissions.

        If user creation is denied with HTTP 403 (e.g. read-only/LDAP directory
        or missing CREATE_USER permission), falls back to mapping permissions
        onto the existing user.
        """
        try:
            result = self.gconn.create_user(self.username,
                                            self.password,
                                            self.attributes)
            msg_format.info_msg(result,
                                self.endpoint,
                                self.debug)
            sleep(delay)
            self.manage_permissions(delay=delay)
            msg_format.general_msg(f"Created {self.username}",
                                   self.endpoint)
            sleep(delay)
            return result
        except Exception as exc:
            if getattr(exc, 'status_code', None) != 403:
                raise
            msg_format.warning_msg(
                f"Cannot create Guacamole user '{self.username}' (HTTP 403 permission denied); "
                "mapping permissions to existing user instead.",
                self.endpoint,
            )
            self.password = '*'
            old_perms = _fetch_user_permissions(self.gconn, self.username)
            self.manage_permissions(old_perms, delay=delay, additive_only=True)
            msg_format.general_msg(f"Mapped permissions for {self.username}",
                                   self.endpoint)
            sleep(delay)
            return None

    def delete(self,
               delay: float = 0):
        """
        Deletes a user
        """

        result = self.gconn.delete_user(self.username)
        msg_format.info_msg(result,
                            self.endpoint,
                            self.debug)
        msg_format.general_msg(f"Deleted {self.username}",
                               self.endpoint)
        sleep(delay)

        return result

    def update(self,
               old_perms: dict | None = None,
               delay: float = 0):
        """
        Updates a user and synchronizes permissions.
        """

        old_perms = old_perms if old_perms else {}
        try:
            result = self.gconn.update_user(self.username,
                                            self.attributes)
            if result:
                msg_format.error_msg(result,
                                     self.endpoint)
            sleep(delay)
        except Exception as exc:
            if getattr(exc, 'status_code', None) != 403:
                raise
            result = None
            msg_format.warning_msg(
                f"Cannot update Guacamole user '{self.username}' (HTTP 403 permission denied); "
                "updating permissions only.",
                self.endpoint,
            )
        self.manage_permissions(old_perms,
                                delay=delay)
        msg_format.general_msg(f"Updated {self.username}",
                               self.endpoint)
        sleep(delay)

        return result

    def detail(self,
               delay: float = 0):
        """
        Returns user details
        """
        result = self.gconn.detail_user_permissions(self.username)
        sleep(delay)

        return result

    def manage_permissions(self,
                           old_perms: dict | None = None,
                           delay: float = 0,
                           additive_only: bool = False):
        """
        Sets permissions
        """
        if old_perms:
            perms_to_add, perms_to_remove = self._resolve_permissions(
                old_perms,
                self.permissions
            )
            if additive_only:
                perms_to_remove = {}
        else:
            perms_to_add = self.permissions
            perms_to_remove = {}

        self._update_category_permissions(perms_to_add,
                                          perms_to_remove,
                                          delay=delay)

    def _resolve_permissions(self,
                             old_perms: dict,
                             new_perms: dict) -> dict:
        """
        Find the difference between two sets of permissions.

        Args:
            old_perms (dict): The old set of permissions.
            new_perms (dict): The new set of permissions.

        Returns:
            dict: Permissions that need to be removed and added.
        """
        perms_changes = {'add': {}, 'remove': {}}
        categories = set(old_perms) | set(new_perms)
        for category in categories:
            if category == 'userPermissions':
                continue
            new_perm_set = set(new_perms.get(category, []))
            old_perm_set = set(old_perms.get(category, []))
            perms_changes['add'][category] = list(new_perm_set - old_perm_set)
            perms_changes['remove'][category] = list(
                old_perm_set - new_perm_set)

        return perms_changes['add'], perms_changes['remove']

    def _update_category_permissions(self,
                                     perms_to_add: dict,
                                     perms_to_remove: dict,
                                     delay: float = 0):
        """
        Updates user permissions
        
        Args:
            perms_to_add (dict): Permissions to add.
            perms_to_remove (dict): Permissions to remove.
            delay (float, optional): Delay between requests. Defaults to 0.
        """
        connection_types = {
            'connectionPermissions': 'connection',
            'connectionGroupPermissions': 'group',
            'sharingProfilePermissions': 'sharing profile',
            'userGroupPermissions': 'user group',
            'systemPermissions': 'system',
        }
        for category, connection_type in connection_types.items():
            operations = {
                'add': perms_to_add.get(category, []),
                'remove': perms_to_remove.get(category, [])
            }
            for operation, permission in operations.items():
                if not permission:
                    continue

                action_verb = "Adding" if operation == "add" else "Removing"
                msg_format.general_msg(
                    f"{action_verb} {connection_type} permissions {permission} for user '{self.username}'...",
                    self.endpoint,
                )

                if connection_type in ['group', 'connection', 'sharing profile']:
                    result = self.gconn.update_connection_permissions(self.username,
                                                                      permission,
                                                                      operation,
                                                                      connection_type)
                elif connection_type == 'user group':
                    result = self.gconn.update_user_group(self.username,
                                                          permission,
                                                          operation)
                elif connection_type == 'system':
                    result = self.gconn.update_user_permissions(self.username,
                                                                permission,
                                                                operation)
                sleep(delay)
                if result:
                    msg_format.info_msg(result,
                                        self.endpoint,
                                        self.debug)


class CurrentUsers():
    """
    Current user object
    """

    def __init__(self,
                 gconn: guacamole.session,
                 organization: str = '',
                 debug: bool = False) -> None:

        self.gconn = gconn
        self.organization = organization
        self.debug = debug
        self.endpoint = "Guacamole"
        self.all_users_by_username: Dict[str, dict] = {}
        self.external_usernames: Set[str] = set()

        msg_format.general_msg("Getting current users...",
                               self.endpoint)
        self.users = [
            self._create_user(user_data)
            for user_data in self._get_user_data()
        ]
        msg_format.info_msg(self.users,
                            self.endpoint,
                            self.debug)

    def _get_user_data(self) -> List[dict]:
        users_data = self.gconn.list_users() or {}
        if isinstance(users_data, dict):
            for uname, udata in users_data.items():
                if isinstance(udata, dict):
                    key = udata.get('username') or uname
                    self.all_users_by_username[key] = udata

        available_sources = getattr(self.gconn, 'available_data_sources', None)
        primary_source = getattr(self.gconn, 'data_source', None)
        if isinstance(available_sources, (list, tuple)):
            for ds in available_sources:
                if not ds or ds == primary_source:
                    continue
                try:
                    ds_users = self.gconn.list_users(data_source=ds) or {}
                except Exception as exc:
                    msg_format.info_msg(
                        f"Could not list users from data source '{ds}': {exc}",
                        self.endpoint,
                        self.debug,
                    )
                    continue
                if isinstance(ds_users, dict):
                    for uname, udata in ds_users.items():
                        if isinstance(udata, dict):
                            key = udata.get('username') or uname
                            self.external_usernames.add(key)
                            self.all_users_by_username.setdefault(key, udata)

        if not isinstance(users_data, dict):
            return []
        if self.organization:
            return [
                user
                for user in users_data.values()
                if isinstance(user, dict)
                and (user.get('attributes') or {}).get('guac-organization') == self.organization
            ]
        return [user for user in users_data.values() if isinstance(user, dict)]

    def _create_user(self,
                     user_data: dict) -> User:
        user_data = dict(user_data)
        user_data['permissions'] = self.gconn.detail_user_permissions(
            user_data['username']
        )
        user_data = parse.clean_dict(user_data)
        user = User(self.gconn,
                    user_data['username'],
                    '*',
                    user_data.get('attributes'),
                    user_data.get('permissions'),
                    debug=self.debug)

        return user

    def delete(self,
               delay: float = 0) -> None:
        """
        Deletes the Guacamole users
        """

        msg_format.general_msg("Deleting users...",
                               self.endpoint)
        for user in self.users:
            user.delete(delay=delay)

        msg_format.success_msg("Deleted users.",
                               self.endpoint)

class NewUsers():
    """
    An object that holds connection groups, instances and sharing profiles
    """

    def __init__(self,
                 gconn: guacamole.session,
                 guac_data: dict,
                 organization: str = '',
                 connections: List[Connection] | None = None,
                 debug: bool = False) -> None:

        self.gconn = gconn
        self.guac_data = guac_data
        self.organization = organization
        self.users: List[User] = []
        self.defaults = guac_data.get('defaults', {})
        self.debug = debug
        self.endpoint = "Guacamole"
        current_users_obj = CurrentUsers(
            gconn, organization, debug=debug
        )
        self.current_users = current_users_obj.users
        self.all_users_by_username = getattr(current_users_obj, 'all_users_by_username', {})

        self.connection_groups: List[ConnectionGroup] = []
        self.connection_instances: List[ConnectionInstance] = []
        self.sharing_profiles: List[SharingProfile] = []
        for connection in connections:
            if isinstance(connection, ConnectionGroup):
                self.connection_groups.append(connection)
            elif isinstance(connection, ConnectionInstance):
                self.connection_instances.append(connection)
            elif isinstance(connection, SharingProfile):
                self.sharing_profiles.append(connection)

        self._create_users()
        self._update_passwords()

    def _sync_external_user_permissions(self,
                                        user: User,
                                        delay: float = 0) -> None:
        """Map permissions onto an existing non-org/LDAP user without modifying the user record."""
        old_perms = _fetch_user_permissions(self.gconn, user.username)
        user.manage_permissions(old_perms, delay=delay, additive_only=True)

    def create(self,
               delay: float = 0) -> None:
        """
        Creates the Guacamole users and syncs permissions for existing users.
        """

        msg_format.general_msg("Creating users...",
                               self.endpoint)
        current_users_by_username = {
            user.username: user for user in self.current_users
        }
        for user in self.users:
            if user.password != '*':
                user.create(delay=delay)
            else:
                old_user = current_users_by_username.get(user.username)
                if old_user:
                    if old_user != user:
                        user.manage_permissions(old_user.permissions, delay=delay)
                else:
                    self._sync_external_user_permissions(user, delay=delay)

        msg_format.success_msg("Created users.",
                               self.endpoint)

    def delete(self,
               delay: float = 0) -> None:
        """
        Deletes the Guacamole users
        """

        msg_format.general_msg("Deleting users...",
                               self.endpoint)
        for user in self.current_users:
            if user.password == '*':
                user.delete(delay=delay)

        msg_format.success_msg("Deleted users.",
                               self.endpoint)

    def update(self,
               delay: float = 0) -> None:
        """
        Updates the Guacamole users
        """

        msg_format.general_msg("Updating users...",
                               self.endpoint)
        current_users_by_username = {
            user.username: user for user in self.current_users}
        known_external = (
            set(self.all_users_by_username.keys())
            if isinstance(self.all_users_by_username, dict)
            else set()
        )
        for user in self.users:
            old_user = current_users_by_username.get(user.username)
            if old_user and old_user in self.current_users:
                self.current_users.remove(old_user)
                if old_user == user:
                    msg_format.general_msg(f"No changes needed for {type(user).__name__} '{user.username}'",
                                           self.endpoint)
                    continue
                user.update(old_user.permissions,
                            delay=delay)
            elif user.username in known_external:
                self._sync_external_user_permissions(user, delay=delay)
            else:
                user.create(delay=delay)
        for user in self.current_users:
            if user not in self.users:
                user.delete(delay=delay)

        msg_format.success_msg("Updated users.",
                               self.endpoint)

    def _create_users(self) -> None:
        """
        Creates the Guacamole users and assigns them permissions
        """

        if not self.guac_data.get('users'):
            msg_format.general_msg("No users specified.",
                                   self.endpoint)
            return

        msg_format.general_msg("Generating new users.",
                               self.endpoint)
        defaults = self.defaults.get('users') or {}
        for name, data in self.guac_data['users'].items():
            new_data = parse.recursive_update(defaults, data)

            permissions = new_data.get('permissions') or {}
            attributes = new_data.get('attributes') or {}
            attributes['guac-organization'] = self.organization

            conn_perms = permissions.get('connectionPermissions') or []
            explicit_group_perms = permissions.get('connectionGroupPermissions') or []
            groups, conns, sharings = self._resolve_connections(conn_perms)
            if explicit_group_perms:
                group_set = set(groups)
                for g_pat in explicit_group_perms:
                    pat = re.compile(g_pat)
                    for cg in self.connection_groups:
                        if pat.search(cg.name):
                            group_set.add(cg)
                groups = list(group_set)
            permissions['connectionGroupPermissions'] = groups
            permissions['connectionPermissions'] = conns
            permissions['sharingProfilePermissions'] = sharings
            self.users.append(
                User(self.gconn,
                     new_data.get('username', name),
                     new_data.get('password'),
                     attributes,
                     permissions,
                     debug=self.debug)
            )

        msg_format.info_msg(self.users,
                            self.endpoint,
                            self.debug)

    def _resolve_connections(self,
                             names: List[str]) -> Tuple[List['ConnectionInstance'], List['ConnectionInstance'], List['SharingProfile']]:
        """
        Recursively search for connections based on a list of names
        and return all parent groups in the hierarchy.

        Parameters:
        - names (list): The names of the connections to resolve.

        Returns:
        - list: A list of all parent group ids in the hierarchy.
        - list: A list of all connection ids in the hierarchy.
        - list: A list of all sharing profile ids in the hierarchy.
        """

        groups: Set[ConnectionGroup] = set()
        connections: Set[ConnectionInstance] = set()
        sharing_profiles: Set[SharingProfile] = set()
        patterns = [re.compile(pattern_str) for pattern_str in names]

        for connection in self.connection_instances:
            if any(pattern.search(connection.name) for pattern in patterns):
                connections.add(connection)

        for connection in connections:
            parent = connection.parent_identifier
            identifier = connection.identifier
            groups.update(self._resolve_groups(parent))
            sharing_profiles.update(self._resolve_sharing_profiles(identifier))

        group_ids = [group.identifier for group in groups]
        connection_ids = [connection.identifier for connection in connections]
        sharing_profile_ids = [
            sharing_profile.identifier for sharing_profile in sharing_profiles]

        return group_ids, connection_ids, sharing_profile_ids

    def _resolve_groups(self, parent_identifier: 'str') -> Set['ConnectionGroup']:
        """
        Recursively search for connection groups based on a parent identifier
        and return all parent groups in the hierarchy.

        Parameters:
        - parent_identifier (str): The the parent group to resolve.

        Returns:
        - set: A set of all parent groups in the hierarchy.
        """

        if parent_identifier == 'ROOT':
            return set()

        groups = set()
        for connection in self.connection_groups:
            if connection.identifier == parent_identifier:
                groups.add(connection)
                groups.update(self._resolve_groups(
                    connection.parent_identifier))

        return groups

    def _resolve_sharing_profiles(self, identifier: 'str') -> Set['SharingProfile']:
        """
        Recursively search for sharing profiles based on a parent
        and return all sharing profiles in the hierarchy.

        Parameters:
        - identifier (str): The the connection to resolve.

        Returns:
        - set: A set of all sharing profiles in the hierarchy.
        """

        sharing_profiles = set()
        for sharing_profile in self.sharing_profiles:
            if sharing_profile.parent_identifier == identifier:
                sharing_profiles.add(sharing_profile)

        return sharing_profiles

    def _update_passwords(self) -> None:
        known_usernames = {old_user.username for old_user in self.current_users}
        if isinstance(self.all_users_by_username, dict):
            known_usernames.update(self.all_users_by_username.keys())
        for new_user in self.users:
            if new_user.username in known_usernames:
                new_user.password = '*'
