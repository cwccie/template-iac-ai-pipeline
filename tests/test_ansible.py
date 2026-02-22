"""Tests for Ansible playbook generator."""

import yaml

from template_iac_ai_pipeline.generation.ansible import (
    generate_from_intent,
    generate_playbook,
    generate_role_structure,
    generate_task,
    playbook_to_yaml,
)
from template_iac_ai_pipeline.generation.intent_parser import IntentSpec, ResourceSpec


def test_generate_package_task():
    """Test package install task generation."""
    task = generate_task("package_install", "Install nginx", {"name": "nginx"})
    assert task["name"] == "Install nginx"
    assert "ansible.builtin.package" in task


def test_generate_service_task():
    """Test service management task generation."""
    task = generate_task("service_manage", "Start nginx", {"name": "nginx"})
    assert task["name"] == "Start nginx"
    assert task["ansible.builtin.service"]["name"] == "nginx"


def test_generate_playbook_structure():
    """Test playbook structure generation."""
    tasks = [generate_task("package_install", "Install pkg", {"name": "vim"})]
    playbook = generate_playbook("Test Play", hosts="webservers", tasks=tasks)
    assert len(playbook) == 1
    assert playbook[0]["name"] == "Test Play"
    assert playbook[0]["hosts"] == "webservers"
    assert len(playbook[0]["tasks"]) == 1


def test_playbook_to_yaml():
    """Test YAML serialization of playbook."""
    playbook = generate_playbook("Test", tasks=[])
    result = playbook_to_yaml(playbook)
    parsed = yaml.safe_load(result)
    assert isinstance(parsed, list)
    assert parsed[0]["name"] == "Test"


def test_generate_role_structure():
    """Test role directory structure generation."""
    structure = generate_role_structure("webserver")
    assert "roles/webserver/tasks/main.yml" in structure
    assert "roles/webserver/defaults/main.yml" in structure
    assert "roles/webserver/meta/main.yml" in structure


def test_generate_from_intent():
    """Test Ansible generation from intent spec."""
    spec = IntentSpec(
        raw_intent="deploy a web server",
        resources=[
            ResourceSpec(resource_type="aws_instance", name="web", properties={}),
        ],
    )
    result = generate_from_intent(spec)
    assert "nginx" in result
    parsed = yaml.safe_load(result)
    assert len(parsed[0]["tasks"]) >= 1
