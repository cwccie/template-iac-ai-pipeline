"""Terraform HCL generator from structured intent."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from template_iac_ai_pipeline.generation.intent_parser import IntentSpec, ResourceSpec

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# HCL Templates
# ---------------------------------------------------------------------------

HCL_TEMPLATES: Dict[str, str] = {
    "aws_instance": '''resource "aws_instance" "{name}" {{
  ami           = "{ami}"
  instance_type = "{instance_type}"
{extra}
  tags = {{
    Name = "{name}"
  }}
}}
''',
    "aws_vpc": '''resource "aws_vpc" "{name}" {{
  cidr_block           = "{cidr_block}"
  enable_dns_support   = true
  enable_dns_hostnames = true
{extra}
  tags = {{
    Name = "{name}"
  }}
}}
''',
    "aws_subnet": '''resource "aws_subnet" "{name}" {{
  vpc_id     = {vpc_id}
  cidr_block = "{cidr_block}"
{extra}
  tags = {{
    Name = "{name}"
  }}
}}
''',
    "aws_security_group": '''resource "aws_security_group" "{name}" {{
  name        = "{name}"
  description = "{description}"
{vpc_ref}
{ingress_rules}
  egress {{
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }}

  tags = {{
    Name = "{name}"
  }}
}}
''',
    "aws_s3_bucket": '''resource "aws_s3_bucket" "{name}" {{
  bucket = "{name}"
{extra}
  tags = {{
    Name = "{name}"
  }}
}}
''',
    "aws_lb": '''resource "aws_lb" "{name}" {{
  name               = "{name}"
  internal           = {internal}
  load_balancer_type = "{load_balancer_type}"
{extra}
  tags = {{
    Name = "{name}"
  }}
}}
''',
}

PROVIDER_BLOCK = '''terraform {{
  required_version = ">= 1.0"

  required_providers {{
    aws = {{
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }}
  }}
}}

provider "aws" {{
  region = "{region}"
}}
'''


# ---------------------------------------------------------------------------
# Generator functions
# ---------------------------------------------------------------------------


def generate_provider_block(region: str = "us-east-1") -> str:
    """Generate the Terraform provider block.

    Args:
        region: AWS region for the provider.

    Returns:
        HCL string for the provider configuration.
    """
    return PROVIDER_BLOCK.format(region=region)


def generate_resource(resource: ResourceSpec) -> str:
    """Generate a single Terraform resource block.

    Args:
        resource: ResourceSpec describing the resource.

    Returns:
        HCL string for the resource block.

    Raises:
        ValueError: If the resource type is not supported.
    """
    template = HCL_TEMPLATES.get(resource.resource_type)
    if template is None:
        raise ValueError(f"Unsupported resource type: {resource.resource_type}")

    props = dict(resource.properties)
    props["name"] = resource.name

    # Build extra properties lines
    extra_lines: List[str] = []
    known_keys = _known_keys(resource.resource_type)
    for key, value in props.items():
        if key not in known_keys and key != "name":
            extra_lines.append(f'  {key} = {_hcl_value(value)}')

    props["extra"] = "\n".join(extra_lines)

    # Handle specific resource type defaults
    if resource.resource_type == "aws_subnet":
        props.setdefault("vpc_id", 'aws_vpc.main.id')
    if resource.resource_type == "aws_security_group":
        props.setdefault("description", "Managed by IaC pipeline")
        props["vpc_ref"] = '  vpc_id = aws_vpc.main.id' if "vpc_id" not in props else f'  vpc_id = {props["vpc_id"]}'
        props["ingress_rules"] = props.get("ingress_rules", "")
    if resource.resource_type == "aws_lb":
        props["internal"] = str(props.get("internal", False)).lower()
        props.setdefault("load_balancer_type", "application")

    try:
        result = template.format(**props)
    except KeyError as exc:
        raise ValueError(f"Missing required property {exc} for {resource.resource_type}") from exc

    logger.info("Generated Terraform resource: %s.%s", resource.resource_type, resource.name)
    return result


def generate_from_intent(intent_spec: IntentSpec, region: str = "us-east-1") -> str:
    """Generate complete Terraform configuration from an IntentSpec.

    Args:
        intent_spec: Parsed intent specification.
        region: AWS region for the provider block.

    Returns:
        Complete HCL configuration string.
    """
    parts: List[str] = [generate_provider_block(region)]

    for resource in intent_spec.resources:
        parts.append(generate_resource(resource))

    result = "\n".join(parts)
    logger.info("Generated Terraform config with %d resources", len(intent_spec.resources))
    return result


def _known_keys(resource_type: str) -> set:
    """Return the set of keys handled by the template for a resource type."""
    key_map = {
        "aws_instance": {"ami", "instance_type"},
        "aws_vpc": {"cidr_block"},
        "aws_subnet": {"vpc_id", "cidr_block"},
        "aws_security_group": {"description", "vpc_ref", "ingress_rules", "vpc_id"},
        "aws_s3_bucket": set(),
        "aws_lb": {"internal", "load_balancer_type"},
    }
    return key_map.get(resource_type, set())


def _hcl_value(value: Any) -> str:
    """Format a Python value as an HCL value."""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        items = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in value)
        return f"[{items}]"
    return f'"{value}"'
