"""Cost optimization: identify savings opportunities."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List

from template_iac_ai_pipeline.cost.estimator import EC2_PRICING, CostEstimate, ResourceCost

logger = logging.getLogger(__name__)


@dataclass
class Recommendation:
    """A cost optimization recommendation."""

    resource_type: str
    resource_name: str
    category: str  # right_size, spot, reserved, cleanup
    description: str
    estimated_savings_monthly: float = 0.0
    confidence: str = "medium"


@dataclass
class OptimizationReport:
    """Complete optimization analysis."""

    recommendations: List[Recommendation] = field(default_factory=list)

    @property
    def total_potential_savings(self) -> float:
        return sum(r.estimated_savings_monthly for r in self.recommendations)


# Right-sizing: map instance types to smaller alternatives
RIGHT_SIZE_MAP: Dict[str, str] = {
    "t3.2xlarge": "t3.xlarge",
    "t3.xlarge": "t3.large",
    "t3.large": "t3.medium",
    "m5.2xlarge": "m5.xlarge",
    "m5.xlarge": "m5.large",
    "c5.2xlarge": "c5.xlarge",
    "c5.xlarge": "c5.large",
    "r5.xlarge": "r5.large",
}

# Spot discount: typical 60-70% savings
SPOT_DISCOUNT = 0.65

# Reserved instance discount: typical 30-40% savings (1-year, no upfront)
RESERVED_DISCOUNT = 0.35


def analyze_optimization(estimate: CostEstimate) -> OptimizationReport:
    """Analyze cost estimate for optimization opportunities.

    Identifies:
    - Right-sizing candidates (over-provisioned instances)
    - Spot instance candidates (non-critical workloads)
    - Reserved instance savings (steady-state workloads)

    Args:
        estimate: CostEstimate to analyze.

    Returns:
        OptimizationReport with recommendations.
    """
    report = OptimizationReport()

    for cost in estimate.resources:
        if cost.resource_type == "aws_instance":
            _analyze_ec2(cost, report)
        elif cost.resource_type == "aws_db_instance":
            _analyze_rds(cost, report)
        elif cost.resource_type == "aws_s3_bucket":
            _analyze_s3(cost, report)

    logger.info(
        "Optimization analysis: %d recommendations, potential savings $%.2f/mo",
        len(report.recommendations),
        report.total_potential_savings,
    )
    return report


def _analyze_ec2(cost: ResourceCost, report: OptimizationReport) -> None:
    """Analyze EC2 instance for optimization opportunities."""
    instance_type = cost.details.get("instance_type", "")

    # Right-sizing
    smaller = RIGHT_SIZE_MAP.get(instance_type)
    if smaller:
        smaller_hourly = EC2_PRICING.get(smaller, 0)
        current_hourly = EC2_PRICING.get(instance_type, 0)
        savings = (current_hourly - smaller_hourly) * 730
        report.recommendations.append(Recommendation(
            resource_type=cost.resource_type,
            resource_name=cost.resource_name,
            category="right_size",
            description=f"Consider downsizing from {instance_type} to {smaller}.",
            estimated_savings_monthly=round(savings, 2),
            confidence="medium",
        ))

    # Spot instance
    report.recommendations.append(Recommendation(
        resource_type=cost.resource_type,
        resource_name=cost.resource_name,
        category="spot",
        description=f"Use spot instances for {cost.resource_name} if fault-tolerant.",
        estimated_savings_monthly=round(cost.monthly * SPOT_DISCOUNT, 2),
        confidence="low",
    ))

    # Reserved instance
    report.recommendations.append(Recommendation(
        resource_type=cost.resource_type,
        resource_name=cost.resource_name,
        category="reserved",
        description=f"Purchase 1-year reserved instance for {instance_type} if steady-state.",
        estimated_savings_monthly=round(cost.monthly * RESERVED_DISCOUNT, 2),
        confidence="high",
    ))


def _analyze_rds(cost: ResourceCost, report: OptimizationReport) -> None:
    """Analyze RDS instance for optimization opportunities."""
    if cost.details.get("multi_az"):
        report.recommendations.append(Recommendation(
            resource_type=cost.resource_type,
            resource_name=cost.resource_name,
            category="right_size",
            description="Evaluate if Multi-AZ is required for non-production environments.",
            estimated_savings_monthly=round(cost.monthly * 0.5, 2),
            confidence="medium",
        ))

    report.recommendations.append(Recommendation(
        resource_type=cost.resource_type,
        resource_name=cost.resource_name,
        category="reserved",
        description="Purchase reserved DB instance for steady-state databases.",
        estimated_savings_monthly=round(cost.monthly * RESERVED_DISCOUNT, 2),
        confidence="high",
    ))


def _analyze_s3(cost: ResourceCost, report: OptimizationReport) -> None:
    """Analyze S3 bucket for optimization opportunities."""
    storage_gb = cost.details.get("storage_gb", 0)
    if storage_gb > 100:
        report.recommendations.append(Recommendation(
            resource_type=cost.resource_type,
            resource_name=cost.resource_name,
            category="cleanup",
            description="Enable S3 lifecycle policies to transition old objects to Glacier.",
            estimated_savings_monthly=round(cost.monthly * 0.6, 2),
            confidence="medium",
        ))


def format_optimization_report(report: OptimizationReport) -> str:
    """Format optimization report as a human-readable string."""
    lines = ["Cost Optimization Report", "=" * 60]
    lines.append(f"Recommendations: {len(report.recommendations)}")
    lines.append(f"Potential savings: ${report.total_potential_savings:.2f}/mo")
    lines.append("")

    for rec in report.recommendations:
        lines.append(f"[{rec.category.upper()}] {rec.resource_type}.{rec.resource_name}")
        lines.append(f"  {rec.description}")
        lines.append(f"  Estimated savings: ${rec.estimated_savings_monthly:.2f}/mo ({rec.confidence} confidence)")
        lines.append("")

    return "\n".join(lines)
