"""
Loads a template file and returns a dictionary
"""
import os
from jinja2 import Environment, FileSystemLoader, TemplateSyntaxError
from yaml import safe_load
try:
    from src.utils import msg_format
except ImportError:
    from utils import msg_format


def _extract_params_dict(section: dict | None) -> dict:
    """Normalize a section's ``parameters`` (list of dicts or dict) into a flat dict."""
    if not isinstance(section, dict):
        return {}
    raw_params = section.get('parameters')
    if isinstance(raw_params, dict):
        return dict(raw_params)
    if isinstance(raw_params, list):
        merged: dict = {}
        for item in raw_params:
            if isinstance(item, dict):
                merged.update(item)
        return merged
    return {}


def build_guac_context(globals_dict: dict | None = None,
                       guacamole_globals: dict | None = None,
                       heat_globals: dict | None = None) -> dict:
    """
    Build a template rendering context from globals.yaml sections
    (globals, heat, and guacamole).
    Parameter precedence: globals.parameters < heat.parameters < guacamole.parameters.
    """
    g = globals_dict or {}
    guac = guacamole_globals or {}
    heat = heat_globals or {}

    org_name = guac.get('org_name') or g.get('organization')
    amount = g.get('amount') if g.get('amount') is not None else heat.get('amount')

    ctx: dict = {
        'globals': g,
        'guacamole': guac,
        'heat': heat,
        'organization': org_name,
        'org_name': org_name,
        'amount': amount,
    }

    ctx.update(_extract_params_dict(g))
    ctx.update(_extract_params_dict(heat))
    ctx.update(_extract_params_dict(guac))

    return ctx


def build_heat_context(globals_dict: dict | None = None,
                       heat_globals: dict | None = None,
                       env_data: dict | None = None) -> dict:
    """
    Build a Jinja2 rendering context for Heat templates from globals.yaml sections
    and optional Heat environment parameters.
    Parameter precedence: globals.parameters < env.parameters < heat.parameters.
    """
    g = globals_dict or {}
    heat = heat_globals or {}

    organization = g.get('organization')
    stack_name = heat.get('stack_name') or organization
    amount = g.get('amount') if g.get('amount') is not None else heat.get('amount', 1)

    ctx: dict = {
        'globals': g,
        'heat': heat,
        'organization': organization,
        'stack_name': stack_name,
        'amount': amount,
    }

    ctx.update(_extract_params_dict(g))
    if isinstance(env_data, dict) and isinstance(env_data.get('parameters'), dict):
        ctx.update(env_data['parameters'])
    ctx.update(_extract_params_dict(heat))

    return ctx


def _substitute_placeholders(text: str, context: dict) -> str:
    """Replace legacy __KEY__ placeholders (e.g. __ORGANIZATION_NAME__, __AMOUNT__, __USERNAME__) from context."""
    alias_map = {
        '__ORGANIZATION_NAME__': context.get('org_name') or context.get('organization'),
    }
    for key, val in context.items():
        if val is not None and not isinstance(val, (dict, list)):
            alias_map[f"__{str(key).upper()}__"] = val

    for placeholder, val in alias_map.items():
        if val is not None and placeholder in text:
            text = text.replace(placeholder, str(val))
    return text


def load_template(template_name: str,
                  template_dir: str = '.',
                  context: dict | None = None,
                  use_jinja: bool = True) -> dict | None:
    """
    Load a template file and return a dictionary

    Args:
        template_name (str): The path to the template file.
        template_dir (str, optional): The directory containing the template files. Defaults to '.'.
        context (dict, optional): Optional Jinja2 template context variables.
        use_jinja (bool, optional): Whether to render the file as a Jinja2 template. Defaults to True.

    Returns:
        dict: A dictionary containing the template parameters.
    """

    try:
        if use_jinja:
            env = Environment(loader=FileSystemLoader(template_dir))
            template = env.get_template(template_name)
            rendered = template.render(**(context or {}))
            if context:
                rendered = _substitute_placeholders(rendered, context)
            parameters = safe_load(rendered)
        else:
            file_path = os.path.join(template_dir, template_name)
            with open(file_path, 'r', encoding='utf-8') as f:
                parameters = safe_load(f.read())

    except TemplateSyntaxError as error:
        error_message = error.message
        raise ValueError(
            f"Template {template_name} has a syntax error: {error_message}")

    except Exception as error:
        raise error

    return parameters


def load_yaml_file(file_name: str,
                   template_dir: str | None = None,
                   debug: bool = False,
                   context: dict | None = None,
                   use_jinja: bool = True) -> dict | None:
    """
    Load a YAML file from the specified directory.

    Parameters:
        file_name (str): The name of the YAML file to load.
        debug (bool): Flag to indicate whether debug messages should be displayed.

    Returns:
        dict: A dictionary containing the loaded YAML file, or {} if an error occurred.
    """

    endpoint = 'Templates'

    if not file_name.split('.')[-1] in ['yaml', 'yml']:
        msg_format.general_msg(f"'{file_name}' is not a YAML file.",
                               endpoint)
        return {}

    if template_dir:
        candidate = os.path.join(template_dir, file_name)
        if not os.path.exists(candidate) and os.path.exists(file_name):
            template_dir = os.path.dirname(file_name) or '.'
            file_name = os.path.basename(file_name)
            yaml_file_path = os.path.join(template_dir, file_name)
        else:
            yaml_file_path = candidate
    else:
        template_dir = '.'
        yaml_file_path = file_name

    if not os.path.exists(yaml_file_path):
        msg_format.general_msg(f"Cannot find file '{yaml_file_path}'.",
                               endpoint)
        return {}

    if os.path.getsize(yaml_file_path) == 0:
        msg_format.general_msg(f"The file '{yaml_file_path}' is empty.",
                               endpoint)
        return {}

    msg_format.general_msg(f"Loading file '{yaml_file_path}'...",
                           endpoint)
    yaml_dict = load_template(file_name,
                              template_dir,
                              context=context,
                              use_jinja=use_jinja)

    if yaml_dict:
        msg_format.success_msg(f"'{yaml_file_path}' loaded.",
                               endpoint)
        msg_format.info_msg(yaml_dict,
                            endpoint,
                            debug)
    else:
        msg_format.error_msg(f"'{yaml_file_path}' not found.",
                             endpoint)

    return yaml_dict


def parse_yaml_string(yaml_string: str,
                      context: dict | None = None,
                      use_jinja: bool = True) -> dict:
    """
    Parse a YAML/Jinja string directly without touching disk.
    """
    try:
        if use_jinja:
            env = Environment()
            template = env.from_string(yaml_string)
            rendered = template.render(context or {})
            return safe_load(rendered) or {}
        return safe_load(yaml_string) or {}
    except Exception as error:
        raise ValueError(f"Error parsing YAML string: {error}")
