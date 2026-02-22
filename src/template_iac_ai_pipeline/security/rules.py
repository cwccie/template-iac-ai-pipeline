"""Security rule definitions for IaC scanning."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List

logger = logging.getLogger(__name__)


class Severity(str, Enum):
    """Severity levels for security findings."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass
class SecurityRule:
    """Definition of a single security rule."""

    rule_id: str
    description: str
    severity: Severity
    check: Callable[[str], List[Dict[str, Any]]]
    remediation: str
    resource_types: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Check functions
# ---------------------------------------------------------------------------


def check_public_s3(content: str) -> List[Dict[str, Any]]:
    """Check for public S3 bucket ACLs."""
    findings = []
    if re.search(r'acl\s*=\s*"public-read"', content):
        findings.append({"detail": "S3 bucket has public-read ACL", "line_pattern": 'acl = "public-read"'})
    if re.search(r'acl\s*=\s*"public-read-write"', content):
        findings.append({"detail": "S3 bucket has public-read-write ACL", "line_pattern": 'acl = "public-read-write"'})
    return findings


def check_open_security_group(content: str) -> List[Dict[str, Any]]:
    """Check for security groups open to 0.0.0.0/0 on sensitive ports."""
    findings = []
    # Look for ingress blocks with 0.0.0.0/0
    ingress_blocks = re.findall(r'ingress\s*\{[^}]*\}', content, re.DOTALL)
    for block in ingress_blocks:
        if '0.0.0.0/0' in block:
            port_match = re.search(r'(?:from_port|to_port)\s*=\s*(\d+)', block)
            port = int(port_match.group(1)) if port_match else None
            sensitive_ports = {22, 3389, 3306, 5432, 1433, 6379, 27017}
            if port in sensitive_ports:
                findings.append({
                    "detail": f"Security group allows 0.0.0.0/0 on port {port}",
                    "line_pattern": "0.0.0.0/0",
                })
            elif port is None:
                findings.append({
                    "detail": "Security group allows 0.0.0.0/0 ingress",
                    "line_pattern": "0.0.0.0/0",
                })
    return findings


def check_encryption_required(content: str) -> List[Dict[str, Any]]:
    """Check that encryption is enabled for storage resources."""
    findings = []
    # Check S3 buckets
    if 'aws_s3_bucket' in content and 'server_side_encryption' not in content:
        findings.append({"detail": "S3 bucket missing server-side encryption configuration"})
    # Check EBS volumes
    if 'aws_ebs_volume' in content and 'encrypted' not in content:
        findings.append({"detail": "EBS volume missing encryption"})
    # Check RDS
    if 'aws_db_instance' in content and 'storage_encrypted' not in content:
        findings.append({"detail": "RDS instance missing storage encryption"})
    return findings


def check_logging_enabled(content: str) -> List[Dict[str, Any]]:
    """Check that logging is enabled for applicable resources."""
    findings = []
    if 'aws_s3_bucket' in content and 'logging' not in content:
        findings.append({"detail": "S3 bucket missing access logging configuration"})
    if 'aws_lb' in content and 'access_logs' not in content:
        findings.append({"detail": "Load balancer missing access logs configuration"})
    return findings


def check_hardcoded_secrets(content: str) -> List[Dict[str, Any]]:
    """Check for hardcoded secrets in IaC files."""
    findings = []
    secret_patterns = [
        (r'(?:password|passwd|secret)\s*=\s*"[^"]{8,}"', "Possible hardcoded password"),
        (r'(?:access_key|aws_access_key_id)\s*=\s*"AKIA[A-Z0-9]{16}"', "Hardcoded AWS access key"),
        (r'(?:secret_key|aws_secret_access_key)\s*=\s*"[A-Za-z0-9/+=]{40}"', "Hardcoded AWS secret key"),
        (r'(?:api_key|apikey)\s*=\s*"[A-Za-z0-9]{20,}"', "Possible hardcoded API key"),
    ]
    for pattern, detail in secret_patterns:
        if re.search(pattern, content, re.IGNORECASE):
            findings.append({"detail": detail, "line_pattern": pattern})
    return findings


def check_versioning_enabled(content: str) -> List[Dict[str, Any]]:
    """Check that S3 bucket versioning is enabled."""
    findings = []
    if 'aws_s3_bucket' in content and 'versioning' not in content:
        findings.append({"detail": "S3 bucket missing versioning configuration"})
    return findings


def check_public_ip(content: str) -> List[Dict[str, Any]]:
    """Check for instances with public IP association."""
    findings = []
    if re.search(r'associate_public_ip_address\s*=\s*true', content):
        findings.append({"detail": "EC2 instance has public IP association enabled"})
    return findings


def check_mfa_delete(content: str) -> List[Dict[str, Any]]:
    """Check that MFA delete is considered for S3 buckets."""
    findings = []
    if 'aws_s3_bucket' in content and 'mfa_delete' not in content:
        findings.append({"detail": "S3 bucket does not enforce MFA delete"})
    return findings


def check_root_block_encryption(content: str) -> List[Dict[str, Any]]:
    """Check that EC2 root block devices are encrypted."""
    findings = []
    if 'aws_instance' in content:
        if 'root_block_device' not in content or 'encrypted' not in content:
            findings.append({"detail": "EC2 instance root block device may not be encrypted"})
    return findings


