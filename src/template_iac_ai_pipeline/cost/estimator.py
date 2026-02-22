"""Cost estimation for AWS infrastructure resources."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Simplified AWS pricing tables (USD/hour)
# ---------------------------------------------------------------------------

EC2_PRICING: Dict[str, float] = {
    "t3.nano": 0.0052,
    "t3.micro": 0.0104,
    "t3.small": 0.0208,
    "t3.medium": 0.0416,
    "t3.large": 0.0832,
    "t3.xlarge": 0.1664,
    "t3.2xlarge": 0.3328,
    "m5.large": 0.096,
    "m5.xlarge": 0.192,
    "m5.2xlarge": 0.384,
    "c5.large": 0.085,
    "c5.xlarge": 0.170,
    "c5.2xlarge": 0.340,
    "r5.large": 0.126,
    "r5.xlarge": 0.252,
}

RDS_PRICING: Dict[str, float] = {
    "db.t3.micro": 0.017,
    "db.t3.small": 0.034,
    "db.t3.medium": 0.068,
    "db.m5.large": 0.171,
    "db.m5.xlarge": 0.342,
    "db.r5.large": 0.240,
}

# S3: USD per GB per month
S3_PRICING = {
    "storage_per_gb": 0.023,
    "requests_per_1000_get": 0.0004,
    "requests_per_1000_put": 0.005,
}

# ELB: USD per hour + per LCU-hour
ELB_PRICING = {
    "hourly": 0.0225,
    "lcu_hour": 0.008,
}

# Lambda: per request + per GB-second
LAMBDA_PRICING = {
    "per_request": 0.0000002,
    "per_gb_second": 0.0000166667,
}

HOURS_PER_MONTH = 730
MONTHS_PER_YEAR = 12


@dataclass
class ResourceCost:
    """Cost estimate for a single resource."""

    resource_type: str
    resource_name: str
    hourly: float = 0.0
    monthly: float = 0.0
    yearly: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CostEstimate:
    """Aggregate cost estimate for all resources."""

    resources: List[ResourceCost] = field(default_factory=list)

    @property
    def total_hourly(self) -> float:
        return sum(r.hourly for r in self.resources)

    @property
    def total_monthly(self) -> float:
        return sum(r.monthly for r in self.resources)

    @property
    def total_yearly(self) -> float:
        return sum(r.yearly for r in self.resources)

    @property
    def summary(self) -> Dict[str, Any]:
        return {
            "resource_count": len(self.resources),
            "hourly": round(self.total_hourly, 4),
            "monthly": round(self.total_monthly, 2),
            "yearly": round(self.total_yearly, 2),
        }


def estimate_ec2(name: str, instance_type: str = "t3.micro", count: int = 1) -> ResourceCost:
    """Estimate cost for EC2 instances.

    Args:
        name: Resource name.
        instance_type: EC2 instance type.
        count: Number of instances.

    Returns:
        ResourceCost with hourly/monthly/yearly estimates.
    """
    hourly_rate = EC2_PRICING.get(instance_type, 0.0104)
    hourly = hourly_rate * count
    monthly = hourly * HOURS_PER_MONTH
    yearly = monthly * MONTHS_PER_YEAR

    return ResourceCost(
        resource_type="aws_instance",
        resource_name=name,
        hourly=hourly,
        monthly=monthly,
        yearly=yearly,
        details={"instance_type": instance_type, "count": count, "hourly_rate": hourly_rate},
    )


def estimate_rds(name: str, instance_class: str = "db.t3.micro", multi_az: bool = False) -> ResourceCost:
    """Estimate cost for RDS instances."""
    hourly_rate = RDS_PRICING.get(instance_class, 0.017)
    multiplier = 2.0 if multi_az else 1.0
    hourly = hourly_rate * multiplier
    monthly = hourly * HOURS_PER_MONTH
    yearly = monthly * MONTHS_PER_YEAR

    return ResourceCost(
        resource_type="aws_db_instance",
        resource_name=name,
        hourly=hourly,
        monthly=monthly,
        yearly=yearly,
        details={"instance_class": instance_class, "multi_az": multi_az},
    )


def estimate_s3(name: str, storage_gb: float = 10.0) -> ResourceCost:
    """Estimate cost for S3 buckets."""
    monthly = storage_gb * S3_PRICING["storage_per_gb"]
    yearly = monthly * MONTHS_PER_YEAR
    hourly = monthly / HOURS_PER_MONTH

    return ResourceCost(
        resource_type="aws_s3_bucket",
        resource_name=name,
        hourly=hourly,
        monthly=monthly,
        yearly=yearly,
        details={"storage_gb": storage_gb},
    )


def estimate_elb(name: str) -> ResourceCost:
    """Estimate cost for Elastic Load Balancers."""
    hourly = ELB_PRICING["hourly"]
    monthly = hourly * HOURS_PER_MONTH
    yearly = monthly * MONTHS_PER_YEAR

    return ResourceCost(
        resource_type="aws_lb",
        resource_name=name,
        hourly=hourly,
        monthly=monthly,
        yearly=yearly,
        details={"type": "application"},
    )


def estimate_lambda(
    name: str,
    requests_per_month: int = 1_000_000,
    avg_duration_ms: int = 200,
    memory_mb: int = 128,
) -> ResourceCost:
    """Estimate cost for Lambda functions."""
    request_cost = requests_per_month * LAMBDA_PRICING["per_request"]
    gb_seconds = requests_per_month * (avg_duration_ms / 1000.0) * (memory_mb / 1024.0)
    compute_cost = gb_seconds * LAMBDA_PRICING["per_gb_second"]
    monthly = request_cost + compute_cost
    yearly = monthly * MONTHS_PER_YEAR
    hourly = monthly / HOURS_PER_MONTH

    return ResourceCost(
        resource_type="aws_lambda_function",
        resource_name=name,
        hourly=hourly,
        monthly=monthly,
        yearly=yearly,
        details={"requests_per_month": requests_per_month, "avg_duration_ms": avg_duration_ms, "memory_mb": memory_mb},
    )


ESTIMATORS = {
    "aws_instance": lambda name, props: estimate_ec2(name, props.get("instance_type", "t3.micro")),
    "aws_db_instance": lambda name, props: estimate_rds(name, props.get("instance_class", "db.t3.micro")),
    "aws_s3_bucket": lambda name, props: estimate_s3(name, props.get("storage_gb", 10.0)),
    "aws_lb": lambda name, props: estimate_elb(name),
    "aws_lambda_function": lambda name, props: estimate_lambda(name),
}


def estimate_resources(resources: List[Dict[str, Any]]) -> CostEstimate:
    """Estimate costs for a list of resources.

    Each resource dict should have: resource_type, name, and optionally properties.

    Args:
        resources: List of resource dictionaries.

    Returns:
        CostEstimate with per-resource and total costs.
    """
    estimate = CostEstimate()

    for resource in resources:
        rtype = resource.get("resource_type", "")
        name = resource.get("name", "unnamed")
        props = resource.get("properties", {})

        estimator = ESTIMATORS.get(rtype)
        if estimator:
            cost = estimator(name, props)
            estimate.resources.append(cost)
            logger.info("Estimated %s.%s: $%.2f/mo", rtype, name, cost.monthly)
        else:
            logger.debug("No pricing data for resource type: %s", rtype)

    logger.info(
        "Total estimate: $%.2f/mo ($%.2f/yr) across %d resources",
        estimate.total_monthly,
        estimate.total_yearly,
        len(estimate.resources),
    )
    return estimate


def format_cost_estimate(estimate: CostEstimate) -> str:
    """Format cost estimate as a human-readable report.

    Args:
        estimate: CostEstimate to format.

    Returns:
        Formatted string report.
    """
    lines = ["Cost Estimation Report", "=" * 60]

    for cost in estimate.resources:
        lines.append(f"{cost.resource_type}.{cost.resource_name}")
        lines.append(f"  Hourly:  ${cost.hourly:.4f}")
        lines.append(f"  Monthly: ${cost.monthly:.2f}")
        lines.append(f"  Yearly:  ${cost.yearly:.2f}")
        lines.append("")

    lines.append("-" * 60)
    lines.append(f"Total Hourly:  ${estimate.total_hourly:.4f}")
    lines.append(f"Total Monthly: ${estimate.total_monthly:.2f}")
    lines.append(f"Total Yearly:  ${estimate.total_yearly:.2f}")

    return "\n".join(lines)
