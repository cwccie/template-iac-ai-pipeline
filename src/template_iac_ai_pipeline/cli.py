"""Click CLI entry point for the IaC pipeline."""

from __future__ import annotations

import json
import logging
import sys

import click

from template_iac_ai_pipeline import __version__

logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version=__version__)
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging.")
def cli(verbose: bool) -> None:
    """AI-enhanced Infrastructure-as-Code pipeline."""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )


@cli.command()
@click.option("--intent", "-i", required=True, help="Natural language intent string.")
@click.option("--format", "-f", "output_format", type=click.Choice(["terraform", "ansible"]), default="terraform", help="Output format.")
@click.option("--output", "-o", type=click.Path(), default=None, help="Output file path.")
def generate(intent: str, output_format: str, output: str | None) -> None:
    """Generate IaC from natural language intent."""
    from template_iac_ai_pipeline.generation.intent_parser import parse_intent

    spec = parse_intent(intent)

    if not spec.resources:
        click.echo("No resources identified from the provided intent.", err=True)
        sys.exit(1)

    if output_format == "terraform":
        from template_iac_ai_pipeline.generation.terraform import generate_from_intent
        result = generate_from_intent(spec)
    else:
        from template_iac_ai_pipeline.generation.ansible import generate_from_intent as ansible_gen
        result = ansible_gen(spec)

    if output:
        with open(output, "w") as fh:
            fh.write(result)
        click.echo(f"Generated {output_format} written to {output}")
    else:
        click.echo(result)


@cli.command()
@click.option("--file", "-f", "file_path", required=True, type=click.Path(exists=True), help="IaC file to scan.")
@click.option("--severity", "-s", type=click.Choice(["low", "medium", "high", "critical"]), default="low", help="Minimum severity threshold.")
@click.option("--json-output", is_flag=True, help="Output results as JSON.")
def scan(file_path: str, severity: str, json_output: bool) -> None:
    """Security scan IaC files."""
    from template_iac_ai_pipeline.security.rules import Severity
    from template_iac_ai_pipeline.security.scanner import format_findings, scan_file

    severity_map = {
        "low": Severity.LOW,
        "medium": Severity.MEDIUM,
        "high": Severity.HIGH,
        "critical": Severity.CRITICAL,
    }

    result = scan_file(file_path, severity_threshold=severity_map[severity])

    if json_output:
        click.echo(json.dumps(result.summary, indent=2))
    else:
        click.echo(format_findings(result))

    if not result.passed:
        sys.exit(1)


@cli.command()
@click.option("--intended", required=True, type=click.Path(exists=True), help="Intended state file (JSON).")
@click.option("--actual", required=True, type=click.Path(exists=True), help="Actual state file (JSON).")
@click.option("--json-output", is_flag=True, help="Output results as JSON.")
def drift(intended: str, actual: str, json_output: bool) -> None:
    """Detect configuration drift."""
    from template_iac_ai_pipeline.drift.detector import detect_drift, format_drift_report

    with open(intended) as fh:
        intended_state = json.load(fh)
    with open(actual) as fh:
        actual_state = json.load(fh)

    report = detect_drift(intended_state, actual_state)

    if json_output:
        click.echo(json.dumps(report.summary, indent=2))
    else:
        click.echo(format_drift_report(report))

    if report.has_drift:
        sys.exit(1)


@cli.command()
@click.option("--file", "-f", "file_path", type=click.Path(exists=True), help="IaC file to estimate costs for.")
@click.option("--intent", "-i", help="Natural language intent for cost estimation.")
@click.option("--budget", "-b", type=float, default=None, help="Monthly budget for alerting.")
@click.option("--forecast-months", type=int, default=12, help="Forecast horizon in months.")
@click.option("--json-output", is_flag=True, help="Output results as JSON.")
def cost(file_path: str | None, intent: str | None, budget: float | None, forecast_months: int, json_output: bool) -> None:
    """Estimate infrastructure costs."""
    from template_iac_ai_pipeline.cost.estimator import estimate_resources, format_cost_estimate
    from template_iac_ai_pipeline.cost.forecast import format_forecast, generate_forecast

    if intent:
        from template_iac_ai_pipeline.generation.intent_parser import parse_intent
        spec = parse_intent(intent)
        resources = [
            {"resource_type": r.resource_type, "name": r.name, "properties": r.properties}
            for r in spec.resources
        ]
    elif file_path:
        # Simple extraction from file (placeholder)
        click.echo("File-based cost estimation requires parsed resource list.", err=True)
        sys.exit(1)
    else:
        click.echo("Provide either --file or --intent.", err=True)
        sys.exit(1)

    estimate = estimate_resources(resources)

    if budget or forecast_months != 12:
        forecast = generate_forecast(estimate, horizon_months=forecast_months, budget_monthly=budget)
        if json_output:
            click.echo(json.dumps({"estimate": estimate.summary, "projected_yearly": forecast.projected_yearly}, indent=2))
        else:
            click.echo(format_cost_estimate(estimate))
            click.echo("")
            click.echo(format_forecast(forecast))
    else:
        if json_output:
            click.echo(json.dumps(estimate.summary, indent=2))
        else:
            click.echo(format_cost_estimate(estimate))


@cli.command()
@click.option("--intent", "-i", required=True, help="Natural language intent.")
@click.option("--auto-approve", is_flag=True, help="Auto-approve the apply stage.")
@click.option("--max-cost", type=float, default=None, help="Maximum monthly cost limit.")
@click.option("--skip-scan", is_flag=True, help="Skip security scan gate.")
def pipeline(intent: str, auto_approve: bool, max_cost: float | None, skip_scan: bool) -> None:
    """Run the full IaC pipeline."""
    from template_iac_ai_pipeline.pipeline.workflow import PipelineConfig, run_pipeline

    config = PipelineConfig(
        require_scan_pass=not skip_scan,
        max_monthly_cost=max_cost,
        auto_approve=auto_approve,
    )

    result = run_pipeline(intent, config)

    for stage in result.stages:
        status_marker = "PASS" if stage.status.value == "passed" else stage.status.value.upper()
        click.echo(f"[{status_marker}] {stage.stage}")
        if stage.error:
            click.echo(f"  Error: {stage.error}")

    click.echo("")
    if result.success:
        click.echo("Pipeline completed successfully.")
    else:
        click.echo("Pipeline failed.")
        sys.exit(1)


@cli.command()
@click.option("--file", "-f", "file_path", required=True, type=click.Path(exists=True), help="IaC file to validate.")
@click.option("--format", "file_format", type=click.Choice(["hcl", "yaml", "auto"]), default="auto", help="File format.")
def validate(file_path: str, file_format: str) -> None:
    """Validate IaC file syntax."""
    from template_iac_ai_pipeline.pipeline.validator import validate_hcl_syntax, validate_yaml_syntax

    with open(file_path) as fh:
        content = fh.read()

    if file_format == "auto":
        if file_path.endswith((".yml", ".yaml")):
            file_format = "yaml"
        else:
            file_format = "hcl"

    if file_format == "yaml":
        result = validate_yaml_syntax(content)
    else:
        result = validate_hcl_syntax(content)

    if result.valid:
        click.echo(f"Validation PASSED for {file_path}")
    else:
        click.echo(f"Validation FAILED for {file_path}")

    for error in result.errors:
        click.echo(f"  ERROR: {error}")
    for warning in result.warnings:
        click.echo(f"  WARNING: {warning}")

    if not result.valid:
        sys.exit(1)
