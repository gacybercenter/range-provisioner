"""
OpenStack and Guacamole connections
"""

import logging
import os
from guacamole import session
from openstack import connect, enable_logging
from utils.msg_format import error_msg, info_msg, success_msg, general_msg


_OS_AUTH_ENV_MAP = {
    "OS_AUTH_URL": "auth_url",
    "OS_PROJECT_ID": "project_id",
    "OS_PROJECT_NAME": "project_name",
    "OS_USER_DOMAIN_NAME": "user_domain_name",
    "OS_PROJECT_DOMAIN_NAME": "project_domain_name",
    "OS_DOMAIN_ID": "domain_id",
    "OS_DOMAIN_NAME": "domain_name",
}

_OS_CLOUD_ENV_MAP = {
    "OS_REGION_NAME": "region_name",
    "OS_IDENTITY_API_VERSION": "identity_api_version",
    "OS_INTERFACE": "interface",
    "OS_CACERT": "cacert",
}


def build_openstack_token_kwargs(openstack_clouds: dict | None = None) -> dict:
    """
    Build keyword arguments for ``openstack.connect`` using ``OS_TOKEN``.

    Preserves non-credential settings (such as ``auth_url``, ``project_name``,
    and ``region_name``) from ``openstack_clouds`` while stripping ``username``
    and ``password`` so they do not conflict with token authentication.
    Environment variables (``OS_*``) take precedence when set.
    """
    clouds_cfg = openstack_clouds or {}
    auth_cfg = {
        k: v for k, v in clouds_cfg.get("auth", {}).items()
        if k not in ("username", "password")
    }
    auth_cfg["token"] = os.environ["OS_TOKEN"]

    for env_var, key in _OS_AUTH_ENV_MAP.items():
        val = os.environ.get(env_var)
        if val:
            auth_cfg[key] = val

    connect_kwargs = {
        k: v for k, v in clouds_cfg.items()
        if k not in ("auth", "auth_type")
    }
    for env_var, key in _OS_CLOUD_ENV_MAP.items():
        val = os.environ.get(env_var)
        if val:
            connect_kwargs[key] = val

    connect_kwargs["auth_type"] = os.environ.get("OS_AUTH_TYPE", "token")
    connect_kwargs["auth"] = auth_cfg
    return connect_kwargs


def openstack_connection(cloud: str,
                         openstack_clouds: dict | None = None,
                         debug: bool = False):
    """
    A function to establish a connection to OpenStack.

    Args:
        cloud (str): The name of the OpenStack cloud to connect to.
        openstack_clouds (dict): A dictionary containing OpenStack cloud information.
        debug (bool): A flag to enable debug logging.

    Returns:
        object: The connection object if successful, otherwise None.
    """
    # Enable debug logging if specified within the globals file

    endpoint = 'Connections'

    enable_logging(debug, debug)
    if debug:
        logging.getLogger("openstack").setLevel(logging.INFO)
        logging.getLogger("keystoneauth").setLevel(logging.INFO)
    else:
        logging.getLogger("openstack").setLevel(logging.CRITICAL)
        logging.getLogger("keystoneauth").setLevel(logging.CRITICAL)

    # Connect to OpenStack
    general_msg(f"Connecting to OpenStack cloud '{cloud}'...",
                endpoint)

    if os.environ.get("OS_TOKEN"):
        openstack_connect = connect(**build_openstack_token_kwargs(openstack_clouds))
    else:
        openstack_connect = connect(cloud=cloud)

    if openstack_connect:
        auth_url = (
            (openstack_clouds or {}).get("auth", {}).get("auth_url")
            or os.environ.get("OS_AUTH_URL", "unknown")
        )
        info_msg(f"Endpoint: {auth_url}",
                 endpoint,
                 debug)
        success_msg("Connected to OpenStack",
                    endpoint)
    else:
        error_msg("Could not connect to OpenStack",
                  endpoint)

    return openstack_connect


def guacamole_connection(cloud: str,
                         guacamole_clouds: dict,
                         debug: bool = False):
    """
    A function to establish a connection with the Guacamole service.

    Args:
        cloud (str): The name of the Guacamole cloud to connect to.
        guacamole_clouds (dict): A dictionary containing the information needed
        to connect to the Guacamole service.
        debug (bool): A flag indicating whether debug logging should be enabled.

    Returns:
        object: The connection object if successful, otherwise None.
    """
    # Enable debug logging if specified within the globals file

    endpoint = 'Connections'

    # Connect to Guacamole
    general_msg(f"Connecting to Guacamole cloud '{cloud}'...",
                endpoint)
    guacamole_connect = session(guacamole_clouds['host'],
                                guacamole_clouds['data_source'],
                                guacamole_clouds['username'],
                                guacamole_clouds['password'])
    if guacamole_connect:
        info_msg(f"Endpoint: {guacamole_clouds['host']}",
                 endpoint,
                 debug)
        success_msg("Connected to Guacamole",
                    endpoint)
    else:
        error_msg("Could not connect to Guacamole",
                  endpoint)

    return guacamole_connect
