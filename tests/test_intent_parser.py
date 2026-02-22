"""Tests for intent parser."""

import pytest

from template_iac_ai_pipeline.generation.intent_parser import (
    parse_intent,
    reset_name_counters,
)


@pytest.fixture(autouse=True)
def _reset_counters():
    """Reset name counters before each test."""
    reset_name_counters()
    yield
    reset_name_counters()


def test_parse_ec2_instance():
    """Test parsing an EC2 instance intent."""
    spec = parse_intent("Deploy an EC2 instance named web-app")
    assert len(spec.resources) >= 1
    ec2 = [r for r in spec.resources if r.resource_type == "aws_instance"]
    assert len(ec2) >= 1
    assert ec2[0].name == "web-app"


def test_parse_vpc():
    """Test parsing a VPC creation intent."""
    spec = parse_intent("Create a VPC named production-vpc")
    vpcs = [r for r in spec.resources if r.resource_type == "aws_vpc"]
    assert len(vpcs) == 1
    assert vpcs[0].name == "production-vpc"
    assert vpcs[0].properties.get("cidr_block") == "10.0.0.0/16"


def test_parse_s3_bucket():
    """Test parsing an S3 bucket intent."""
    spec = parse_intent("Create a bucket named data-lake")
    buckets = [r for r in spec.resources if r.resource_type == "aws_s3_bucket"]
    assert len(buckets) == 1
    assert buckets[0].name == "data-lake"


def test_parse_multiple_resources():
    """Test parsing intent with multiple resource patterns."""
    spec = parse_intent("Create a VPC named net-1 and create a subnet named sub-1")
    assert len(spec.resources) >= 2
    types = {r.resource_type for r in spec.resources}
    assert "aws_vpc" in types
    assert "aws_subnet" in types


def test_parse_count_constraint():
    """Test parsing instance count constraint."""
    spec = parse_intent("Deploy 3 instances behind a load balancer")
    counts = [c for c in spec.constraints if c.constraint_type == "count"]
    assert len(counts) == 1
    assert counts[0].value == 3


def test_parse_region_constraint():
    """Test parsing region constraint."""
    spec = parse_intent("Create a VPC in us-west-2")
    regions = [c for c in spec.constraints if c.constraint_type == "region"]
    assert len(regions) == 1
    assert regions[0].value == "us-west-2"


def test_parse_empty_intent():
    """Test parsing an intent that matches no patterns."""
    spec = parse_intent("do nothing interesting")
    assert len(spec.resources) == 0


def test_parse_preserves_raw_intent():
    """Test that raw intent is preserved in the spec."""
    text = "Deploy a server named test"
    spec = parse_intent(text)
    assert spec.raw_intent == text
