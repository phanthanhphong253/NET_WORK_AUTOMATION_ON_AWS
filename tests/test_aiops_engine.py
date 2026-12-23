"""
Unit tests for AIOps Engine: Collector, CIS Analyzer, Gemini Generator,
GitHub PR Dispatcher, and Lambda Handler.
Zero external test dependencies (uses standard unittest and unittest.mock).
"""

import base64
import io
import json
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

# Provide default AWS region for boto3 in tests if none configured in environment
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-southeast-1")

# Ensure src/lambda_aiops is on python path when running from tests/
SRC_PATH = Path(__file__).resolve().parent.parent / "src" / "lambda_aiops"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

# Provide minimal stubs when running in zero-dependency CI without boto3 installed
try:
    import boto3  # noqa: F401
    import botocore.exceptions  # noqa: F401
except ModuleNotFoundError:
    import types

    sys.modules.setdefault("boto3", MagicMock())
    _botocore_exc = types.ModuleType("botocore.exceptions")

    class ClientError(Exception):
        def __init__(self, error_response=None, operation_name=""):
            error_response = error_response or {}
            msg = error_response.get("Error", {}).get("Message", "") if isinstance(error_response, dict) else str(error_response)
            super().__init__(msg)
            self.response = error_response
            self.operation_name = operation_name

    _botocore_exc.ClientError = ClientError
    _botocore = types.ModuleType("botocore")
    _botocore.exceptions = _botocore_exc
    sys.modules.setdefault("botocore", _botocore)
    sys.modules.setdefault("botocore.exceptions", _botocore_exc)

from analyzer import CISSecurityAnalyzer  # noqa: E402
from collector import AWSResourceCollector  # noqa: E402
from generator import GeminiRemediationGenerator  # noqa: E402
from github_client import GitHubPRDispatcher  # noqa: E402
import lambda_function  # noqa: E402

SAMPLE_SECURITY_TF_VULN = """resource "aws_security_group" "web_sg" {
  name   = "web-server-sg"
  vpc_id = aws_vpc.main_network.id

  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
"""

SAMPLE_SECURITY_TF_CLEAN = """resource "aws_security_group" "web_sg" {
  name   = "web-server-sg"
  vpc_id = aws_vpc.main_network.id

  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
"""


def _mock_http_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestCISSecurityAnalyzer(unittest.TestCase):
    def setUp(self):
        self.analyzer = CISSecurityAnalyzer()

    def test_detect_port_22_ssh_violation(self):
        sample_sgs = [
            {
                "GroupId": "sg-0123456789abcdef0",
                "GroupName": "web-exposed-ssh-sg",
                "VpcId": "vpc-0a1b2c3d4e5f6g7h8",
                "IpPermissions": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 22,
                        "ToPort": 22,
                        "IpRanges": [
                            {"CidrIp": "0.0.0.0/0", "Description": "SSH anywhere"}
                        ],
                        "Ipv6Ranges": [],
                    }
                ],
            }
        ]

        violations = self.analyzer.analyze_security_groups(sample_sgs)
        self.assertEqual(len(violations), 1)
        v = violations[0]
        self.assertEqual(v["resource_id"], "sg-0123456789abcdef0")
        self.assertEqual(v["violating_port"], 22)
        self.assertEqual(v["severity"], "CRITICAL")
        self.assertEqual(v["recommended_action"], "REVOKE_INGRESS_AND_MIGRATE_TO_SSM")

    def test_detect_port_range_overlap(self):
        sample_sgs = [
            {
                "GroupId": "sg-wide-range",
                "GroupName": "wide-open-sg",
                "VpcId": "vpc-test",
                "IpPermissions": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 20,
                        "ToPort": 25,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                        "Ipv6Ranges": [],
                    }
                ],
            }
        ]
        violations = self.analyzer.analyze_security_groups(sample_sgs)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 22)

    def test_web_sg_allows_only_https_443_and_blocks_http_80(self):
        sample_sgs = [
            {
                "GroupId": "sg-web-safe",
                "GroupName": "web-server-sg",
                "VpcId": "vpc-test",
                "IpPermissions": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 80,
                        "ToPort": 80,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                        "Ipv6Ranges": [],
                    },
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 443,
                        "ToPort": 443,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                        "Ipv6Ranges": [],
                    },
                ],
            }
        ]
        violations = self.analyzer.analyze_security_groups(sample_sgs)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 80)


