"""
Handles the logic for provisioning Heat
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import sleep
from yaml import dump
from tempfile import NamedTemporaryFile
from objects.heat import HeatStack
from utils import msg_format, generate, load_template


def provision(conn: object,
              globals_dict: dict,
              heat_globals: dict,
              debug: bool = False) -> None:
    """
    Provisions or deprovisions Heat based on the given parameters.

    Args:
        conn (object): The Heat connection object.
        globals (dict): The globals dictionary.
        heat_globals (dict): The Heat globals dictionary.
        heat_data (dict): The Heat data dictionary.
        debug (bool): The debug flag.

    Returns:
        None
    """

    endpoint = 'Heat'

    create, update = generate.set_provisioning_flags(globals_dict.get('provision'),
                                                     heat_globals.get(
                                                         'provision'),
                                                     heat_globals.get(
                                                         'update'),
                                                     endpoint,
                                                     debug)

    if create is None:
        msg_format.general_msg(f"Skipping {endpoint} provisioning.", endpoint)
        return

    if not heat_globals.get('stack_name'):
        organization = globals_dict.get('organization')
        msg_format.general_msg(f"The {endpoint} var 'stack_name' is unset. Using global organization '{organization}'...",
                               endpoint)
        heat_globals['stack_name'] = organization

    stack_name = heat_globals['stack_name']
    amount = globals_dict['amount'] if globals_dict.get('amount') is not None else heat_globals.get('amount', 1)
    stack_names = generate.generate_names(amount,
                                          stack_name)

    template_dir = globals_dict.get('template_dir')
    heat_file = heat_globals.get('heat_file')

    pause = heat_globals.get('pause', 0.1)
    rollback = bool(heat_globals.get('rollback', False))
    is_rollback = heat_globals.get('action') == 'rollback'
    timeout = heat_globals.get('timeout')
    max_workers = max(1, int(heat_globals.get('concurrency', 1) or 1))

    env_data = None
    env_files_list = None
    updated_heat_params = None
    jinja = bool(heat_globals.get('jinja', False))

    if create or is_rollback:
        if not heat_globals.get('jinja'):
            msg_format.general_msg(f"The {endpoint} var 'jinja' is unset. Using default False...",
                                   endpoint)

        env_file = heat_globals.get('env_file')
        if not env_file:
            default_env_path = os.path.join(template_dir, 'env.yaml') if template_dir else 'templates/env.yaml'
            if os.path.exists(default_env_path):
                env_file = default_env_path
        if env_file:
            resolved_env_path, _, _, _ = load_template.resolve_template_path(env_file, template_dir)
            if os.path.exists(resolved_env_path):
                env_data = load_template.load_yaml_file(
                    os.path.basename(resolved_env_path),
                    os.path.dirname(resolved_env_path) or '.',
                    debug,
                )
                if isinstance(env_data, dict) and env_data.get('resource_registry'):
                    env_files_list = [resolved_env_path]

        heat_ctx = (
            load_template.build_heat_context(globals_dict, heat_globals, env_data=env_data)
            if jinja
            else None
        )

        heat_data = heat_globals.get('heat_template_dict')
        if not heat_data and heat_globals.get('heat_template_yaml'):
            try:
                heat_data = load_template.parse_yaml_string(
                    heat_globals['heat_template_yaml'],
                    context=heat_ctx,
                    use_jinja=jinja,
                )
            except Exception as e:
                msg_format.error_msg(f"Failed parsing heat_template_yaml: {e}", endpoint)
                return

        if not heat_data:
            if not heat_file:
                msg_format.error_msg(f"The {endpoint} var 'heat_file' is unset. Create and Update wont work.",
                                     endpoint)
                return
            heat_data = load_template.load_yaml_file(heat_file,
                                                     template_dir,
                                                     debug,
                                                     context=heat_ctx,
                                                     use_jinja=jinja)

        if not heat_data:
            msg_format.error_msg("Failed to load Heat orchestration template.", endpoint)
            return

        heat_params = heat_data.get('parameters', {})
        updated_heat_params = generate.update_heat_params(heat_globals,
                                                          heat_params,
                                                          endpoint,
                                                          debug,
                                                          env_data=env_data,
                                                          global_params=globals_dict.get('parameters'))
    else:
        heat_data = None

    def _run_stack(stack_name: str, tpl_path: str | None) -> None:
        stack = HeatStack(conn,
                          stack_name,
                          tpl_path,
                          updated_heat_params,
                          debug,
                          environment_files=env_files_list,
                          rollback=rollback,
                          timeout=timeout)
        if is_rollback:
            stack.rollback_stack(delay=pause)
        elif not create:
            stack.delete(delay=pause)
        elif update:
            stack.update(delay=pause)
        else:
            stack.create(delay=pause)

    def _dispatch_stacks(tpl_path: str) -> None:
        if max_workers > 1 and len(stack_names) > 1:
            workers = min(max_workers, len(stack_names))
            msg_format.general_msg(f"Running {len(stack_names)} stacks with {workers} parallel workers...", endpoint)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = []
                for idx, s_name in enumerate(stack_names):
                    if idx > 0 and pause > 0:
                        sleep(pause)
                    futures.append(pool.submit(_run_stack, s_name, tpl_path))
                for fut in as_completed(futures):
                    fut.result()
        else:
            for s_name in stack_names:
                _run_stack(s_name, tpl_path)
                if pause > 0 and s_name != stack_names[-1]:
                    msg_format.general_msg(f"Pausing for {pause} seconds...",
                                           endpoint)
                    sleep(pause)

    resolved_heat_file = (
        load_template.resolve_template_path(heat_file, template_dir)[0]
        if heat_file
        else heat_file
    )

    if not create and not is_rollback:
        _dispatch_stacks(None)
    elif jinja:
        msg_format.general_msg(f"Using Jinja for {endpoint} template.",
                               endpoint)
        heat_dir = (
            (os.path.dirname(resolved_heat_file) or None)
            if resolved_heat_file
            else None
        ) or (template_dir if template_dir and os.path.isdir(template_dir) else '.')
        with NamedTemporaryFile('w', delete=False, suffix='.yaml', dir=heat_dir) as temp_file:
            dump(heat_data, temp_file)
            temp_file.flush()
            temp_heat_file = os.path.relpath(temp_file.name)
            msg_format.info_msg(f"Created temporary Jinja file '{temp_file.name}'.",
                                endpoint,
                                debug)
        try:
            _dispatch_stacks(temp_heat_file)
        finally:
            if os.path.exists(temp_file.name):
                os.remove(temp_file.name)
            msg_format.info_msg(f"Deleted temporary Jinja file '{temp_file.name}'.",
                                endpoint,
                                debug)
    else:
        _dispatch_stacks(resolved_heat_file)

    msg_format.success_msg(f"{endpoint} provisioning complete.",
                           endpoint)
