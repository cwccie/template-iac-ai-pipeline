"""Pipeline validators: syntax checking and dependency resolution."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set

import yaml

logger = logging.getLogger(__name__)


@dataclass
class ValidationResult:
    """Result of a validation check."""

    valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def validate_hcl_syntax(content: str) -> ValidationResult:
    """Validate basic HCL syntax structure.

    Checks for balanced braces, required blocks, and basic formatting.
    This is a lightweight check, not a full HCL parser.

    Args:
        content: HCL content string.

    Returns:
        ValidationResult with errors and warnings.
    """
    result = ValidationResult(valid=True)

    # Check balanced braces
    open_braces = content.count("{")
    close_braces = content.count("}")
    if open_braces != close_braces:
        result.valid = False
        result.errors.append(
            f"Unbalanced braces: {open_braces} opening vs {close_braces} closing."
        )

    # Check for resource blocks
    resource_blocks = re.findall(r'resource\s+"(\w+)"\s+"(\w+)"', content)
    if not resource_blocks:
        result.warnings.append("No resource blocks found in HCL content.")

    # Check for duplicate resource names
    seen = set()
    for rtype, rname in resource_blocks:
        key = f"{rtype}.{rname}"
        if key in seen:
            result.valid = False
            result.errors.append(f"Duplicate resource: {key}")
        seen.add(key)

    # Check for provider block
    if "provider" not in content and "terraform" not in content:
        result.warnings.append("No provider or terraform block found.")

    logger.info("HCL validation: valid=%s, errors=%d, warnings=%d",
                result.valid, len(result.errors), len(result.warnings))
    return result


def validate_yaml_syntax(content: str) -> ValidationResult:
    """Validate YAML syntax.

    Args:
        content: YAML content string.

    Returns:
        ValidationResult with errors and warnings.
    """
    result = ValidationResult(valid=True)

    try:
        data = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        result.valid = False
        result.errors.append(f"Invalid YAML: {exc}")
        return result

    if data is None:
        result.warnings.append("YAML file is empty.")

    # If it looks like an Ansible playbook, check structure
    if isinstance(data, list):
        for i, play in enumerate(data):
            if not isinstance(play, dict):
                result.errors.append(f"Play {i} is not a dictionary.")
                result.valid = False
                continue
            if "hosts" not in play and "name" not in play:
                result.warnings.append(f"Play {i} missing 'hosts' or 'name' key.")

    logger.info("YAML validation: valid=%s, errors=%d", result.valid, len(result.errors))
    return result


def resolve_dependencies(resources: List[Dict[str, Any]]) -> List[str]:
    """Resolve resource dependencies and return ordered list.

    Args:
        resources: List of resource dicts with 'name' and 'depends_on' keys.

    Returns:
        Ordered list of resource names.

    Raises:
        ValueError: If circular dependencies are detected.
    """
    # Build adjacency graph
    graph: Dict[str, Set[str]] = {}
    all_names: Set[str] = set()

    for resource in resources:
        name = resource["name"]
        all_names.add(name)
        deps = resource.get("depends_on", [])
        graph[name] = set(deps)

    # Topological sort (Kahn's algorithm)
    in_degree: Dict[str, int] = {name: 0 for name in all_names}
    for name, deps in graph.items():
        for dep in deps:
            if dep in in_degree:
                in_degree[name] = in_degree.get(name, 0) + 1

    # Actually we need to count incoming edges properly
    in_degree = {name: 0 for name in all_names}
    for name, deps in graph.items():
        for dep in deps:
            if dep in all_names:
                in_degree[name] += 1

    queue = [name for name, degree in in_degree.items() if degree == 0]
    ordered: List[str] = []

    while queue:
        queue.sort()
        node = queue.pop(0)
        ordered.append(node)

        # Find nodes that depend on this one
        for name, deps in graph.items():
            if node in deps:
                in_degree[name] -= 1
                if in_degree[name] == 0:
                    queue.append(name)

    if len(ordered) != len(all_names):
        remaining = all_names - set(ordered)
        raise ValueError(f"Circular dependency detected involving: {remaining}")

    logger.info("Dependency order: %s", ordered)
    return ordered


def detect_circular_dependencies(resources: List[Dict[str, Any]]) -> List[List[str]]:
    """Detect circular dependencies among resources.

    Args:
        resources: List of resource dicts with 'name' and 'depends_on' keys.

    Returns:
        List of cycles found (each cycle is a list of resource names).
    """
    graph: Dict[str, Set[str]] = {}
    for resource in resources:
        name = resource["name"]
        deps = resource.get("depends_on", [])
        graph[name] = set(deps)

    cycles: List[List[str]] = []
    visited: Set[str] = set()
    rec_stack: Set[str] = set()

    def _dfs(node: str, path: List[str]) -> None:
        visited.add(node)
        rec_stack.add(node)
        path.append(node)

        for neighbor in graph.get(node, set()):
            if neighbor not in visited:
                _dfs(neighbor, path)
            elif neighbor in rec_stack:
                # Found a cycle
                cycle_start = path.index(neighbor)
                cycle = path[cycle_start:] + [neighbor]
                cycles.append(cycle)

        path.pop()
        rec_stack.discard(node)

    for node in graph:
        if node not in visited:
            _dfs(node, [])

    if cycles:
        logger.warning("Detected %d circular dependencies", len(cycles))
    return cycles
