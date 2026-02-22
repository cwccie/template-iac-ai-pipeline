"""Auto-remediation suggestions for security findings."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from template_iac_ai_pipeline.security.scanner import Finding, ScanResult

logger = logging.getLogger(__name__)


@dataclass
class RemediationAction:
    """A specific remediation action for a finding."""

    finding: Finding
    action: str
    patch: Optional[str] = None
    confidence: str = "high"  # high, medium, low


# ---------------------------------------------------------------------------
# Remediation patches
# ---------------------------------------------------------------------------

REMEDIATION_PATCHES: Dict[str, Dict[str, Any]] = {
    "SEC001": {
        "search": r'acl\s*=\s*"public-read(?:-write)?"',
        "replace": 'acl = "private"',
        "action": "Changed bucket ACL from public to private.",
    },
    "SEC003": {
        "append_after": r'(resource\s+"aws_s3_bucket"\s+"\w+"\s*\{)',
        "block": '''
resource "aws_s3_bucket_server_side_encryption_configuration" "default" {
  bucket = aws_s3_bucket.this.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}''',
        "action": "Added S3 server-side encryption configuration.",
    },
    "SEC006": {
        "append_after": r'(resource\s+"aws_s3_bucket"\s+"\w+"\s*\{)',
        "block": '''
resource "aws_s3_bucket_versioning" "default" {
  bucket = aws_s3_bucket.this.id

  versioning_configuration {
    status = "Enabled"
  }
}''',
        "action": "Added S3 bucket versioning configuration.",
    },
    "SEC007": {
        "search": r'associate_public_ip_address\s*=\s*true',
        "replace": "associate_public_ip_address = false",
        "action": "Disabled public IP association on instance.",
    },
    "SEC009": {
        "append_inside": r'(resource\s+"aws_instance"\s+"\w+"\s*\{)',
        "block": '''
  root_block_device {
    encrypted = true
  }''',
        "action": "Added encrypted root block device.",
    },
    "SEC013": {
        "search": r'publicly_accessible\s*=\s*true',
        "replace": "publicly_accessible = false",
        "action": "Disabled public accessibility on RDS instance.",
    },
}


def suggest_remediation(result: ScanResult) -> List[RemediationAction]:
    """Generate remediation actions for scan findings.

    Args:
        result: ScanResult containing findings to remediate.

    Returns:
        List of RemediationAction with suggested fixes.
    """
    actions: List[RemediationAction] = []

    for finding in result.findings:
        patch_info = REMEDIATION_PATCHES.get(finding.rule_id)
        if patch_info:
            action = RemediationAction(
                finding=finding,
                action=patch_info["action"],
                patch=patch_info.get("replace") or patch_info.get("block"),
                confidence="high" if "search" in patch_info else "medium",
            )
        else:
            action = RemediationAction(
                finding=finding,
                action=finding.remediation,
                confidence="low",
            )
        actions.append(action)
        logger.debug("Remediation for %s: %s", finding.rule_id, action.action)

    logger.info("Generated %d remediation actions", len(actions))
    return actions


def apply_patches(content: str, result: ScanResult) -> str:
    """Apply auto-remediation patches to IaC content.

    Only applies patches with high-confidence search/replace patterns.

    Args:
        content: Original IaC content.
        result: ScanResult with findings to patch.

    Returns:
        Patched IaC content.
    """
    patched = content

    for finding in result.findings:
        patch_info = REMEDIATION_PATCHES.get(finding.rule_id)
        if not patch_info:
            continue

        if "search" in patch_info and "replace" in patch_info:
            patched = re.sub(patch_info["search"], patch_info["replace"], patched)
            logger.info("Applied patch for %s", finding.rule_id)

    return patched


def format_remediation_report(actions: List[RemediationAction]) -> str:
    """Format remediation actions as a human-readable report.

    Args:
        actions: List of RemediationAction to format.

    Returns:
        Formatted string report.
    """
    lines = ["Remediation Report", "=" * 60, ""]

    for action in actions:
        severity_tag = action.finding.severity.value.upper()
        lines.append(f"[{severity_tag}] {action.finding.rule_id}: {action.finding.description}")
        lines.append(f"  Action: {action.action}")
        lines.append(f"  Confidence: {action.confidence}")
        if action.patch:
            lines.append(f"  Patch preview: {action.patch[:80]}...")
        lines.append("")

    return "\n".join(lines)