class TestAWSResourceCollector(unittest.TestCase):
    def test_get_security_groups_with_vpc_filter(self):
        mock_ec2 = MagicMock()
        mock_paginator = MagicMock()
        mock_ec2.get_paginator.return_value = mock_paginator
        mock_paginator.paginate.return_value = [
            {"SecurityGroups": [{"GroupId": "sg-1", "VpcId": "vpc-1"}]}
        ]

        collector = AWSResourceCollector(ec2_client=mock_ec2)
        sgs = collector.get_security_groups(vpc_id="vpc-1")

        self.assertEqual(len(sgs), 1)
        self.assertEqual(sgs[0]["GroupId"], "sg-1")
        mock_ec2.get_paginator.assert_called_with("describe_security_groups")


class TestGeminiRemediationGenerator(unittest.TestCase):
    @patch("generator.urllib.request.urlopen")
    def test_generate_iac_fix_success(self, mock_urlopen):
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.return_value = {"Parameter": {"Value": "fake-gemini-key"}}

        llm_json = {
            "has_code_fix": True,
            "patched_hcl": SAMPLE_SECURITY_TF_CLEAN,
            "pr_title": "[AIOps-AutoFix] Thu hồi cổng nhạy cảm 0.0.0.0/0 và bảo vệ máy chủ qua AWS SSM",
            "explanation_markdown": "Đã gỡ rule port 22 và chuyển sang SSM.",
        }
        mock_urlopen.return_value = _mock_http_response(
            {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_json)}]}}]}
        )

        gen = GeminiRemediationGenerator(ssm_client=mock_ssm, model="gemini-2.5-flash")
        result = gen.generate_remediation(
            violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
            current_tf_content=SAMPLE_SECURITY_TF_VULN,
        )

        self.assertTrue(result["has_code_fix"])
        self.assertIn("80", result["patched_hcl"])
        self.assertNotIn("from_port   = 22", result["patched_hcl"])
        mock_ssm.get_parameter.assert_called_once_with(
            Name="/aiops/llm_key", WithDecryption=True
        )

    @patch("generator.urllib.request.urlopen")
    def test_generate_drift_only_when_iac_clean(self, mock_urlopen):
        llm_json = {
            "has_code_fix": False,
            "patched_hcl": "",
            "pr_title": "[AIOps-AutoFix] Phát hiện Runtime Drift",
            "explanation_markdown": "File security.tf đã sạch, đây là Out-of-Band Drift.",
        }
        mock_urlopen.return_value = _mock_http_response(
            {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_json)}]}}]}
        )

        gen = GeminiRemediationGenerator(api_key="direct-key")
        result = gen.generate_remediation(
            violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
            current_tf_content=SAMPLE_SECURITY_TF_CLEAN,
        )

        self.assertFalse(result["has_code_fix"])
        self.assertEqual(result["patched_hcl"], "")

    @patch("generator.urllib.request.urlopen")
    def test_reject_invalid_empty_patch_when_fix_flagged(self, mock_urlopen):
        llm_json = {
            "has_code_fix": True,
            "patched_hcl": "",
            "pr_title": "Bad",
            "explanation_markdown": "Empty patch",
        }
        mock_urlopen.return_value = _mock_http_response(
            {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_json)}]}}]}
        )

        gen = GeminiRemediationGenerator(api_key="direct-key")
        with self.assertRaises(ValueError):
            gen.generate_remediation(
                violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
                current_tf_content=SAMPLE_SECURITY_TF_VULN,
            )

    @patch("generator.time.sleep")
    @patch("generator.urllib.request.urlopen")
    def test_retry_succeeds_after_transient_503(self, mock_urlopen, mock_sleep):
        http_503 = urllib.error.HTTPError(
            url="https://generativelanguage.googleapis.com/v1beta/models/test",
            code=503,
            msg="Service Unavailable",
            hdrs=None,
            fp=io.BytesIO(b'{"error": {"message": "overloaded"}}'),
        )
        llm_json = {
            "has_code_fix": True,
            "patched_hcl": SAMPLE_SECURITY_TF_CLEAN,
            "pr_title": "AutoFix",
            "explanation_markdown": "Recovered after retry.",
        }
        mock_urlopen.side_effect = [
            http_503,
            _mock_http_response(
                {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_json)}]}}]}
            ),
        ]

        gen = GeminiRemediationGenerator(
            api_key="direct-key",
            model="gemini-3.5-flash-lite",
            max_retries=3,
            retry_backoff_seconds=1.5,
        )
        result = gen.generate_remediation(
            violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
            current_tf_content=SAMPLE_SECURITY_TF_VULN,
        )

        self.assertTrue(result["has_code_fix"])
        self.assertEqual(mock_urlopen.call_count, 2)
        mock_sleep.assert_called_once_with(1.5)

    @patch("generator.time.sleep")
    @patch("generator.urllib.request.urlopen")
    def test_retry_succeeds_after_read_timeout(self, mock_urlopen, mock_sleep):
        llm_json = {
            "has_code_fix": True,
            "patched_hcl": SAMPLE_SECURITY_TF_CLEAN,
            "pr_title": "AutoFix",
            "explanation_markdown": "Recovered after timeout.",
        }
        mock_urlopen.side_effect = [
            TimeoutError("The read operation timed out"),
            _mock_http_response(
                {"candidates": [{"content": {"parts": [{"text": json.dumps(llm_json)}]}}]}
            ),
        ]

        gen = GeminiRemediationGenerator(api_key="direct-key", max_retries=3)
        result = gen.generate_remediation(
            violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
            current_tf_content=SAMPLE_SECURITY_TF_VULN,
        )

        self.assertTrue(result["has_code_fix"])
        self.assertEqual(mock_urlopen.call_count, 2)

    @patch("generator.time.sleep")
    @patch("generator.urllib.request.urlopen")
    def test_exhausted_503_raises_after_exponential_backoff(
        self, mock_urlopen, mock_sleep
    ):
        def _make_503():
            return urllib.error.HTTPError(
                url="https://generativelanguage.googleapis.com/v1beta/models/primary",
                code=503,
                msg="Service Unavailable",
                hdrs=None,
                fp=io.BytesIO(b'{"error": {"message": "overloaded"}}'),
            )

        mock_urlopen.side_effect = [_make_503(), _make_503(), _make_503()]

        gen = GeminiRemediationGenerator(
            api_key="direct-key",
            model="gemini-3.5-flash-lite",
            max_retries=3,
            retry_backoff_seconds=1.0,
        )
        with self.assertRaises(RuntimeError):
            gen.generate_remediation(
                violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
                current_tf_content=SAMPLE_SECURITY_TF_VULN,
            )

        self.assertEqual(mock_urlopen.call_count, 3)
        self.assertEqual(
            [call.args[0] for call in mock_sleep.call_args_list],
            [1.0, 2.0],
        )

    @patch("generator.time.sleep")
    @patch("generator.urllib.request.urlopen")
    def test_non_retryable_400_fails_immediately(self, mock_urlopen, mock_sleep):
        http_400 = urllib.error.HTTPError(
            url="https://generativelanguage.googleapis.com/v1beta/models/primary",
            code=400,
            msg="Bad Request",
            hdrs=None,
            fp=io.BytesIO(b'{"error": {"message": "invalid argument"}}'),
        )
        mock_urlopen.side_effect = [http_400]

        gen = GeminiRemediationGenerator(
            api_key="direct-key",
            model="gemini-3.5-flash-lite",
            max_retries=3,
            retry_backoff_seconds=1.0,
        )
        with self.assertRaises(RuntimeError):
            gen.generate_remediation(
                violations=[{"resource_id": "sg-vuln", "violating_port": 22}],
                current_tf_content=SAMPLE_SECURITY_TF_VULN,
            )

        self.assertEqual(mock_urlopen.call_count, 1)
        mock_sleep.assert_not_called()

    def test_build_prompt_uses_dynamic_allowed_ports_and_incident_context(self):
        prompt = GeminiRemediationGenerator._build_prompt(
            violations=[{"resource_id": "sg-web", "violating_port": 80}],
            current_tf_content=SAMPLE_SECURITY_TF_VULN,
            file_path="security.tf",
            incident_context={
                "event_name": "AuthorizeSecurityGroupIngress",
                "actor": "arn:aws:iam::111122223333:user/dev",
                "source_ip": "198.51.100.7",
                "fast_path_revoked": True,
            },
            allowed_public_ports=[443],
        )
        self.assertIn("[443]", prompt)
        self.assertNotIn("such as HTTP port 80", prompt)
        self.assertIn("AuthorizeSecurityGroupIngress", prompt)
        self.assertIn("198.51.100.7", prompt)
        self.assertIn('"fast_path_revoked": true', prompt)
        self.assertIn("terraform fmt", prompt)

    def test_normalize_hcl_formatting_fixes_blank_spaces_indent_and_alignment(self):
        messy_hcl = (
            'resource "aws_security_group" "web_sg" {\r\n'
            '\tname="web-server-sg"\r\n'
            '   description = "Allow HTTPS"\r\n'
            'vpc_id=aws_vpc.main_network.id\r\n'
            "\r\n"
            "\r\n"
            "  ingress {\r\n"
            '      description="HTTPS"\r\n'
            "    from_port=443\r\n"
            "    to_port = 443\r\n"
            '    protocol = "tcp" # web tls\r\n'
            "    #trivy:ignore:AVD-AWS-0107\r\n"
            '    cidr_blocks = ["0.0.0.0/0"]\r\n'
            "  }\r\n"
            "  \r\n"
            "  tags = {\r\n"
            '   Name = "${var.vpc_name}-web-sg"\r\n'
            "  }\r\n"
            "}"
        )

        normalized = GeminiRemediationGenerator._normalize_hcl_formatting(messy_hcl)
        expected = (
            'resource "aws_security_group" "web_sg" {\n'
            '  name        = "web-server-sg"\n'
            '  description = "Allow HTTPS"\n'
            "  vpc_id      = aws_vpc.main_network.id\n"
            "\n"
            "  ingress {\n"
            '    description = "HTTPS"\n'
            "    from_port   = 443\n"
            "    to_port     = 443\n"
            '    protocol    = "tcp" # web tls\n'
            "    #trivy:ignore:AVD-AWS-0107\n"
            '    cidr_blocks = ["0.0.0.0/0"]\n'
            "  }\n"
            "\n"
            "  tags = {\n"
            '    Name = "${var.vpc_name}-web-sg"\n'
            "  }\n"
            "}\n"
        )
        self.assertEqual(normalized, expected)

    def test_validate_result_normalizes_whitespace_only_blank_lines(self):
        # Reproduce the exact PR #31 formatting failure: trailing spaces on a blank line.
        pr31_like_hcl = SAMPLE_SECURITY_TF_CLEAN.replace("\n\n  egress", "\n  \n  egress")
        validated = GeminiRemediationGenerator._validate_result(
            result={
                "has_code_fix": True,
                "patched_hcl": pr31_like_hcl,
                "pr_title": "AutoFix",
                "explanation_markdown": "Removed port 22.",
            },
            current_tf_content=SAMPLE_SECURITY_TF_VULN,
        )
        self.assertNotIn("\n  \n", validated["patched_hcl"])
        self.assertTrue(validated["patched_hcl"].endswith("\n"))
        self.assertFalse(validated["patched_hcl"].endswith("\n\n"))

    def test_validate_result_rejects_formatting_only_change(self):
        reformatted_only = SAMPLE_SECURITY_TF_VULN.replace("\n\n", "\n  \n")
        with self.assertRaises(ValueError):
            GeminiRemediationGenerator._validate_result(
                result={
                    "has_code_fix": True,
                    "patched_hcl": reformatted_only,
                    "pr_title": "NoOp",
                    "explanation_markdown": "Whitespace only.",
                },
                current_tf_content=SAMPLE_SECURITY_TF_VULN,
            )


