"""
OpenStack and Guacamole connections
"""

import logging
import os
from utils.guacamole import session
from openstack import connect, enable_logging
from utils.msg_format import error_msg, info_msg, success_msg, general_msg


_OS_AUTH_ENV_MAP = {
    "OS_AUTH_URL": "auth_url",
    "OS_PROJECT_ID": "project_id",
    "OS_PROJECT_NAME": "project_name",
    "OS_PROJECT_DOMAIN_ID": "project_domain_id",
    "OS_PROJECT_DOMAIN_NAME": "project_domain_name",
    "OS_DOMAIN_ID": "domain_id",
    "OS_DOMAIN_NAME": "domain_name",
}

_TOKEN_AUTH_ALLOWED_KEYS = frozenset({
    "auth_url",
    "token",
    "unscoped",
    "trust_id",
    "system_scope",
    "domain_id",
    "domain_name",
    "project_id",
    "project_name",
    "project_domain_id",
    "project_domain_name",
    "reauthenticate",
    "include_catalog",
})

_OS_CLOUD_ENV_MAP = {
    "OS_REGION_NAME": "region_name",
    "OS_IDENTITY_API_VERSION": "identity_api_version",
    "OS_INTERFACE": "interface",
    "OS_CACERT": "cacert",
}


def should_use_os_token(openstack_clouds: dict | None = None) -> bool:
    """
    Return True when ``OS_TOKEN`` should be used for the given cloud config.

    If ``openstack_clouds`` explicitly configures a non-token ``auth_type`` or
    supplies password / application-credential credentials, ``OS_TOKEN`` is
    ignored so clouds.yaml authentication is used instead.
    """
    if not os.environ.get("OS_TOKEN"):
        return False

    cfg = openstack_clouds or {}
    auth = cfg.get("auth") or {}
    auth_type = str(cfg.get("auth_type") or "").strip().lower()

    if auth_type:
        return auth_type in ("token", "v3token", "v2token")

    has_password_auth = bool((auth.get("username") or auth.get("user_id")) and auth.get("password"))
    has_app_cred_auth = bool(
        (auth.get("application_credential_id") or auth.get("application_credential_name"))
        and auth.get("application_credential_secret")
    )
    if has_password_auth or has_app_cred_auth:
        return False

    return True


def build_openstack_token_kwargs(openstack_clouds: dict | None = None) -> dict:
    """
    Build keyword arguments for ``openstack.connect`` using ``OS_TOKEN``.

    Preserves token-compatible settings (such as ``auth_url``, ``project_name``,
    and ``region_name``) from ``openstack_clouds`` while filtering out
    unsupported auth keys (like ``username``, ``password``, ``user_domain_name``,
    and application credential fields) so ``keystoneauth1`` ``Token.__init__``
    never receives unexpected keyword arguments.
    Environment variables (``OS_*``) take precedence when set.
    """
    clouds_cfg = openstack_clouds or {}
    auth_cfg = {
        k: v for k, v in (clouds_cfg.get("auth") or {}).items()
        if k in _TOKEN_AUTH_ALLOWED_KEYS
    }
    auth_cfg["token"] = os.environ["OS_TOKEN"]

    for env_var, key in _OS_AUTH_ENV_MAP.items():
        val = os.environ.get(env_var)
        if val and key in _TOKEN_AUTH_ALLOWED_KEYS:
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
    connect_kwargs["load_envvars"] = False
    connect_kwargs["load_yaml_config"] = False
    return connect_kwargs


def openstack_connection(cloud: str,
                         openstack_clouds: dict | None = None,
                         debug: bool = False,
                         timeout: float | None = None):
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

    if should_use_os_token(openstack_clouds):
        conn_kwargs = build_openstack_token_kwargs(openstack_clouds)
        if timeout is not None:
            conn_kwargs["api_timeout"] = timeout
        openstack_connect = connect(**conn_kwargs)
    else:
        if timeout is not None:
            openstack_connect = connect(cloud=cloud, api_timeout=timeout)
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


def has_guacamole_env_config() -> bool:
    """Return True when required Guacamole connection env vars are set."""
    return bool(
        os.environ.get("GUAC_HOST")
        and os.environ.get("GUAC_USERNAME")
        and os.environ.get("GUAC_PASSWORD")
    )


def _parse_verify_env(value: str) -> bool | str:
    """Parse ``GUAC_VERIFY`` env var into a bool or CA bundle path."""
    lowered = value.strip().lower()
    if lowered in ("true", "1", "yes"):
        return True
    if lowered in ("false", "0", "no"):
        return False
    return value


def build_guacamole_config(guacamole_clouds: dict | None = None) -> dict:
    """Merge ``guacamole_clouds`` dict with ``GUAC_*`` environment overrides."""
    cfg = dict(guacamole_clouds or {})
    if os.environ.get("GUAC_HOST"):
        cfg["host"] = os.environ["GUAC_HOST"]
    if os.environ.get("GUAC_DATA_SOURCE"):
        cfg["data_source"] = os.environ["GUAC_DATA_SOURCE"]
    elif "data_source" not in cfg:
        cfg["data_source"] = "mysql"
    if os.environ.get("GUAC_USERNAME"):
        cfg["username"] = os.environ["GUAC_USERNAME"]
    if os.environ.get("GUAC_PASSWORD"):
        cfg["password"] = os.environ["GUAC_PASSWORD"]
    if os.environ.get("GUAC_TIMEOUT"):
        cfg["timeout"] = float(os.environ["GUAC_TIMEOUT"])
    if os.environ.get("GUAC_VERIFY"):
        cfg["verify"] = _parse_verify_env(os.environ["GUAC_VERIFY"])
    if os.environ.get("GUAC_MAX_RETRIES"):
        cfg["max_retries"] = int(os.environ["GUAC_MAX_RETRIES"])
    return cfg


def guacamole_connection(cloud: str,
                         guacamole_clouds: dict | None = None,
                         debug: bool = False,
                         timeout: float | None = None):
    """
    A function to establish a connection with the Guacamole service.

    Args:
        cloud (str): The name of the Guacamole cloud to connect to.
        guacamole_clouds (dict): A dictionary containing the information needed
        to connect to the Guacamole service.
        debug (bool): A flag indicating whether debug logging should be enabled.
        timeout (float, optional): Request timeout in seconds.

    Returns:
        object: The connection object if successful, otherwise None.
    """
    # Enable debug logging if specified within the globals file

    endpoint = 'Connections'
    cfg = build_guacamole_config(guacamole_clouds)

    session_kwargs = {}
    effective_timeout = timeout if timeout is not None else cfg.get("timeout")
    if effective_timeout is not None:
        session_kwargs["timeout"] = effective_timeout
    if "verify" in cfg:
        session_kwargs["verify"] = cfg["verify"]
    if "max_retries" in cfg:
        session_kwargs["max_retries"] = cfg["max_retries"]

    # Connect to Guacamole
    general_msg(f"Connecting to Guacamole cloud '{cloud}'...",
                endpoint)
    guacamole_connect = session(cfg['host'],
                                cfg['data_source'],
                                cfg['username'],
                                cfg['password'],
                                **session_kwargs)
    if guacamole_connect:
        info_msg(f"Endpoint: {cfg['host']}",
                 endpoint,
                 debug)
        success_msg("Connected to Guacamole",
                    endpoint)
    else:
        error_msg("Could not connect to Guacamole",
                  endpoint)

    return guacamole_connect
