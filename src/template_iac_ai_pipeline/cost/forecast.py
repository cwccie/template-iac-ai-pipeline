"""Cost forecasting and budget alerting."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

from template_iac_ai_pipeline.cost.estimator import CostEstimate

logger = logging.getLogger(__name__)


@dataclass
class ForecastPoint:
    """A single point in a cost forecast."""

    month: int
    projected_monthly: float
    cumulative: float


@dataclass
class BudgetAlert:
    """A budget threshold alert."""

    alert_type: str  # warning, critical, exceeded
    message: str
    projected_cost: float
    budget: float
    percentage: float


@dataclass
class CostForecast:
    """Cost forecast over a time horizon."""

    current_monthly: float
    growth_rate: float  # monthly growth rate as decimal (e.g. 0.05 = 5%)
    horizon_months: int
    projections: List[ForecastPoint] = field(default_factory=list)
    alerts: List[BudgetAlert] = field(default_factory=list)

    @property
    def projected_yearly(self) -> float:
        if self.projections:
            return sum(p.projected_monthly for p in self.projections[:12])
        return self.current_monthly * 12


def generate_forecast(
    estimate: CostEstimate,
    growth_rate: float = 0.05,
    horizon_months: int = 12,
    budget_monthly: Optional[float] = None,
) -> CostForecast:
    """Generate a cost forecast based on current estimate and growth rate.

    Args:
        estimate: Current CostEstimate.
        growth_rate: Monthly growth rate (e.g. 0.05 = 5% monthly growth).
        horizon_months: Number of months to forecast.
        budget_monthly: Optional monthly budget for alerting.

    Returns:
        CostForecast with projections and budget alerts.
    """
    current = estimate.total_monthly
    forecast = CostForecast(
        current_monthly=current,
        growth_rate=growth_rate,
        horizon_months=horizon_months,
    )

    cumulative = 0.0
    for month in range(1, horizon_months + 1):
        projected = current * ((1 + growth_rate) ** month)
        cumulative += projected
        forecast.projections.append(ForecastPoint(
            month=month,
            projected_monthly=round(projected, 2),
            cumulative=round(cumulative, 2),
        ))

    # Budget alerting
    if budget_monthly is not None:
        _check_budget(forecast, budget_monthly)

    logger.info(
        "Forecast: $%.2f/mo current, %.1f%% growth, $%.2f projected at month %d",
        current,
        growth_rate * 100,
        forecast.projections[-1].projected_monthly if forecast.projections else current,
        horizon_months,
    )
    return forecast


def _check_budget(forecast: CostForecast, budget: float) -> None:
    """Check forecast projections against budget and generate alerts."""
    for point in forecast.projections:
        pct = (point.projected_monthly / budget) * 100 if budget > 0 else 0

        if pct >= 100 and not any(a.alert_type == "exceeded" for a in forecast.alerts):
            forecast.alerts.append(BudgetAlert(
                alert_type="exceeded",
                message=f"Budget exceeded at month {point.month}: ${point.projected_monthly:.2f} vs ${budget:.2f} budget.",
                projected_cost=point.projected_monthly,
                budget=budget,
                percentage=round(pct, 1),
            ))
        elif pct >= 80 and not any(a.alert_type in ("warning", "critical", "exceeded") for a in forecast.alerts):
            forecast.alerts.append(BudgetAlert(
                alert_type="warning",
                message=f"Approaching budget at month {point.month}: ${point.projected_monthly:.2f} ({pct:.0f}% of budget).",
                projected_cost=point.projected_monthly,
                budget=budget,
                percentage=round(pct, 1),
            ))
        elif pct >= 90 and not any(a.alert_type in ("critical", "exceeded") for a in forecast.alerts):
            forecast.alerts.append(BudgetAlert(
                alert_type="critical",
                message=f"Near budget limit at month {point.month}: ${point.projected_monthly:.2f} ({pct:.0f}% of budget).",
                projected_cost=point.projected_monthly,
                budget=budget,
                percentage=round(pct, 1),
            ))


def format_forecast(forecast: CostForecast) -> str:
    """Format cost forecast as a human-readable report.

    Args:
        forecast: CostForecast to format.

    Returns:
        Formatted string report.
    """
    lines = ["Cost Forecast Report", "=" * 60]
    lines.append(f"Current monthly: ${forecast.current_monthly:.2f}")
    lines.append(f"Growth rate: {forecast.growth_rate * 100:.1f}% per month")
    lines.append(f"Horizon: {forecast.horizon_months} months")
    lines.append("")

    lines.append("Month | Projected Monthly | Cumulative")
    lines.append("-" * 45)
    for point in forecast.projections:
        lines.append(f"  {point.month:3d}  | ${point.projected_monthly:>14.2f} | ${point.cumulative:>12.2f}")

    if forecast.alerts:
        lines.append("")
        lines.append("Budget Alerts:")
        for alert in forecast.alerts:
            lines.append(f"  [{alert.alert_type.upper()}] {alert.message}")

    lines.append("")
    lines.append(f"Projected yearly spend: ${forecast.projected_yearly:.2f}")

    return "\n".join(lines)