def check_iam_policy_wildcard(content: str) -> List[Dict[str, Any]]:
    """Check for IAM policies with wildcard actions."""
    findings = []
    if re.search(r'"Action"\s*:\s*"\*"', content) or re.search(r'"Action"\s*:\s*\["\*"\]', content):
        findings.append({"detail": "IAM policy uses wildcard (*) actions"})
    return findings


def check_default_vpc(content: str) -> List[Dict[str, Any]]:
    """Check for use of default VPC."""
    findings = []
    if re.search(r'aws_default_vpc', content):
        findings.append({"detail": "Using default VPC is not recommended"})
    return findings


def check_http_listener(content: str) -> List[Dict[str, Any]]:
    """Check for HTTP (non-HTTPS) listeners on load balancers."""
    findings = []
    if re.search(r'protocol\s*=\s*"HTTP"', content) and 'aws_lb_listener' in content:
        findings.append({"detail": "Load balancer listener using HTTP instead of HTTPS"})
    return findings


def check_rds_public(content: str) -> List[Dict[str, Any]]:
    """Check for publicly accessible RDS instances."""
    findings = []
    if re.search(r'publicly_accessible\s*=\s*true', content):
        findings.append({"detail": "RDS instance is publicly accessible"})
    return findings


def check_backup_enabled(content: str) -> List[Dict[str, Any]]:
    """Check for backup configuration on databases."""
    findings = []
    if 'aws_db_instance' in content and 'backup_retention_period' not in content:
        findings.append({"detail": "RDS instance missing backup retention period"})
    return findings


def check_flow_logs(content: str) -> List[Dict[str, Any]]:
    """Check that VPC flow logs are enabled."""
    findings = []
    if 'aws_vpc' in content and 'aws_flow_log' not in content:
        findings.append({"detail": "VPC missing flow logs configuration"})
    return findings


# ---------------------------------------------------------------------------
# Rule registry
# ---------------------------------------------------------------------------

BUILTIN_RULES: List[SecurityRule] = [
    SecurityRule("SEC001", "No public S3 bucket ACLs", Severity.CRITICAL, check_public_s3, "Remove public ACL; use bucket policy with explicit access grants.", ["aws_s3_bucket"]),
    SecurityRule("SEC002", "No open security groups on sensitive ports", Severity.CRITICAL, check_open_security_group, "Restrict ingress CIDR to specific IP ranges.", ["aws_security_group"]),
    SecurityRule("SEC003", "Encryption required for storage", Severity.HIGH, check_encryption_required, "Add server_side_encryption_configuration block.", ["aws_s3_bucket", "aws_ebs_volume", "aws_db_instance"]),
    SecurityRule("SEC004", "Access logging required", Severity.MEDIUM, check_logging_enabled, "Add logging block to the resource.", ["aws_s3_bucket", "aws_lb"]),
    SecurityRule("SEC005", "No hardcoded secrets", Severity.CRITICAL, check_hardcoded_secrets, "Use variables, SSM parameters, or Secrets Manager.", []),
    SecurityRule("SEC006", "S3 versioning required", Severity.MEDIUM, check_versioning_enabled, "Add versioning { enabled = true } block.", ["aws_s3_bucket"]),
    SecurityRule("SEC007", "Avoid public IP on instances", Severity.MEDIUM, check_public_ip, "Set associate_public_ip_address = false; use NAT gateway.", ["aws_instance"]),
    SecurityRule("SEC008", "S3 MFA delete recommended", Severity.LOW, check_mfa_delete, "Enable MFA delete in versioning configuration.", ["aws_s3_bucket"]),
    SecurityRule("SEC009", "EC2 root volume encryption", Severity.HIGH, check_root_block_encryption, "Add root_block_device { encrypted = true }.", ["aws_instance"]),
    SecurityRule("SEC010", "No IAM wildcard actions", Severity.CRITICAL, check_iam_policy_wildcard, "Specify explicit actions instead of *.", ["aws_iam_policy"]),
    SecurityRule("SEC011", "Avoid default VPC", Severity.MEDIUM, check_default_vpc, "Create a custom VPC with proper CIDR planning.", ["aws_default_vpc"]),
    SecurityRule("SEC012", "HTTPS required for listeners", Severity.HIGH, check_http_listener, "Use protocol = HTTPS with a valid SSL certificate.", ["aws_lb_listener"]),
    SecurityRule("SEC013", "No public RDS instances", Severity.CRITICAL, check_rds_public, "Set publicly_accessible = false.", ["aws_db_instance"]),
    SecurityRule("SEC014", "Database backups required", Severity.HIGH, check_backup_enabled, "Set backup_retention_period >= 7.", ["aws_db_instance"]),
    SecurityRule("SEC015", "VPC flow logs required", Severity.MEDIUM, check_flow_logs, "Create aws_flow_log resource for the VPC.", ["aws_vpc"]),
]


def get_all_rules() -> List[SecurityRule]:
    """Return all built-in security rules."""
    return list(BUILTIN_RULES)


def get_rule_by_id(rule_id: str) -> SecurityRule | None:
    """Look up a rule by its ID."""
    for rule in BUILTIN_RULES:
        if rule.rule_id == rule_id:
            return rule
    return None
