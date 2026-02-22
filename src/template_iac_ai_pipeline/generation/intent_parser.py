"""Parse natural language intent into structured IaC specifications."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------


class ResourceSpec(BaseModel):
    """Specification for a single infrastructure resource."""

    resource_type: str
    name: str
    properties: Dict[str, Any] = Field(default_factory=dict)


class RelationshipSpec(BaseModel):
    """Relationship between two resources."""

    source: str
    target: str
    relationship_type: str  # e.g. "depends_on", "member_of", "routes_to"


class ConstraintSpec(BaseModel):
    """Constraint on infrastructure deployment."""

    constraint_type: str  # e.g. "count", "region", "availability_zone"
    value: Any


class IntentSpec(BaseModel):
    """Parsed intent specification."""

    raw_intent: str
    resources: List[ResourceSpec] = Field(default_factory=list)
    relationships: List[RelationshipSpec] = Field(default_factory=list)
    constraints: List[ConstraintSpec] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Pattern definitions
# ---------------------------------------------------------------------------

RESOURCE_PATTERNS: List[Dict[str, Any]] = [
    {
        "pattern": re.compile(
            r"(?:deploy|create|launch|provision)\s+(?:an?\s+)?ec2\s+(?:instance|server)?\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_instance",
        "default_props": {"ami": "ami-0c55b159cbfafe1f0", "instance_type": "t3.micro"},
    },
    {
        "pattern": re.compile(
            r"(?:deploy|create|launch|provision)\s+(?:an?\s+)?(?:web\s+)?server\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_instance",
        "default_props": {"ami": "ami-0c55b159cbfafe1f0", "instance_type": "t3.micro"},
    },
    {
        "pattern": re.compile(
            r"(?:create|deploy|provision)\s+(?:an?\s+)?vpc\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_vpc",
        "default_props": {"cidr_block": "10.0.0.0/16"},
    },
    {
        "pattern": re.compile(
            r"(?:create|add|deploy)\s+(?:an?\s+)?(?:public\s+)?subnet\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_subnet",
        "default_props": {"cidr_block": "10.0.1.0/24"},
    },
    {
        "pattern": re.compile(
            r"(?:create|add|deploy)\s+(?:an?\s+)?(?:s3\s+)?bucket\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_s3_bucket",
        "default_props": {},
    },
    {
        "pattern": re.compile(
            r"(?:create|add|deploy)\s+(?:an?\s+)?security\s+group\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_security_group",
        "default_props": {"description": "Managed by IaC pipeline"},
    },
    {
        "pattern": re.compile(
            r"(?:create|add|deploy)\s+(?:an?\s+)?load\s+balancer\s*(?:named?\s+)?(\S+)?",
            re.IGNORECASE,
        ),
        "resource_type": "aws_lb",
        "default_props": {"internal": False, "load_balancer_type": "application"},
    },
]

CONSTRAINT_PATTERNS: List[Dict[str, Any]] = [
    {
        "pattern": re.compile(r"(\d+)\s+instances?", re.IGNORECASE),
        "constraint_type": "count",
        "value_group": 1,
    },
    {
        "pattern": re.compile(r"(?:in|region)\s+(us-\w+-\d+|eu-\w+-\d+|ap-\w+-\d+)", re.IGNORECASE),
        "constraint_type": "region",
        "value_group": 1,
    },
]

RELATIONSHIP_KEYWORDS = {
    "behind": "routes_to",
    "with": "associated_with",
    "in": "member_of",
    "inside": "member_of",
    "attached to": "attached_to",
}


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def parse_intent(intent: str) -> IntentSpec:
    """Parse a natural language intent string into a structured IntentSpec.

    Uses simple pattern matching against known resource types, constraints,
    and relationship keywords.

    Args:
        intent: Natural language description of desired infrastructure.

    Returns:
        IntentSpec with extracted resources, relationships, and constraints.
    """
    logger.info("Parsing intent: %s", intent)

    spec = IntentSpec(raw_intent=intent)

    # Extract resources
    for rp in RESOURCE_PATTERNS:
        match = rp["pattern"].search(intent)
        if match:
            name = match.group(1) if match.lastindex and match.group(1) else _generate_name(rp["resource_type"])
            resource = ResourceSpec(
                resource_type=rp["resource_type"],
                name=name,
                properties=dict(rp["default_props"]),
            )
            spec.resources.append(resource)
            logger.debug("Matched resource: %s (%s)", resource.name, resource.resource_type)

    # Extract constraints
    for cp in CONSTRAINT_PATTERNS:
        match = cp["pattern"].search(intent)
        if match:
            value = match.group(cp["value_group"])
            try:
                value = int(value)
            except (ValueError, TypeError):
                pass
            spec.constraints.append(
                ConstraintSpec(constraint_type=cp["constraint_type"], value=value)
            )
            logger.debug("Matched constraint: %s = %s", cp["constraint_type"], value)

    # Extract relationships between resources
    if len(spec.resources) >= 2:
        for keyword, rel_type in RELATIONSHIP_KEYWORDS.items():
            if keyword in intent.lower():
                spec.relationships.append(
                    RelationshipSpec(
                        source=spec.resources[0].name,
                        target=spec.resources[-1].name,
                        relationship_type=rel_type,
                    )
                )
                break

    logger.info("Parsed %d resources, %d relationships, %d constraints",
                len(spec.resources), len(spec.relationships), len(spec.constraints))
    return spec


_NAME_COUNTERS: Dict[str, int] = {}


def _generate_name(resource_type: str) -> str:
    """Generate a default name for a resource type."""
    short = resource_type.replace("aws_", "").replace("_", "-")
    count = _NAME_COUNTERS.get(resource_type, 0) + 1
    _NAME_COUNTERS[resource_type] = count
    return f"{short}-{count}"


def parse_intent_from_file(filepath: str) -> IntentSpec:
    """Read intent from a text file and parse it.

    Args:
        filepath: Path to a text file containing natural language intent.

    Returns:
        IntentSpec with extracted resources.
    """
    with open(filepath, "r") as fh:
        content = fh.read().strip()
    return parse_intent(content)


def reset_name_counters() -> None:
    """Reset auto-generated name counters (useful in tests)."""
    _NAME_COUNTERS.clear()
