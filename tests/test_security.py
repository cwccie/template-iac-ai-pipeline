"""Tests for security scanner and rules."""


from template_iac_ai_pipeline.security.remediation import apply_patches, suggest_remediation
from template_iac_ai_pipeline.security.rules import Severity, get_all_rules, get_rule_by_id
from template_iac_ai_pipeline.security.scanner import format_findings, scan_content


def test_rules_count():
    """Test that we have 15+ built-in rules."""
    rules = get_all_rules()
    assert len(rules) >= 15


def test_get_rule_by_id():
    """Test rule lookup by ID."""
    rule = get_rule_by_id("SEC001")
    assert rule is not None
    assert rule.severity == Severity.CRITICAL


def test_get_rule_not_found():
    """Test rule lookup for non-existent ID."""
    rule = get_rule_by_id("NONEXISTENT")
    assert rule is None


def test_scan_public_s3():
    """Test detection of public S3 bucket."""
    content = '''
resource "aws_s3_bucket" "bad" {
  bucket = "my-public-bucket"
  acl    = "public-read"
}
'''
    result = scan_content(content)
    assert not result.passed
    sec001_findings = [f for f in result.findings if f.rule_id == "SEC001"]
    assert len(sec001_findings) >= 1


def test_scan_open_security_group():
    """Test detection of open security group on sensitive port."""
    content = '''
resource "aws_security_group" "bad" {
  name = "open-sg"

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
'''
    result = scan_content(content)
    sec002_findings = [f for f in result.findings if f.rule_id == "SEC002"]
    assert len(sec002_findings) >= 1


def test_scan_hardcoded_secret():
    """Test detection of hardcoded secrets."""
    content = '''
resource "aws_instance" "bad" {
  ami           = "ami-12345"
  instance_type = "t3.micro"
  password      = "supersecretpassword123"
}
'''
    result = scan_content(content)
    sec005_findings = [f for f in result.findings if f.rule_id == "SEC005"]
    assert len(sec005_findings) >= 1


def test_scan_clean_content():
    """Test that clean content passes with no critical/high findings."""
    content = '''
provider "aws" {
  region = "us-east-1"
}
'''
    result = scan_content(content)
    assert result.passed


def test_format_findings():
    """Test that findings format as readable text."""
    content = '''
resource "aws_s3_bucket" "bad" {
  acl = "public-read"
}
'''
    result = scan_content(content)
    report = format_findings(result)
    assert "FAILED" in report
    assert "SEC001" in report


def test_remediation_suggestions():
    """Test remediation suggestion generation."""
    content = '''
resource "aws_s3_bucket" "bad" {
  acl = "public-read"
}
'''
    result = scan_content(content)
    actions = suggest_remediation(result)
    assert len(actions) > 0


def test_apply_patches():
    """Test that patches fix known issues."""
    content = 'acl = "public-read"'
    result = scan_content(content)
    patched = apply_patches(content, result)
    assert 'acl = "private"' in patched
