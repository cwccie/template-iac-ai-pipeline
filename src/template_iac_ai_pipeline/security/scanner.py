"""Security scanner for IaC files."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from template_iac_ai_pipeline.security.rules import BUILTIN_RULES, SecurityRule, Severity

logger = logging.getLogger(__name__)


@dataclass
class Finding:
    """A single security finding."""

    rule_id: str
    description: str
    severity: Severity
    detail: str
    remediation: str
    file_path: Optional[str] = None
    line_pattern: Optional[str] = None


@dataclass
class ScanResult:
    """Results of a security scan."""

    file_path: Optional[str]
    findings: List[Finding] = field(default_factory=list)
    passed: bool = True

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.CRITICAL)

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == Severity.HIGH)

    @property
    def summary(self) -> Dict[str, Any]:
        return {
            "file": self.file_path,
            "total_findings": len(self.findings),
            "critical": self.critical_count,
            "high": self.high_count,
            "passed": self.passed,
        }


def scan_content(
    content: str,
    file_path: Optional[str] = None,
    rules: Optional[List[SecurityRule]] = None,
    severity_threshold: Severity = Severity.LOW,
) -> ScanResult:
    """Scan IaC content against security rules.

    Args:
        content: The IaC file content to scan.
        file_path: Optional path for reporting.
        rules: List of rules to check. Defaults to all built-in rules.
        severity_threshold: Minimum severity to include in results.

    Returns:
        ScanResult with all findings.
    """
    if rules is None:
        rules = BUILTIN_RULES

    severity_order = {Severity.LOW: 0, Severity.MEDIUM: 1, Severity.HIGH: 2, Severity.CRITICAL: 3}
    threshold_val = severity_order[severity_threshold]

    result = ScanResult(file_path=file_path)

    for rule in rules:
        if severity_order[rule.severity] < threshold_val:
            continue

        try:
            violations = rule.check(content)
        except Exception:
            logger.exception("Error running rule %s", rule.rule_id)
            continue

        for violation in violations:
            finding = Finding(
                rule_id=rule.rule_id,
                description=rule.description,
                severity=rule.severity,
                detail=violation.get("detail", ""),
                remediation=rule.remediation,
                file_path=file_path,
                line_pattern=violation.get("line_pattern"),
            )
            result.findings.append(finding)
            logger.debug("Finding: %s - %s", rule.rule_id, violation.get("detail"))

    if result.critical_count > 0 or result.high_count > 0:
        result.passed = False

    logger.info(
        "Scan complete: %d findings (%d critical, %d high)",
        len(result.findings),
        result.critical_count,
        result.high_count,
    )
    return result


def scan_file(
    file_path: str,
    rules: Optional[List[SecurityRule]] = None,
    severity_threshold: Severity = Severity.LOW,
) -> ScanResult:
    """Scan an IaC file against security rules.

    Args:
        file_path: Path to the IaC file.
        rules: Optional list of rules to check.
        severity_threshold: Minimum severity to include.

    Returns:
        ScanResult with findings.
    """
    with open(file_path, "r") as fh:
        content = fh.read()
    return scan_content(content, file_path=file_path, rules=rules, severity_threshold=severity_threshold)


def format_findings(result: ScanResult) -> str:
    """Format scan results as a human-readable report.

    Args:
        result: ScanResult to format.

    Returns:
        Formatted string report.
    """
    lines = []
    lines.append(f"Security Scan Report: {result.file_path or 'inline'}")
    lines.append("=" * 60)
    lines.append(f"Status: {'PASSED' if result.passed else 'FAILED'}")
    lines.append(f"Total findings: {len(result.findings)}")
    lines.append(f"  Critical: {result.critical_count}")
    lines.append(f"  High: {result.high_count}")
    lines.append("")

    for finding in result.findings:
        lines.append(f"[{finding.severity.value.upper()}] {finding.rule_id}: {finding.description}")
        lines.append(f"  Detail: {finding.detail}")
        lines.append(f"  Fix: {finding.remediation}")
        lines.append("")

    return "\n".join(lines)
