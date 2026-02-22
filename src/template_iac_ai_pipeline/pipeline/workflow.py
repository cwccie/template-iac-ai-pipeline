"""IaC pipeline workflow: intent -> generate -> scan -> estimate -> plan -> apply."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from template_iac_ai_pipeline.cost.estimator import estimate_resources
from template_iac_ai_pipeline.generation.intent_parser import parse_intent
from template_iac_ai_pipeline.generation.terraform import generate_from_intent as tf_generate
from template_iac_ai_pipeline.pipeline.validator import validate_hcl_syntax
from template_iac_ai_pipeline.security.scanner import scan_content

logger = logging.getLogger(__name__)


class StageStatus(str, Enum):
    """Status of a pipeline stage."""

    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass
class StageResult:
    """Result of a single pipeline stage."""

    stage: str
    status: StageStatus
    data: Any = None
    error: Optional[str] = None


@dataclass
class PipelineResult:
    """Complete pipeline execution result."""

    stages: List[StageResult] = field(default_factory=list)
    success: bool = True

    @property
    def summary(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "stages": {s.stage: s.status.value for s in self.stages},
        }

    def get_stage(self, name: str) -> Optional[StageResult]:
        for stage in self.stages:
            if stage.stage == name:
                return stage
        return None


@dataclass
class PipelineConfig:
    """Configuration for pipeline execution."""

    require_scan_pass: bool = True
    max_monthly_cost: Optional[float] = None
    auto_approve: bool = False
    output_format: str = "terraform"


def run_pipeline(
    intent: str,
    config: Optional[PipelineConfig] = None,
) -> PipelineResult:
    """Execute the full IaC pipeline.

    Stages:
    1. Parse intent
    2. Generate IaC
    3. Validate syntax
    4. Security scan
    5. Cost estimate
    6. Plan (mock)
    7. Apply (mock, requires approval)

    Args:
        intent: Natural language intent string.
        config: Optional pipeline configuration.

    Returns:
        PipelineResult with all stage results.
    """
    if config is None:
        config = PipelineConfig()

    result = PipelineResult()

    # Stage 1: Parse intent
    logger.info("Stage 1: Parsing intent")
    try:
        intent_spec = parse_intent(intent)
        if not intent_spec.resources:
            result.stages.append(StageResult(
                stage="parse",
                status=StageStatus.FAILED,
                error="No resources identified from intent.",
            ))
            result.success = False
            return result
        result.stages.append(StageResult(
            stage="parse",
            status=StageStatus.PASSED,
            data=intent_spec,
        ))
    except Exception as exc:
        result.stages.append(StageResult(
            stage="parse",
            status=StageStatus.FAILED,
            error=str(exc),
        ))
        result.success = False
        return result

    # Stage 2: Generate IaC
    logger.info("Stage 2: Generating IaC")
    try:
        iac_content = tf_generate(intent_spec)
        result.stages.append(StageResult(
            stage="generate",
            status=StageStatus.PASSED,
            data=iac_content,
        ))
    except Exception as exc:
        result.stages.append(StageResult(
            stage="generate",
            status=StageStatus.FAILED,
            error=str(exc),
        ))
        result.success = False
        return result

    # Stage 3: Validate syntax
    logger.info("Stage 3: Validating syntax")
    validation = validate_hcl_syntax(iac_content)
    if not validation.valid:
        result.stages.append(StageResult(
            stage="validate",
            status=StageStatus.FAILED,
            data=validation,
            error="; ".join(validation.errors),
        ))
        result.success = False
        return result
    result.stages.append(StageResult(
        stage="validate",
        status=StageStatus.PASSED,
        data=validation,
    ))

    # Stage 4: Security scan
    logger.info("Stage 4: Security scanning")
    scan_result = scan_content(iac_content)
    if config.require_scan_pass and not scan_result.passed:
        result.stages.append(StageResult(
            stage="scan",
            status=StageStatus.FAILED,
            data=scan_result,
            error=f"{scan_result.critical_count} critical, {scan_result.high_count} high findings.",
        ))
        result.success = False
        return result
    result.stages.append(StageResult(
        stage="scan",
        status=StageStatus.PASSED if scan_result.passed else StageStatus.FAILED,
        data=scan_result,
    ))

    # Stage 5: Cost estimate
    logger.info("Stage 5: Estimating costs")
    resources_for_cost = [
        {"resource_type": r.resource_type, "name": r.name, "properties": r.properties}
        for r in intent_spec.resources
    ]
    cost_estimate = estimate_resources(resources_for_cost)
    if config.max_monthly_cost and cost_estimate.total_monthly > config.max_monthly_cost:
        result.stages.append(StageResult(
            stage="cost",
            status=StageStatus.FAILED,
            data=cost_estimate,
            error=f"Estimated cost ${cost_estimate.total_monthly:.2f}/mo exceeds limit ${config.max_monthly_cost:.2f}/mo.",
        ))
        result.success = False
        return result
    result.stages.append(StageResult(
        stage="cost",
        status=StageStatus.PASSED,
        data=cost_estimate,
    ))

    # Stage 6: Plan (mock)
    logger.info("Stage 6: Planning")
    plan_data = {
        "resources_to_create": len(intent_spec.resources),
        "resources_to_modify": 0,
        "resources_to_destroy": 0,
    }
    result.stages.append(StageResult(
        stage="plan",
        status=StageStatus.PASSED,
        data=plan_data,
    ))

    # Stage 7: Apply (mock)
    logger.info("Stage 7: Apply")
    if config.auto_approve:
        result.stages.append(StageResult(
            stage="apply",
            status=StageStatus.PASSED,
            data={"applied": True, "resources_created": len(intent_spec.resources)},
        ))
    else:
        result.stages.append(StageResult(
            stage="apply",
            status=StageStatus.SKIPPED,
            data={"reason": "Auto-approve not enabled. Requires manual approval."},
        ))

    logger.info("Pipeline complete: success=%s", result.success)
    return result