class TestGitHubPRDispatcher(unittest.TestCase):
    @patch("github_client.urllib.request.urlopen")
    def test_has_open_pr_returns_existing_pr(self, mock_urlopen):
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.return_value = {"Parameter": {"Value": "ghp_fake"}}
        mock_urlopen.return_value = _mock_http_response(
            [{"number": 42, "html_url": "https://github.com/org/repo/pull/42"}]
        )

        client = GitHubPRDispatcher(repo="org/repo", ssm_client=mock_ssm)
        pr = client.has_open_pr("ai-remediation/fix-sg-123")

        self.assertIsNotNone(pr)
        self.assertEqual(pr["number"], 42)
        mock_ssm.get_parameter.assert_called_once_with(
            Name="/aiops/github_token", WithDecryption=True
        )

    @patch("github_client.urllib.request.urlopen")
    def test_get_file_content_decodes_base64(self, mock_urlopen):
        encoded = base64.b64encode(SAMPLE_SECURITY_TF_CLEAN.encode("utf-8")).decode("ascii")
        mock_urlopen.return_value = _mock_http_response(
            {"content": encoded, "sha": "blobsha123"}
        )

        client = GitHubPRDispatcher(repo="org/repo", token="ghp_test")
        content, sha = client.get_file_content("security.tf")

        self.assertEqual(sha, "blobsha123")
        self.assertEqual(content, SAMPLE_SECURITY_TF_CLEAN)

    @patch("github_client.urllib.request.urlopen")
    def test_create_branch_resets_stale_branch_on_422(self, mock_urlopen):
        http_422 = urllib.error.HTTPError(
            url="https://api.github.com/repos/org/repo/git/refs",
            code=422,
            msg="Unprocessable Entity",
            hdrs=None,
            fp=io.BytesIO(b'{"message": "Reference already exists"}'),
        )
        mock_urlopen.side_effect = [
            _mock_http_response({"object": {"sha": "mainsha123"}}),
            http_422,
            _mock_http_response({"ref": "refs/heads/ai-remediation/fix-sg-1"}),
        ]

        client = GitHubPRDispatcher(repo="org/repo", token="ghp_test")
        sha = client.create_branch("ai-remediation/fix-sg-1")

        self.assertEqual(sha, "mainsha123")
        self.assertEqual(mock_urlopen.call_count, 3)
        patch_req = mock_urlopen.call_args_list[2][0][0]
        self.assertEqual(patch_req.get_method(), "PATCH")


