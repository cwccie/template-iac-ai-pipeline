"""Drift reconciliation: generate plans to fix detected drift."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List

from template_iac_ai_pipeline.drift.detector import DriftReport, ResourceDrift

logger = logging.getLogger(__name__)


class ReconciliationClass(str, Enum):
    """Classification of drift reconciliation safety."""

    SAFE_TO_FIX = "safe_to_fix"
    NEEDS_REVIEW = "needs_review"
    MANUAL_ONLY = "manual_only"


@dataclass
class ReconciliationStep:
    """A single step in a reconciliation plan."""

    resource_type: str
    resource_name: str
    action: str  # update, create, remove, no_action
    classification: ReconciliationClass
    description: str
    changes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ReconciliationPlan:
    """Complete reconciliation plan."""

    steps: List[ReconciliationStep] = field(default_factory=list)

    @property
    def safe_count(self) -> int:
        return sum(1 for s in self.steps if s.classification == ReconciliationClass.SAFE_TO_FIX)

    @property
    def review_count(self) -> int:
        return sum(1 for s in self.steps if s.classification == ReconciliationClass.NEEDS_REVIEW)

    @property
    def manual_count(self) -> int:
        return sum(1 for s in self.steps if s.classification == ReconciliationClass.MANUAL_ONLY)


# Fields that are safe to auto-reconcile
SAFE_FIELDS = {"tags", "description", "metadata", "labels", "name"}

# Fields requiring review before reconciliation
REVIEW_FIELDS = {"instance_type", "ami", "cidr_block", "port", "protocol"}

# Fields that must be handled manually
MANUAL_FIELDS = {"vpc_id", "subnet_id", "availability_zone", "region"}


def generate_reconciliation_plan(report: DriftReport) -> ReconciliationPlan:
    """Generate a reconciliation plan from a drift report.

    Classifies each drifted resource as safe_to_fix, needs_review,
    or manual_only based on the drifted fields.

    Args:
        report: DriftReport with detected drift.

    Returns:
        ReconciliationPlan with classified steps.
    """
    plan = ReconciliationPlan()

    for drift in report.drifted_resources:
        step = _classify_drift(drift)
        plan.steps.append(step)
        logger.info(
            "Reconciliation step: %s.%s -> %s (%s)",
            drift.resource_type, drift.resource_name,
            step.action, step.classification.value,
        )

    logger.info(
        "Reconciliation plan: %d safe, %d review, %d manual",
        plan.safe_count, plan.review_count, plan.manual_count,
    )
    return plan


def _classify_drift(drift: ResourceDrift) -> ReconciliationStep:
    """Classify a single resource drift into a reconciliation step."""
    if drift.status == "missing":
        return ReconciliationStep(
            resource_type=drift.resource_type,
            resource_name=drift.resource_name,
            action="create",
            classification=ReconciliationClass.NEEDS_REVIEW,
            description=f"Resource {drift.resource_type}.{drift.resource_name} is missing from actual state.",
        )

    if drift.status == "extra":
        return ReconciliationStep(
            resource_type=drift.resource_type,
            resource_name=drift.resource_name,
            action="remove",
            classification=ReconciliationClass.MANUAL_ONLY,
            description=f"Resource {drift.resource_type}.{drift.resource_name} exists but is not in intended state.",
        )

    # Modified: classify based on drifted fields
    field_names = {fd.field_name.split(".")[-1] for fd in drift.drifted_fields}

    if field_names & MANUAL_FIELDS:
        classification = ReconciliationClass.MANUAL_ONLY
    elif field_names & REVIEW_FIELDS:
        classification = ReconciliationClass.NEEDS_REVIEW
    else:
        classification = ReconciliationClass.SAFE_TO_FIX

    changes = {
        fd.field_name: {"from": fd.actual_value, "to": fd.intended_value}
        for fd in drift.drifted_fields
    }

    return ReconciliationStep(
        resource_type=drift.resource_type,
        resource_name=drift.resource_name,
        action="update",
        classification=classification,
        description=f"Update {len(drift.drifted_fields)} drifted field(s).",
        changes=changes,
    )


def format_reconciliation_plan(plan: ReconciliationPlan) -> str:
    """Format a reconciliation plan as a human-readable report.

    Args:
        plan: ReconciliationPlan to format.

    Returns:
        Formatted string report.
    """
    lines = ["Reconciliation Plan", "=" * 60]
    lines.append(f"Safe to fix: {plan.safe_count}")
    lines.append(f"Needs review: {plan.review_count}")
    lines.append(f"Manual only: {plan.manual_count}")
    lines.append("")

    for step in plan.steps:
        tag = step.classification.value.upper().replace("_", " ")
        lines.append(f"[{tag}] {step.action.upper()} {step.resource_type}.{step.resource_name}")
        lines.append(f"  {step.description}")
        for field_name, change in step.changes.items():
            lines.append(f"  {field_name}: {change['from']!r} -> {change['to']!r}")
        lines.append("")

    return "\n".join(lines)
