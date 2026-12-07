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


def _build_search_paths(*paths: str | None) -> list[str]:
    """Build an ordered, deduplicated list of Jinja2 template search directories."""
    result: list[str] = []
    seen: set[str] = set()
    for p in paths:
        if not p:
            continue
        norm = os.path.abspath(p)
        if norm not in seen:
            seen.add(norm)
            result.append(p)
    return result


def resolve_template_path(file_name: str,
                          template_dir: str | None = None) -> tuple[str, str, str, list[str]]:
    """
    Resolve a template path against ``template_dir``, CWD, and ``template_dir``'s parent.

    Returns ``(yaml_file_path, effective_dir, effective_name, search_paths)`` so Jinja2
    ``{% include %}`` directives resolve whether written relative to ``template_dir``,
    the template's own directory, or the project root (e.g. ``templates/sub/file.yaml``).
    """
    parent_tpl_dir: str | None = None
    if template_dir:
        abs_tpl_dir = os.path.abspath(template_dir)
        candidate_parent = os.path.dirname(abs_tpl_dir)
        if os.path.normpath(template_dir) != '.' and candidate_parent != abs_tpl_dir:
            parent_tpl_dir = candidate_parent

    if os.path.isabs(file_name) and os.path.exists(file_name):
        yaml_file_path = file_name
        effective_dir = os.path.dirname(file_name) or '.'
        effective_name = os.path.basename(file_name)
    elif template_dir:
        candidate = os.path.join(template_dir, file_name)
        if os.path.exists(candidate):
            yaml_file_path = candidate
            effective_dir = template_dir
            effective_name = file_name
        elif parent_tpl_dir and os.path.exists(os.path.join(parent_tpl_dir, file_name)):
            yaml_file_path = os.path.join(parent_tpl_dir, file_name)
            effective_dir = os.path.dirname(yaml_file_path) or '.'
            effective_name = os.path.basename(yaml_file_path)
        elif os.path.exists(file_name):
            yaml_file_path = file_name
            effective_dir = os.path.dirname(file_name) or '.'
            effective_name = os.path.basename(file_name)
        else:
            yaml_file_path = candidate
            effective_dir = template_dir
            effective_name = file_name
    else:
        yaml_file_path = file_name
        effective_dir = '.'
        effective_name = file_name

    yaml_dir = os.path.dirname(yaml_file_path) or '.'
    search_paths = _build_search_paths(
        effective_dir,
        template_dir,
        yaml_dir,
        parent_tpl_dir,
        '.',
    )
    return yaml_file_path, effective_dir, effective_name, search_paths


def load_template(template_name: str,
                  template_dir: str = '.',
                  context: dict | None = None,
                  use_jinja: bool = True,
                  search_paths: list[str] | tuple[str, ...] | None = None) -> dict | None:
    """
    Load a template file and return a dictionary

    Args:
        template_name (str): The path to the template file.
        template_dir (str, optional): The directory containing the template files. Defaults to '.'.
        context (dict, optional): Optional Jinja2 template context variables.
        use_jinja (bool, optional): Whether to render the file as a Jinja2 template. Defaults to True.
        search_paths (list[str] | tuple[str, ...] | None, optional): Additional Jinja2 loader search paths.

    Returns:
        dict: A dictionary containing the template parameters.
    """

    try:
        if use_jinja:
            if search_paths is not None:
                loader_paths: str | list[str] = list(search_paths)
            else:
                abs_tpl_dir = os.path.abspath(template_dir)
                candidate_parent = os.path.dirname(abs_tpl_dir)
                parent_tpl_dir = (
                    candidate_parent
                    if os.path.normpath(template_dir) != '.' and candidate_parent != abs_tpl_dir
                    else None
                )
                if os.path.isabs(template_name):
                    tpl_subdir = os.path.dirname(template_name) or '.'
                    template_name = os.path.basename(template_name)
                else:
                    rel_subdir = os.path.dirname(template_name)
                    tpl_subdir = os.path.join(template_dir, rel_subdir) if rel_subdir else None
                loader_paths = _build_search_paths(
                    template_dir,
                    tpl_subdir,
                    parent_tpl_dir,
                    '.',
                )
            env = Environment(loader=FileSystemLoader(loader_paths))
            template = env.get_template(template_name)
            rendered = template.render(**(context or {}))
            if context:
                rendered = _substitute_placeholders(rendered, context)
            parameters = safe_load(rendered)
        else:
            file_path = template_name if os.path.isabs(template_name) else os.path.join(template_dir, template_name)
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

    yaml_file_path, effective_dir, effective_name, search_paths = resolve_template_path(
        file_name,
        template_dir,
    )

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
    yaml_dict = load_template(effective_name,
                              effective_dir,
                              context=context,
                              use_jinja=use_jinja,
                              search_paths=search_paths)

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
