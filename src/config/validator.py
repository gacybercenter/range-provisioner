"""
Configuration validators and analyzers for Range Provisioner
"""
import os
import re
from typing import Dict, Any, List, Optional, Tuple, Union
import yaml
from jinja2 import Environment, TemplateSyntaxError

from .models import RangeConfig, GuacConfig


class ValidationResult:
    def __init__(self):
        self.is_valid: bool = True
        self.errors: List[str] = []
        self.warnings: List[str] = []
        self.info: Dict[str, Any] = {}

    def add_error(self, message: str) -> None:
        self.is_valid = False
        self.errors.append(message)

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "info": self.info,
        }


def validate_yaml_syntax(content: str, name: str = "YAML") -> Tuple[bool, Optional[Any], Optional[str]]:
    try:
        data = yaml.safe_load(content)
        return True, data, None
    except yaml.YAMLError as exc:
        mark = getattr(exc, 'problem_mark', None)
        line_info = f" (line {mark.line + 1}, column {mark.column + 1})" if mark else ""
        return False, None, f"YAML syntax error in {name}{line_info}: {exc}"


def render_jinja_string(content: str, context: Optional[Dict[str, Any]] = None) -> Tuple[bool, Optional[str], Optional[str]]:
    try:
        env = Environment()
        template = env.from_string(content)
        rendered = template.render(context or {})
        if context:
            try:
                from src.utils.load_template import _substitute_placeholders
            except ImportError:
                from utils.load_template import _substitute_placeholders
            rendered = _substitute_placeholders(rendered, context)
        return True, rendered, None
    except TemplateSyntaxError as exc:
        return False, None, f"Jinja syntax error on line {exc.lineno}: {exc.message}"
    except Exception as exc:
        return False, None, f"Template rendering error: {str(exc)}"


def validate_globals(content_or_dict: Union[str, Dict[str, Any]]) -> ValidationResult:
    result = ValidationResult()

    if isinstance(content_or_dict, str):
        valid, data, err = validate_yaml_syntax(content_or_dict, "globals.yaml")
        if not valid:
            result.add_error(err)
            return result
    else:
        data = content_or_dict

    if not isinstance(data, dict):
        result.add_error("globals.yaml must be a dictionary/mapping")
        return result

    if "globals" not in data:
        result.add_warning("Missing top-level 'globals' key; defaults will be applied")

    try:
        cfg = RangeConfig.model_validate(data)
        result.info["organization"] = cfg.globals.organization
        result.info["heat_cloud"] = cfg.heat.cloud if cfg.heat else None
        result.info["guac_cloud"] = cfg.guacamole.cloud if cfg.guacamole else None
        result.info["heat_stacks_amount"] = (
            cfg.globals.amount
            if cfg.globals.amount is not None
            else (cfg.heat.amount if cfg.heat and cfg.heat.amount is not None else 1)
        )
    except Exception as exc:
        result.add_error(f"Globals schema validation failed: {str(exc)}")

    return result


def validate_heat_template(content_or_dict: Any, context: Optional[Dict[str, Any]] = None) -> ValidationResult:
    result = ValidationResult()

    if isinstance(content_or_dict, str):
        is_jinja, rendered, j_err = render_jinja_string(content_or_dict, context=context)
        yaml_content = rendered if is_jinja and rendered else content_or_dict
        valid, data, err = validate_yaml_syntax(yaml_content, "Heat template")
        if not valid:
            result.add_error(err)
            return result
    else:
        data = content_or_dict

    if not isinstance(data, dict):
        result.add_error("Heat template must be a YAML dictionary")
        return result

    hot_version = data.get("heat_template_version")
    if not hot_version:
        result.add_warning("Missing 'heat_template_version' declaration in Heat template")
    else:
        result.info["heat_template_version"] = str(hot_version)

    resources = data.get("resources", {})
    if not resources or not isinstance(resources, dict):
        result.add_error("Heat template has no 'resources' section or it is not a dictionary")
    else:
        server_resources = [
            k for k, v in resources.items()
            if isinstance(v, dict) and v.get("type") in ["OS::Nova::Server", "OS::Heat::ResourceGroup"]
        ]
        result.info["total_resources"] = len(resources)
        result.info["server_resources"] = server_resources
        result.info["server_count"] = len(server_resources)

    params = data.get("parameters", {})
    if isinstance(params, dict):
        result.info["parameters"] = list(params.keys())

    return result


_VALID_GUAC_PROTOCOLS = {"rdp", "ssh", "vnc", "telnet", "kubernetes"}


