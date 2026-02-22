"""Tests for cost estimation, optimization, and forecasting."""

from template_iac_ai_pipeline.cost.estimator import (
    estimate_ec2,
    estimate_elb,
    estimate_resources,
    estimate_s3,
    format_cost_estimate,
)
from template_iac_ai_pipeline.cost.forecast import generate_forecast
from template_iac_ai_pipeline.cost.optimizer import analyze_optimization


def test_estimate_ec2():
    """Test EC2 cost estimation."""
    cost = estimate_ec2("web", instance_type="t3.micro")
    assert cost.hourly > 0
    assert cost.monthly > 0
    assert cost.yearly > cost.monthly


def test_estimate_s3():
    """Test S3 cost estimation."""
    cost = estimate_s3("data", storage_gb=100)
    assert cost.monthly > 0


def test_estimate_elb():
    """Test ELB cost estimation."""
    cost = estimate_elb("lb")
    assert cost.hourly > 0


def test_estimate_resources():
    """Test aggregate resource cost estimation."""
    resources = [
        {"resource_type": "aws_instance", "name": "web", "properties": {"instance_type": "t3.micro"}},
        {"resource_type": "aws_s3_bucket", "name": "data", "properties": {"storage_gb": 50}},
    ]
    estimate = estimate_resources(resources)
    assert len(estimate.resources) == 2
    assert estimate.total_monthly > 0


def test_estimate_unknown_resource():
    """Test that unknown resource types are silently skipped."""
    resources = [
        {"resource_type": "aws_unknown", "name": "mystery", "properties": {}},
    ]
    estimate = estimate_resources(resources)
    assert len(estimate.resources) == 0


def test_format_cost_estimate():
    """Test cost estimate report formatting."""
    resources = [
        {"resource_type": "aws_instance", "name": "web", "properties": {"instance_type": "t3.micro"}},
    ]
    estimate = estimate_resources(resources)
    report = format_cost_estimate(estimate)
    assert "Monthly" in report
    assert "Yearly" in report


def test_optimization_recommendations():
    """Test cost optimization analysis."""
    resources = [
        {"resource_type": "aws_instance", "name": "web", "properties": {"instance_type": "t3.xlarge"}},
    ]
    estimate = estimate_resources(resources)
    report = analyze_optimization(estimate)
    assert len(report.recommendations) > 0
    # Should have right-size, spot, and reserved recommendations
    categories = {r.category for r in report.recommendations}
    assert "right_size" in categories
    assert "spot" in categories
    assert "reserved" in categories


def test_forecast_basic():
    """Test basic cost forecasting."""
    resources = [
        {"resource_type": "aws_instance", "name": "web", "properties": {"instance_type": "t3.micro"}},
    ]
    estimate = estimate_resources(resources)
    forecast = generate_forecast(estimate, growth_rate=0.05, horizon_months=12)
    assert len(forecast.projections) == 12
    # With positive growth, month 12 should cost more than month 1
    assert forecast.projections[-1].projected_monthly > forecast.projections[0].projected_monthly


def test_forecast_budget_alert():
    """Test budget alerting in forecast."""
    resources = [
        {"resource_type": "aws_instance", "name": "web", "properties": {"instance_type": "t3.micro"}},
    ]
    estimate = estimate_resources(resources)
    # Set budget very low to trigger alerts
    forecast = generate_forecast(estimate, growth_rate=0.10, horizon_months=12, budget_monthly=0.01)
    assert len(forecast.alerts) > 0
