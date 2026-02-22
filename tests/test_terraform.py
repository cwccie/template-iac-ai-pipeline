"""Tests for Terraform HCL generator."""

import pytest

from template_iac_ai_pipeline.generation.intent_parser import IntentSpec, ResourceSpec, reset_name_counters
from template_iac_ai_pipeline.generation.terraform import (
    generate_from_intent,
    generate_provider_block,
    generate_resource,
)


@pytest.fixture(autouse=True)
def _reset():
    reset_name_counters()
    yield
    reset_name_counters()


def test_generate_provider_block():
    """Test provider block generation."""
    block = generate_provider_block("us-west-2")
    assert 'region = "us-west-2"' in block
    assert "hashicorp/aws" in block


def test_generate_ec2_resource():
    """Test EC2 instance resource generation."""
    resource = ResourceSpec(
        resource_type="aws_instance",
        name="web",
        properties={"ami": "ami-12345", "instance_type": "t3.small"},
    )
    hcl = generate_resource(resource)
    assert 'resource "aws_instance" "web"' in hcl
    assert 'ami-12345' in hcl
    assert 't3.small' in hcl


def test_generate_vpc_resource():
    """Test VPC resource generation."""
    resource = ResourceSpec(
        resource_type="aws_vpc",
        name="main",
        properties={"cidr_block": "10.0.0.0/16"},
    )
    hcl = generate_resource(resource)
    assert 'resource "aws_vpc" "main"' in hcl
    assert "10.0.0.0/16" in hcl


def test_generate_s3_resource():
    """Test S3 bucket resource generation."""
    resource = ResourceSpec(
        resource_type="aws_s3_bucket",
        name="my-bucket",
        properties={},
    )
    hcl = generate_resource(resource)
    assert 'resource "aws_s3_bucket" "my-bucket"' in hcl


def test_generate_unsupported_type():
    """Test that unsupported resource types raise ValueError."""
    resource = ResourceSpec(
        resource_type="aws_nonexistent",
        name="test",
        properties={},
    )
    with pytest.raises(ValueError, match="Unsupported resource type"):
        generate_resource(resource)


def test_generate_from_intent():
    """Test complete generation from IntentSpec."""
    spec = IntentSpec(
        raw_intent="test",
        resources=[
            ResourceSpec(resource_type="aws_instance", name="app", properties={"ami": "ami-abc", "instance_type": "t3.micro"}),
        ],
    )
    result = generate_from_intent(spec)
    assert "provider" in result
    assert "aws_instance" in result
    assert "app" in result