def validate_guacamole_template(content_or_dict: Any, context: Optional[Dict[str, Any]] = None) -> ValidationResult:
    result = ValidationResult()

    if isinstance(content_or_dict, str):
        is_jinja, rendered, j_err = render_jinja_string(content_or_dict, context=context)
        yaml_content = rendered if is_jinja and rendered else content_or_dict
        valid, data, err = validate_yaml_syntax(yaml_content, "Guacamole template")
        if not valid:
            result.add_error(err)
            return result
    else:
        data = content_or_dict

    if not isinstance(data, dict):
        result.add_error("Guacamole template must be a YAML dictionary")
        return result

    groups = data.get("groups") or {}
    conn_templates = data.get("connectionTemplates") or {}
    users = data.get("users") or {}

    if not groups and not conn_templates and not users:
        result.add_error("Guacamole template must define at least one of 'groups', 'connectionTemplates', or 'users'")
        return result

    if not groups:
        result.add_warning("No 'groups' section found in Guacamole template; connections will be placed under ROOT")
    elif not isinstance(groups, dict):
        result.add_error("'groups' must be a dictionary of connection groups")
    else:
        result.info["group_count"] = len(groups)
        result.info["groups"] = list(groups.keys())

    if not conn_templates:
        result.add_warning("No 'connectionTemplates' defined in Guacamole template")
    elif isinstance(conn_templates, dict):
        result.info["connection_count"] = len(conn_templates)
        result.info["connection_templates"] = list(conn_templates.keys())
        group_names = set(groups.keys()) if isinstance(groups, dict) else set()
        for tname, tdata in conn_templates.items():
            if not isinstance(tdata, dict):
                continue
            proto = tdata.get("protocol")
            if proto and str(proto).lower() not in _VALID_GUAC_PROTOCOLS:
                result.add_warning(f"Connection template '{tname}' uses unrecognized protocol '{proto}'")
            port = (tdata.get("parameters") or {}).get("port")
            if port is not None:
                try:
                    p_int = int(port)
                    if not (1 <= p_int <= 65535):
                        result.add_error(f"Connection template '{tname}' has out-of-range port {port}")
                except (TypeError, ValueError):
                    result.add_error(f"Connection template '{tname}' has invalid non-numeric port '{port}'")
            parent = tdata.get("parent")
            if parent and parent != "ROOT" and parent not in group_names:
                result.add_warning(f"Connection template '{tname}' references non-existent parent group '{parent}'")

    if users and isinstance(users, dict):
        result.info["user_count"] = len(users)
        result.info["users"] = list(users.keys())
        template_keys = list(conn_templates.keys()) if isinstance(conn_templates, dict) else []
        template_patterns = [
            str((tdata or {}).get("pattern", tkey))
            for tkey, tdata in (conn_templates.items() if isinstance(conn_templates, dict) else [])
        ]
        for uname, udata in users.items():
            if not isinstance(udata, dict):
                continue
            cperms = (udata.get("permissions") or {}).get("connectionPermissions") or []
            for perm in cperms:
                if template_keys:
                    try:
                        pat = re.compile(str(perm))
                        matched = any(
                            pat.search(tk) or str(perm).startswith(tk) or tk in str(perm)
                            for tk in template_keys + template_patterns
                        )
                        if not matched:
                            result.add_warning(f"User '{uname}' permission '{perm}' does not match any defined connectionTemplate")
                    except re.error:
                        result.add_warning(f"User '{uname}' has invalid regex in connectionPermissions: '{perm}'")

    if isinstance(groups, dict):
        group_names = set(groups.keys())
        for name, gdata in groups.items():
            if isinstance(gdata, dict):
                parent = gdata.get("parent")
                if parent and parent != "ROOT" and parent not in group_names:
                    result.add_warning(f"Connection group '{name}' references non-existent parent '{parent}'")

    return result


def validate_range_package(globals_data: Any, heat_data: Optional[Any] = None, guac_data: Optional[Any] = None) -> ValidationResult:
    result = ValidationResult()

    g_res = validate_globals(globals_data)
    result.errors.extend(g_res.errors)
    result.warnings.extend(g_res.warnings)
    result.info["globals"] = g_res.info

    parsed_globals: Dict[str, Any] = {}
    if globals_data is not None:
        if isinstance(globals_data, str):
            ok, parsed, _ = validate_yaml_syntax(globals_data, "globals.yaml")
            if ok and isinstance(parsed, dict):
                parsed_globals = parsed
        elif isinstance(globals_data, dict):
            parsed_globals = globals_data

    if heat_data is not None:
        heat_cfg = parsed_globals.get("heat") or {}
        heat_ctx = None
        if heat_cfg.get("jinja"):
            try:
                from src.utils.load_template import build_heat_context
            except ImportError:
                from utils.load_template import build_heat_context
            heat_ctx = build_heat_context(parsed_globals.get("globals"), heat_cfg)
        h_res = validate_heat_template(heat_data, context=heat_ctx)
        result.errors.extend(h_res.errors)
        result.warnings.extend(h_res.warnings)
        result.info["heat"] = h_res.info

    if guac_data is not None:
        guac_cfg = parsed_globals.get("guacamole") or {}
        guac_jinja = True if guac_cfg.get("jinja") is None else bool(guac_cfg.get("jinja"))
        guac_ctx = None
        if guac_jinja:
            try:
                from src.utils.load_template import build_guac_context
            except ImportError:
                from utils.load_template import build_guac_context
            guac_ctx = build_guac_context(
                parsed_globals.get("globals"),
                guac_cfg,
                parsed_globals.get("heat"),
            )
        gu_res = validate_guacamole_template(guac_data, context=guac_ctx)
        result.errors.extend(gu_res.errors)
        result.warnings.extend(gu_res.warnings)
        result.info["guacamole"] = gu_res.info

    result.is_valid = len(result.errors) == 0
    return result

