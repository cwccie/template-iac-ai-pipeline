"""Ansible playbook generator from structured intent."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import yaml

from template_iac_ai_pipeline.generation.intent_parser import IntentSpec

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Task templates
# ---------------------------------------------------------------------------

TASK_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "package_install": {
        "module": "ansible.builtin.package",
        "params": {"name": "{package_name}", "state": "present"},
    },
    "service_manage": {
        "module": "ansible.builtin.service",
        "params": {"name": "{service_name}", "state": "started", "enabled": True},
    },
    "file_template": {
        "module": "ansible.builtin.template",
        "params": {"src": "{src}", "dest": "{dest}", "mode": "0644"},
    },
    "user_manage": {
        "module": "ansible.builtin.user",
        "params": {"name": "{username}", "state": "present", "shell": "/bin/bash"},
    },
    "firewall_rule": {
        "module": "ansible.posix.firewalld",
        "params": {"port": "{port}/tcp", "permanent": True, "state": "enabled", "immediate": True},
    },
}


# ---------------------------------------------------------------------------
# Generator functions
# ---------------------------------------------------------------------------


def generate_task(
    task_type: str,
    task_name: str,
    parameters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a single Ansible task dictionary.

    Args:
        task_type: One of the supported task types (package_install, service_manage, etc.).
        task_name: Human-readable name for the task.
        parameters: Override parameters for the task template.

    Returns:
        Dictionary representing an Ansible task.

    Raises:
        ValueError: If the task type is not supported.
    """
    template = TASK_TEMPLATES.get(task_type)
    if template is None:
        raise ValueError(f"Unsupported task type: {task_type}")

    params = dict(template["params"])
    if parameters:
        params.update(parameters)

    # Resolve template strings in params
    resolved = {}
    for key, value in params.items():
        if isinstance(value, str) and "{" in value:
            # Leave unresolved placeholders as-is for user to fill
            resolved[key] = value
        else:
            resolved[key] = value

    task: Dict[str, Any] = {
        "name": task_name,
        template["module"]: resolved,
    }

    logger.debug("Generated task: %s", task_name)
    return task


def generate_playbook(
    play_name: str,
    hosts: str = "all",
    tasks: Optional[List[Dict[str, Any]]] = None,
    become: bool = True,
    vars_dict: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Generate an Ansible playbook structure.

    Args:
        play_name: Name of the play.
        hosts: Target hosts pattern.
        tasks: List of task dictionaries.
        become: Whether to use privilege escalation.
        vars_dict: Play-level variables.

    Returns:
        List containing the play dictionary (Ansible playbook format).
    """
    play: Dict[str, Any] = {
        "name": play_name,
        "hosts": hosts,
        "become": become,
    }

    if vars_dict:
        play["vars"] = vars_dict

    play["tasks"] = tasks or []

    logger.info("Generated playbook: %s with %d tasks", play_name, len(play["tasks"]))
    return [play]


def generate_role_structure(role_name: str) -> Dict[str, Any]:
    """Generate an Ansible role directory structure definition.

    Args:
        role_name: Name of the role.

    Returns:
        Dictionary mapping directory paths to file contents.
    """
    structure = {
        f"roles/{role_name}/tasks/main.yml": yaml.dump(
            [{"name": f"Include {role_name} tasks", "ansible.builtin.debug": {"msg": f"Running {role_name}"}}],
            default_flow_style=False,
        ),
        f"roles/{role_name}/handlers/main.yml": yaml.dump([], default_flow_style=False),
        f"roles/{role_name}/defaults/main.yml": yaml.dump({}, default_flow_style=False),
        f"roles/{role_name}/vars/main.yml": yaml.dump({}, default_flow_style=False),
        f"roles/{role_name}/meta/main.yml": yaml.dump(
            {"galaxy_info": {"role_name": role_name, "author": "iac-pipeline"}, "dependencies": []},
            default_flow_style=False,
        ),
    }

    logger.info("Generated role structure for: %s", role_name)
    return structure


def playbook_to_yaml(playbook: List[Dict[str, Any]]) -> str:
    """Serialize an Ansible playbook to YAML string.

    Args:
        playbook: Playbook data structure.

    Returns:
        YAML-formatted string.
    """
    return yaml.dump(playbook, default_flow_style=False, sort_keys=False)


def generate_from_intent(intent_spec: IntentSpec) -> str:
    """Generate an Ansible playbook from an IntentSpec.

    Maps resource types to Ansible tasks:
    - aws_instance -> package install + service tasks
    - aws_security_group -> firewall rules
    - other -> placeholder tasks

    Args:
        intent_spec: Parsed intent specification.

    Returns:
        YAML string of the generated playbook.
    """
    tasks: List[Dict[str, Any]] = []

    for resource in intent_spec.resources:
        if resource.resource_type == "aws_instance":
            tasks.append(generate_task(
                "package_install",
                f"Install packages for {resource.name}",
                {"name": ["nginx", "python3"]},
            ))
            tasks.append(generate_task(
                "service_manage",
                f"Start service for {resource.name}",
                {"name": "nginx"},
            ))
        elif resource.resource_type == "aws_security_group":
            tasks.append(generate_task(
                "firewall_rule",
                f"Configure firewall for {resource.name}",
                {"port": "80"},
            ))
        else:
            tasks.append({
                "name": f"Provision {resource.resource_type}: {resource.name}",
                "ansible.builtin.debug": {"msg": f"Resource {resource.name} of type {resource.resource_type}"},
            })

    playbook = generate_playbook(
        play_name=f"Deploy infrastructure: {intent_spec.raw_intent[:60]}",
        tasks=tasks,
    )

    return playbook_to_yaml(playbook)
