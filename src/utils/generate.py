"""
Handles the logic for generating Heat and Guacamole data
"""
from utils import msg_format


def generate_names(ranges: int,
                   prefix: str) -> list:
    """
    Generate a list of names with a prefix and a range of numbers

    Args:
        ranges (int): The number of names to generate.
        prefix (str): The prefix for the names.

    Returns:
        list: The generated names
    """

    if ranges == 1:
        return [prefix]

    return [f"{prefix}.{i+1}" for i in range(ranges)]


def set_provisioning_flags(global_create: bool | None,
                           local_create: bool,
                           local_update: bool = False,
                           endpoint: str = '',
                           debug: bool = False) -> bool:
    """
    Sets provisioning and update flags based on global and local settings.

    If global_create is True, it sets the provision to global_create and update to local_update.
    If global_create is False, it checks the local_create and local_update, and raises an error
    if local_create is False and local_update is True.
    Logs the provisioning and update status if debug is True.

    Args:
        global_create (bool): The global flag indicating if provisioning should occur.
        local_create (bool): The local flag indicating if provisioning should occur.
        local_update (bool, optional): The local flag indicating if an update should occur. Defaults to False.
        endpoint (str, optional): The endpoint name for logging purposes. Defaults to ''.
        debug (bool, optional): A flag determining whether debug information should be printed. Defaults to False.

    Returns:
        bool: True if the settings are valid, False otherwise with an error message logged.
    """

    # Set the create and update flags based on the provided arguments
    create = local_create if global_create is None else global_create
    update = local_update

    if create is None and update:
        raise Exception(
            f"Invalid provisioning and update flags: create={
                create}, update={update}"
        )

    # Log the provisioning and update status if debug is enabled
    msg_format.info_msg(f"The {endpoint} provision flag is set to '{create}'",
                        endpoint,
                        debug)
    msg_format.info_msg(f"The {endpoint} update flag is set to '{update}'",
                        endpoint,
                        debug)

    return create, update


def _iter_param_items(raw_params: list | dict | None):
    """Yield (key, value) pairs from a parameters list-of-dicts or dict."""
    if isinstance(raw_params, dict):
        yield from raw_params.items()
    elif isinstance(raw_params, list):
        for item in raw_params:
            if isinstance(item, dict):
                yield from item.items()


def update_heat_params(heat_globals: dict,
                       heat_params: dict,
                       endpoint: str = '',
                       debug: bool = False,
                       env_data: dict | None = None,
                       global_params: list | dict | None = None) -> dict:
    """
    Updates the heat parameters based on env.yaml, globals.parameters, and heat.parameters.
    Precedence: template defaults < env.yaml < globals.parameters < heat.parameters.
    """
    
    msg_format.general_msg(f"Updating heat parameters with global values.",
                           endpoint)
    
    if heat_params:
        heat_params = {
            key: value['default']
            for key, value in heat_params.items()
            if isinstance(value, dict) and 'default' in value
        }

    if env_data and isinstance(env_data, dict):
        for section in ('parameter_defaults', 'parameters'):
            section_vals = env_data.get(section)
            if isinstance(section_vals, dict):
                for key, value in section_vals.items():
                    if not heat_params or key in heat_params:
                        heat_params[key] = value
                        msg_format.info_msg(
                            f"Loaded env parameter '{key}' with value '{value}'.",
                            endpoint,
                            debug
                        )

    for source_label, raw_params in (('globals', global_params), ('heat', heat_globals.get('parameters'))):
        if not raw_params:
            continue
        if not heat_params:
            msg_format.warning_msg(
                f"No 'parameters' section found in Heat template; skipping {source_label} parameter overrides.",
                endpoint
            )
            continue
        for key, value in _iter_param_items(raw_params):
            if key not in heat_params:
                msg_format.warning_msg(
                    f"Parameter '{key}' was not found in Heat template; skipping.",
                    endpoint
                )
                continue
            heat_params[key] = value
            msg_format.info_msg(
                f"Updated parameter '{key}' with value '{value}' ({source_label}).",
                endpoint,
                debug
            )

    msg_format.success_msg(f"Updated heat parameters.",
                           endpoint)

    return heat_params
