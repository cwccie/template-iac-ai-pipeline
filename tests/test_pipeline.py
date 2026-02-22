"""Tests for pipeline workflow and validator."""


from template_iac_ai_pipeline.pipeline.validator import (
    detect_circular_dependencies,
    resolve_dependencies,
    validate_hcl_syntax,
    validate_yaml_syntax,
)
from template_iac_ai_pipeline.pipeline.workflow import PipelineConfig, run_pipeline


def test_validate_hcl_valid():
    """Test HCL validation with valid content."""
    content = '''
resource "aws_instance" "web" {
  ami           = "ami-123"
  instance_type = "t3.micro"
}
'''
    result = validate_hcl_syntax(content)
    assert result.valid


def test_validate_hcl_unbalanced_braces():
    """Test HCL validation with unbalanced braces."""
    content = 'resource "aws_instance" "web" {'
    result = validate_hcl_syntax(content)
    assert not result.valid
    assert any("braces" in e.lower() for e in result.errors)


def test_validate_yaml_valid():
    """Test YAML validation with valid content."""
    content = """
- name: Test playbook
  hosts: all
  tasks:
    - name: Install nginx
      ansible.builtin.package:
        name: nginx
"""
    result = validate_yaml_syntax(content)
    assert result.valid


def test_validate_yaml_invalid():
    """Test YAML validation with invalid content."""
    content = ":\n  invalid:\n    - [broken"
    result = validate_yaml_syntax(content)
    assert not result.valid


def test_resolve_dependencies():
    """Test dependency resolution ordering."""
    resources = [
        {"name": "app", "depends_on": ["vpc"]},
        {"name": "vpc", "depends_on": []},
        {"name": "subnet", "depends_on": ["vpc"]},
    ]
    order = resolve_dependencies(resources)
    assert order.index("vpc") < order.index("app")
    assert order.index("vpc") < order.index("subnet")


def test_detect_circular_deps():
    """Test circular dependency detection."""
    resources = [
        {"name": "a", "depends_on": ["b"]},
        {"name": "b", "depends_on": ["a"]},
    ]
    cycles = detect_circular_dependencies(resources)
    assert len(cycles) > 0


def test_pipeline_success():
    """Test successful pipeline execution."""
    config = PipelineConfig(require_scan_pass=False, auto_approve=True)
    result = run_pipeline("Deploy an EC2 instance named test-server", config)
    assert result.success
    assert len(result.stages) >= 5


def test_pipeline_empty_intent():
    """Test pipeline with intent that produces no resources."""
    result = run_pipeline("do nothing at all")
    assert not result.success
    parse_stage = result.get_stage("parse")
    assert parse_stage is not None
    assert parse_stage.error is not None


def test_pipeline_cost_gate():
    """Test pipeline cost gate enforcement."""
    config = PipelineConfig(require_scan_pass=False, max_monthly_cost=0.001)
    result = run_pipeline("Deploy an EC2 instance named expensive", config)
    assert not result.success
    cost_stage = result.get_stage("cost")
    assert cost_stage is not None
