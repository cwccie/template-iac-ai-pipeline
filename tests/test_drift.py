"""Tests for drift detection and reconciliation."""

from template_iac_ai_pipeline.drift.detector import detect_drift, format_drift_report
from template_iac_ai_pipeline.drift.monitor import MonitorState, check_drift, get_monitor_summary
from template_iac_ai_pipeline.drift.reconciler import (
    generate_reconciliation_plan,
)


def test_detect_no_drift():
    """Test drift detection with identical states."""
    state = {"aws_instance.web": {"instance_type": "t3.micro", "ami": "ami-123"}}
    report = detect_drift(state, state)
    assert not report.has_drift
    assert report.clean_resources == 1


def test_detect_modified_resource():
    """Test drift detection with modified resource."""
    intended = {"aws_instance.web": {"instance_type": "t3.micro"}}
    actual = {"aws_instance.web": {"instance_type": "t3.large"}}
    report = detect_drift(intended, actual)
    assert report.has_drift
    assert len(report.drifted_resources) == 1
    assert report.drifted_resources[0].status == "modified"
    assert report.drifted_resources[0].drifted_fields[0].field_name == "instance_type"


def test_detect_missing_resource():
    """Test drift detection with missing resource."""
    intended = {"aws_instance.web": {"instance_type": "t3.micro"}}
    actual = {}
    report = detect_drift(intended, actual)
    assert report.has_drift
    assert report.drifted_resources[0].status == "missing"


def test_detect_extra_resource():
    """Test drift detection with extra resource in actual state."""
    intended = {}
    actual = {"aws_instance.rogue": {"instance_type": "m5.xlarge"}}
    report = detect_drift(intended, actual)
    assert report.has_drift
    assert report.drifted_resources[0].status == "extra"


def test_reconciliation_safe_fields():
    """Test that tag-only drift is classified as safe to fix."""
    intended = {"aws_instance.web": {"tags": {"env": "prod"}, "instance_type": "t3.micro"}}
    actual = {"aws_instance.web": {"tags": {"env": "staging"}, "instance_type": "t3.micro"}}
    report = detect_drift(intended, actual)
    plan = generate_reconciliation_plan(report)
    assert plan.safe_count == 1


def test_reconciliation_needs_review():
    """Test that instance_type drift needs review."""
    intended = {"aws_instance.web": {"instance_type": "t3.micro"}}
    actual = {"aws_instance.web": {"instance_type": "t3.large"}}
    report = detect_drift(intended, actual)
    plan = generate_reconciliation_plan(report)
    assert plan.review_count == 1


def test_reconciliation_manual_only():
    """Test that VPC ID drift is manual only."""
    intended = {"aws_instance.web": {"vpc_id": "vpc-123"}}
    actual = {"aws_instance.web": {"vpc_id": "vpc-456"}}
    report = detect_drift(intended, actual)
    plan = generate_reconciliation_plan(report)
    assert plan.manual_count == 1


def test_monitor_state():
    """Test drift monitor state tracking."""
    monitor = MonitorState()
    intended = {"aws_instance.web": {"instance_type": "t3.micro"}}
    actual = {"aws_instance.web": {"instance_type": "t3.large"}}

    check_drift(intended, actual, monitor)
    assert monitor.total_checks == 1
    assert len(monitor.events) == 1

    summary = get_monitor_summary(monitor)
    assert summary["total_checks"] == 1


def test_format_drift_report():
    """Test drift report formatting."""
    intended = {"aws_instance.web": {"instance_type": "t3.micro"}}
    actual = {"aws_instance.web": {"instance_type": "t3.large"}}
    report = detect_drift(intended, actual)
    text = format_drift_report(report)
    assert "MODIFIED" in text
    assert "instance_type" in text