class TestLambdaHandler(unittest.TestCase):
    @patch("lambda_function.github_client")
    @patch("lambda_function.generator")
    @patch("lambda_function.notifier")
    @patch("lambda_function.revoker")
    @patch("lambda_function.collector")
    @patch("lambda_function.analyzer")
    def test_lambda_handler_creates_pr_on_iac_violation(
        self, mock_analyzer, mock_collector, mock_revoker, mock_notifier, mock_generator, mock_github
    ):
        mock_revoker.revoke_violations.return_value = {"resource_id": "sg-vuln", "status": "SKIPPED_NO_PERMISSIONS"}
        mock_notifier.send_alert.return_value = {"resource_id": "sg-vuln", "status": "SKIPPED_NO_WEBHOOK"}
        mock_collector.get_security_groups.return_value = [{"GroupId": "sg-vuln"}]
        mock_analyzer.analyze_security_groups.return_value = [
            {
                "incident_id": "INC-TEST-01",
                "resource_id": "sg-vuln",
                "severity": "CRITICAL",
                "violating_port": 22,
                "protocol": "tcp",
                "cidr_range": "0.0.0.0/0",
                "benchmark": "CIS AWS Foundations 5.2",
            }
        ]
        mock_github.has_open_pr.return_value = None
        mock_github.get_file_content.return_value = (SAMPLE_SECURITY_TF_VULN, "sha-abc")
        mock_generator.generate_remediation.return_value = {
            "has_code_fix": True,
            "patched_hcl": SAMPLE_SECURITY_TF_CLEAN,
            "pr_title": "[AIOps-AutoFix] Thu hồi cổng nhạy cảm 0.0.0.0/0 và bảo vệ máy chủ qua AWS SSM",
            "explanation_markdown": "Removed port 22.",
        }
        mock_github.create_pull_request.return_value = {
            "number": 99,
            "html_url": "https://github.com/org/repo/pull/99",
        }

        res = lambda_function.lambda_handler({"vpc_id": "vpc-test"}, None)

        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        self.assertEqual(body["status"], "COMPLETED")
        self.assertEqual(body["total_violations_detected"], 1)
        self.assertEqual(body["remediations"][0]["status"], "PR_CREATED")
        self.assertEqual(body["remediations"][0]["pr_number"], 99)
        mock_github.create_branch.assert_called_once_with("ai-remediation/fix-sg-sg-vuln")
        mock_github.commit_file.assert_called_once()
        mock_github.create_pull_request.assert_called_once()

    @patch("lambda_function.github_client")
    @patch("lambda_function.generator")
    @patch("lambda_function.notifier")
    @patch("lambda_function.revoker")
    @patch("lambda_function.collector")
    @patch("lambda_function.analyzer")
    def test_lambda_handler_idempotency_skips_llm_when_pr_open(
        self, mock_analyzer, mock_collector, mock_revoker, mock_notifier, mock_generator, mock_github
    ):
        mock_revoker.revoke_violations.return_value = {"resource_id": "sg-vuln", "status": "SKIPPED_NO_PERMISSIONS"}
        mock_notifier.send_alert.return_value = {"resource_id": "sg-vuln", "status": "SKIPPED_NO_WEBHOOK"}
        mock_collector.get_security_groups.return_value = [{"GroupId": "sg-vuln"}]
        mock_analyzer.analyze_security_groups.return_value = [
            {
                "incident_id": "INC-TEST-02",
                "resource_id": "sg-vuln",
                "severity": "CRITICAL",
                "violating_port": 22,
            }
        ]
        mock_github.has_open_pr.return_value = {
            "number": 99,
            "html_url": "https://github.com/org/repo/pull/99",
        }

        res = lambda_function.lambda_handler({"vpc_id": "vpc-test"}, None)

        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        self.assertEqual(body["remediations"][0]["status"], "SKIPPED_PR_EXISTS")
        mock_generator.generate_remediation.assert_not_called()
        mock_github.create_pull_request.assert_not_called()

    @patch("lambda_function.github_client")
    @patch("lambda_function.generator")
    @patch("lambda_function.notifier")
    @patch("lambda_function.revoker")
    @patch("lambda_function.collector")
    @patch("lambda_function.analyzer")
    def test_lambda_handler_drift_only_skips_pr_creation(
        self, mock_analyzer, mock_collector, mock_revoker, mock_notifier, mock_generator, mock_github
    ):
        mock_revoker.revoke_violations.return_value = {"resource_id": "sg-drift", "status": "SKIPPED_NO_PERMISSIONS"}
        mock_notifier.send_alert.return_value = {"resource_id": "sg-drift", "status": "SKIPPED_NO_WEBHOOK"}
        mock_collector.get_security_groups.return_value = [{"GroupId": "sg-drift"}]
        mock_analyzer.analyze_security_groups.return_value = [
            {
                "incident_id": "INC-TEST-03",
                "resource_id": "sg-drift",
                "severity": "CRITICAL",
                "violating_port": 22,
            }
        ]
        mock_github.has_open_pr.return_value = None
        mock_github.get_file_content.return_value = (SAMPLE_SECURITY_TF_CLEAN, "sha-clean")
        mock_generator.generate_remediation.return_value = {
            "has_code_fix": False,
            "patched_hcl": "",
            "pr_title": "Drift",
            "explanation_markdown": "Out-of-Band Drift detected.",
        }

        res = lambda_function.lambda_handler({"vpc_id": "vpc-test"}, None)

        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        self.assertEqual(body["remediations"][0]["status"], "DRIFT_ONLY_NO_IAC_CHANGE")
        mock_github.create_branch.assert_not_called()
        mock_github.create_pull_request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
