"""Drift detection: compare intended state vs. actual state."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


@dataclass
class FieldDrift:
    """A single field-level drift."""

    field_name: str
    intended_value: Any
    actual_value: Any


@dataclass
class ResourceDrift:
    """Drift detected for a single resource."""

    resource_type: str
    resource_name: str
    drifted_fields: List[FieldDrift] = field(default_factory=list)
    status: str = "modified"  # modified, missing, extra

    @property
    def drift_count(self) -> int:
        return len(self.drifted_fields)


@dataclass
class DriftReport:
    """Complete drift detection report."""

    drifted_resources: List[ResourceDrift] = field(default_factory=list)
    total_resources_checked: int = 0
    clean_resources: int = 0

    @property
    def has_drift(self) -> bool:
        return len(self.drifted_resources) > 0

    @property
    def summary(self) -> Dict[str, Any]:
        return {
            "total_checked": self.total_resources_checked,
            "drifted": len(self.drifted_resources),
            "clean": self.clean_resources,
            "has_drift": self.has_drift,
        }


def detect_drift(
    intended_state: Dict[str, Any],
    actual_state: Dict[str, Any],
) -> DriftReport:
    """Compare intended state against actual state and report drift.

    Both states should be dictionaries mapping resource identifiers
    (e.g. "aws_instance.web") to their property dictionaries.

    Args:
        intended_state: Dictionary of intended resource configurations.
        actual_state: Dictionary of actual resource configurations.

    Returns:
        DriftReport with field-level diffs.
    """
    report = DriftReport()
    all_keys = set(intended_state.keys()) | set(actual_state.keys())
    report.total_resources_checked = len(all_keys)

    for resource_id in sorted(all_keys):
        parts = resource_id.split(".", 1)
        resource_type = parts[0] if len(parts) > 0 else "unknown"
        resource_name = parts[1] if len(parts) > 1 else resource_id

        if resource_id not in actual_state:
            report.drifted_resources.append(
                ResourceDrift(
                    resource_type=resource_type,
                    resource_name=resource_name,
                    status="missing",
                )
            )
            logger.info("Resource missing from actual state: %s", resource_id)
            continue

        if resource_id not in intended_state:
            report.drifted_resources.append(
                ResourceDrift(
                    resource_type=resource_type,
                    resource_name=resource_name,
                    status="extra",
                )
            )
            logger.info("Extra resource in actual state: %s", resource_id)
            continue

        intended_props = intended_state[resource_id]
        actual_props = actual_state[resource_id]
        drifted_fields = _compare_properties(intended_props, actual_props)

        if drifted_fields:
            report.drifted_resources.append(
                ResourceDrift(
                    resource_type=resource_type,
                    resource_name=resource_name,
                    drifted_fields=drifted_fields,
                    status="modified",
                )
            )
            logger.info("Drift detected in %s: %d fields", resource_id, len(drifted_fields))
        else:
            report.clean_resources += 1

    logger.info(
        "Drift report: %d/%d resources drifted",
        len(report.drifted_resources),
        report.total_resources_checked,
    )
    return report


def _compare_properties(
    intended: Dict[str, Any],
    actual: Dict[str, Any],
    prefix: str = "",
) -> List[FieldDrift]:
    """Recursively compare property dictionaries."""
    drifts: List[FieldDrift] = []
    all_keys = set(intended.keys()) | set(actual.keys())

    for key in sorted(all_keys):
        field_name = f"{prefix}{key}" if not prefix else f"{prefix}.{key}"
        intended_val = intended.get(key)
        actual_val = actual.get(key)

        if intended_val == actual_val:
            continue

        if isinstance(intended_val, dict) and isinstance(actual_val, dict):
            drifts.extend(_compare_properties(intended_val, actual_val, field_name))
        else:
            drifts.append(FieldDrift(
                field_name=field_name,
                intended_value=intended_val,
                actual_value=actual_val,
            ))

    return drifts


def format_drift_report(report: DriftReport) -> str:
    """Format a drift report as a human-readable string.

    Args:
        report: DriftReport to format.

    Returns:
        Formatted report string.
    """
    lines = ["Drift Detection Report", "=" * 60]
    lines.append(f"Resources checked: {report.total_resources_checked}")
    lines.append(f"Clean: {report.clean_resources}")
    lines.append(f"Drifted: {len(report.drifted_resources)}")
    lines.append("")

    for drift in report.drifted_resources:
        lines.append(f"[{drift.status.upper()}] {drift.resource_type}.{drift.resource_name}")
        for fd in drift.drifted_fields:
            lines.append(f"  {fd.field_name}: {fd.intended_value!r} -> {fd.actual_value!r}")
        lines.append("")

    return "\n".join(lines)
