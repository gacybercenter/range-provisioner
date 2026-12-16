"""
Heat Classes
"""
from time import sleep
from openstack.connection import Connection
from utils import msg_format


class HeatStack:
    """
    Stack Object for Heat

    Args:
        self.conn (self.connection): OpenStack self.connection
        name (str): Name of the stack
        template_file (str): Template file for the stack
        parameters (dict): Parameters for the stack
        debug (bool): Debug mode
    """

    def __init__(self,
                 conn: Connection,
                 name: str,
                 template_file: str | None = None,
                 parameters: dict | None = None,
                 debug: bool = False,
                 environment_files: list[str] | None = None,
                 rollback: bool = False,
                 timeout: float | None = None):

        self.conn = conn
        self.name = name
        self.template_file = template_file
        self.parameters = parameters
        self.debug = debug
        self.environment_files = environment_files
        self.rollback = rollback
        self.timeout = timeout
        self.endpoint = 'Heat'
        self.stack = None

        self._search()

    def __hash__(self):
        """
        Hash function for the HeatStack object
        """
        return hash(
            tuple(sorted(vars(self)))
        )

    def __eq__(self, other):
        """
        Equality function for the HeatStack object
        """
        if not isinstance(other, self.__class__):
            return False

        return vars(self) == vars(other)

    def __str__(self):
        """
        String function for the HeatStack object
        """
        class_name = type(self).__name__
        output = f'{class_name}(\n'
        for key, value in self.__dict__.items():
            output += f'{key}: {value}\n'
        output += ')'
        return output

    def __repr__(self):
        """
        Representation function for the HeatStack object
        """
        return self.__str__()

    def create(self, delay: float = 0):
        """
        Creates the heat stack if it doesn't exist
        """

        if not self.template_file:
            msg_format.error_msg(f"Can't create stack. No template file specified.",
                                 self.endpoint)
            return None

        if self.stack:
            msg_format.warning_msg(f"Can't create stack. '{self.name}' already exists.",
                                   self.endpoint)
            return None

        msg_format.general_msg(f"Creating stack '{self.name}'...",
                               self.endpoint)
        create_kwargs: dict = {
            "name": self.name,
            "template_file": self.template_file,
            "wait": True,
            "rollback": self.rollback,
        }
        if self.environment_files:
            create_kwargs["environment_files"] = self.environment_files
        if self.timeout is not None:
            create_kwargs["timeout_mins"] = max(1, int(self.timeout // 60) or 1)

        if self.parameters is None:
            response = self.conn.create_stack(**create_kwargs)
        else:
            if 'name' in self.parameters.keys():
                self.name = self.parameters['name']
                create_kwargs["name"] = self.name

            response = self.conn.create_stack(
                **create_kwargs,
                **self.parameters,
            )
        sleep(delay)

        self.stack = response
        msg_format.success_msg(f"Created stack '{self.name}'",
                               self.endpoint)
        msg_format.info_msg(response,
                            self.endpoint,
                            self.debug)

        return response

    def delete(self, delay: float = 0):
        """
        Deletes the heat stack if it exists
        """

        if not self.stack:
            msg_format.warning_msg(f"Stack '{self.name}' doesn't exist.",
                                   self.endpoint)
            return None

        msg_format.general_msg(f"Deleting stack '{self.name}'...",
                               self.endpoint)

        stack_id = self.stack.get('id') if isinstance(self.stack, dict) else getattr(self.stack, 'id', None)
        target = stack_id if isinstance(stack_id, str) and stack_id else self.name
        response = self.conn.delete_stack(name_or_id=target,
                                          wait=True)
        if response is False and hasattr(self.conn, 'orchestration') and hasattr(self.conn.orchestration, 'delete_stack'):
            self.conn.orchestration.delete_stack(self.stack, ignore_missing=False)
            response = True
        sleep(delay)

        self.stack = None
        msg_format.success_msg(f"Deleted stack '{self.name}'",
                               self.endpoint)

        return response

    def update(self, delay: float = 0):
        """
        Updates the heat stack if it exists
        """

        if not self.template_file:
            msg_format.error_msg(f"Can't update stack. No template file specified.",
                                 self.endpoint)
            return None

        if not self.stack:
            msg_format.error_msg(f"Can't update stack '{self.name}' because it doesn't exist.",
                                 self.endpoint)
            return None

        msg_format.general_msg(f"Updating stack '{self.name}'...",
                               self.endpoint)
        update_kwargs: dict = {
            "name_or_id": self.name,
            "template_file": self.template_file,
            "wait": True,
            "rollback": self.rollback,
        }
        if self.environment_files:
            update_kwargs["environment_files"] = self.environment_files
        if self.timeout is not None:
            update_kwargs["timeout_mins"] = max(1, int(self.timeout // 60) or 1)

        if self.parameters is None:
            response = self.conn.update_stack(**update_kwargs)
        else:
            if 'name' in self.parameters.keys():
                self.name = self.parameters['name']
                update_kwargs["name_or_id"] = self.name

            response = self.conn.update_stack(
                **update_kwargs,
                **self.parameters,
            )
        sleep(delay)

        self.stack = response
        msg_format.success_msg(f"Updated stack '{self.name}'",
                               self.endpoint)
        msg_format.info_msg(response,
                            self.endpoint,
                            self.debug)

        return response

    def rollback_stack(self, delay: float = 0):
        """
        Rolls back an existing Heat stack to its previous state.
        """
        if not self.stack:
            msg_format.warning_msg(f"Stack '{self.name}' doesn't exist for rollback.",
                                   self.endpoint)
            return None

        msg_format.general_msg(f"Rolling back stack '{self.name}'...",
                               self.endpoint)
        response = self.conn.orchestration.rollback_stack(self.stack)
        sleep(delay)

        self.stack = response
        msg_format.success_msg(f"Rolled back stack '{self.name}'",
                               self.endpoint)
        msg_format.info_msg(response,
                            self.endpoint,
                            self.debug)
        return response

    def get_ip_addresses(self, delay: float = 0):
        """
        Returns the IP addresses of the server instances in the stack
        """

        ip_addresses = {}
        if not self.stack:
            msg_format.error_msg(f"Can't get stack IPs. '{self.name}'. doesn't exist.",
                                 self.endpoint)
            return ip_addresses

        msg_format.general_msg(f"Getting instance IPs from stack '{self.name}'...",
                               self.endpoint)

        instances = self.get_stack_instances(delay=delay)
        for instance in instances:
            server = self.conn.get_server(
                name_or_id=instance['physical_resource_id']
            )
            sleep(delay)
            hostname = server['public_v4'] if server['public_v4'] else server['private_v4']
            ip_addresses[server['name']] = hostname
            msg_format.general_msg(f"Found IP address '{hostname}' for instance '{server['name']}'",
                                   self.endpoint)
            msg_format.info_msg(server,
                                self.endpoint,
                                self.debug)

        msg_format.success_msg(f"Found all IPs in stack '{self.name}'",
                               self.endpoint)
        msg_format.info_msg(ip_addresses,
                            self.endpoint,
                            self.debug)

        return ip_addresses

    def get_stack_instances(self, delay: float = 0):
        """
        Returns the server instances in the stack
        """


        instances = []
        if not self.stack:
            msg_format.error_msg(f"Can't get stack instances. '{self.name}'. doesn't exist.",
                                 self.endpoint)
            return instances

        msg_format.general_msg(f"Getting stack instances in '{self.name}'...",
                               self.endpoint)

        resources = self.conn.orchestration.resources(self.name)
        sleep(delay)
        for resource in resources:
            if resource.resource_type == 'OS::Nova::Server':
                instances.append(resource)
                msg_format.general_msg(f"Found instance '{resource['logical_resource_id']}'",
                                       self.endpoint)
                msg_format.info_msg(resource,
                                    self.endpoint,
                                    self.debug)
            elif resource.resource_type == 'OS::Heat::ResourceGroup':
                children = self.conn.orchestration.resources(resource.physical_resource_id)
                sleep(delay)
                for child in children:
                    if child.resource_type == 'OS::Nova::Server':
                        instances.append(child)
                        msg_format.general_msg(f"Found resource group instance '{resource['logical_resource_id']}'",
                                               self.endpoint)
                        msg_format.info_msg(resource,
                                            self.endpoint,
                                            self.debug)

        msg_format.general_msg(f"Found {len(instances)} stack instances in '{self.name}'",
                               self.endpoint)
        msg_format.info_msg(instances,
                            self.endpoint,
                            self.debug)

        return instances

    def _search(self, delay: float = 0):
        """
        Search for the heat stack in OpenStack
        """

        msg_format.general_msg(f"Searching for stack '{self.name}'...",
                               self.endpoint)
        result = None
        try:
            try:
                result = self.conn.get_stack(name_or_id=self.name, resolve_outputs=False)
            except TypeError:
                result = self.conn.get_stack(name_or_id=self.name)
        except Exception as exc:
            msg_format.warning_msg(
                f"Direct stack lookup for '{self.name}' failed ({exc}); falling back to stack list...",
                self.endpoint,
            )

        if not result and hasattr(self.conn, 'orchestration') and hasattr(self.conn.orchestration, 'stacks'):
            try:
                for stack in self.conn.orchestration.stacks(name=self.name) or []:
                    stack_name = stack.get('name') if isinstance(stack, dict) else getattr(stack, 'name', None)
                    stack_status = stack.get('status') if isinstance(stack, dict) else getattr(stack, 'status', None)
                    if stack_name == self.name and stack_status != 'DELETE_COMPLETE':
                        result = stack
                        break
            except Exception as exc:
                msg_format.info_msg(
                    f"Stack list lookup for '{self.name}' failed: {exc}",
                    self.endpoint,
                    self.debug,
                )

        sleep(delay)
        if result:
            msg_format.general_msg(f"Found stack '{self.name}'",
                                   self.endpoint)
            msg_format.info_msg(result,
                                self.endpoint,
                                self.debug)
            self.stack = result
            return True

        msg_format.general_msg(f"Didn't find stack '{self.name}'",
                               self.endpoint)
        self.stack = None
        return False
