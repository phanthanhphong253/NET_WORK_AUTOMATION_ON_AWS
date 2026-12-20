"""
Unit tests for Fast Path Active Defense: Per-SG Whitelist, exact revoke_permission,
FastPathRevoker, AlertWebhookNotifier, and Two-Speed CloudTrail Lambda orchestration.
Zero external test dependencies (uses standard unittest and unittest.mock).
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("AWS_DEFAULT_REGION", "ap-southeast-1")

SRC_PATH = Path(__file__).resolve().parent.parent / "src" / "lambda_aiops"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

try:
    import boto3  # noqa: F401
    from botocore.exceptions import ClientError  # noqa: F401
except ModuleNotFoundError:
    import types

    sys.modules.setdefault("boto3", MagicMock())
    _botocore_exc = types.ModuleType("botocore.exceptions")

    class ClientError(Exception):  # type: ignore[no-redef]
        def __init__(self, error_response, operation_name):
            super().__init__(error_response.get("Error", {}).get("Message", ""))
            self.response = error_response
            self.operation_name = operation_name

    _botocore_exc.ClientError = ClientError
    _botocore = types.ModuleType("botocore")
    _botocore.exceptions = _botocore_exc
    sys.modules.setdefault("botocore", _botocore)
    sys.modules.setdefault("botocore.exceptions", _botocore_exc)

from analyzer import CISSecurityAnalyzer  # noqa: E402
from containment import AlertWebhookNotifier, FastPathRevoker  # noqa: E402
import lambda_function  # noqa: E402


def _mock_http_response(payload: dict) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = json.dumps(payload).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestFastPathContainment(unittest.TestCase):
    """Covers exact revoke payloads, Per-SG Whitelist, revoker, webhook, and CloudTrail flow."""

    def test_analyzer_attaches_exact_revoke_permission_for_port_range(self):
        analyzer = CISSecurityAnalyzer(allowed_public_ports={443})
        sgs = [
            {
                "GroupId": "sg-range",
                "GroupName": "web-server-sg",
                "VpcId": "vpc-123",
                "IpPermissions": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 20,
                        "ToPort": 25,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                    }
                ],
            }
        ]
        violations = analyzer.analyze_security_groups(sgs)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 22)
        self.assertEqual(
            violations[0]["revoke_permission"],
            {
                "IpProtocol": "tcp",
                "FromPort": 20,
                "ToPort": 25,
                "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
            },
        )

    def test_analyzer_attaches_exact_revoke_permission_for_ipv6_and_all_traffic(self):
        analyzer = CISSecurityAnalyzer(allowed_public_ports={443})
        sgs = [
            {
                "GroupId": "sg-v6-all",
                "GroupName": "web-server-sg",
                "VpcId": "vpc-123",
                "IpPermissions": [
                    {
                        "IpProtocol": "-1",
                        "FromPort": -1,
                        "ToPort": -1,
                        "Ipv6Ranges": [{"CidrIpv6": "::/0"}],
                    }
                ],
            }
        ]
        violations = analyzer.analyze_security_groups(sgs)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violation_type"], "CIS_ALL_TRAFFIC_EXPOSED")
        revoke_perm = violations[0]["revoke_permission"]
        self.assertEqual(revoke_perm["IpProtocol"], "-1")
        self.assertEqual(revoke_perm["Ipv6Ranges"], [{"CidrIpv6": "::/0"}])
        self.assertNotIn("FromPort", revoke_perm)
        self.assertNotIn("ToPort", revoke_perm)
        self.assertNotIn("IpRanges", revoke_perm)

    def test_analyzer_per_sg_whitelist_web_vs_app(self):
        analyzer = CISSecurityAnalyzer(allowed_public_ports={443})
        sgs = [
            {
                "GroupId": "sg-web",
                "GroupName": "web-server-sg",
                "VpcId": "vpc-123",
                "IpPermissions": [
                    {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                    {"IpProtocol": "tcp", "FromPort": 80, "ToPort": 80, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                    {"IpProtocol": "tcp", "FromPort": 22, "ToPort": 22, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                    {"IpProtocol": "tcp", "FromPort": 6379, "ToPort": 6379, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                ],
            },
            {
                "GroupId": "sg-app",
                "GroupName": "app-server-sg",
                "VpcId": "vpc-123",
                "IpPermissions": [
                    {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                ],
            },
        ]
        violations = analyzer.analyze_security_groups(sgs)
        web_ports = {v["violating_port"] for v in violations if v["resource_id"] == "sg-web"}
        app_ports = {v["violating_port"] for v in violations if v["resource_id"] == "sg-app"}

        self.assertEqual(web_ports, {80, 22, 6379})
        self.assertEqual(app_ports, {443})
        for v in violations:
            self.assertIn("revoke_permission", v)
        port_6379 = next(v for v in violations if v["violating_port"] == 6379)
        self.assertEqual(port_6379["violation_type"], "CIS_UNAUTHORIZED_PUBLIC_PORT_EXPOSED")
        self.assertEqual(port_6379["severity"], "HIGH")
        self.assertEqual(port_6379["benchmark"], "CIS / Unauthorized Public Port Exposed")

    def test_revoker_calls_ec2_revoke_and_deduplicates_permissions(self):
        mock_ec2 = MagicMock()
        revoker = FastPathRevoker(ec2_client=mock_ec2)
        shared_perm = {
            "IpProtocol": "tcp",
            "FromPort": 20,
            "ToPort": 25,
            "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
        }
        violations = [
            {"resource_id": "sg-dup", "violating_port": 22, "revoke_permission": shared_perm},
            {"resource_id": "sg-dup", "violating_port": 22, "revoke_permission": dict(shared_perm)},
        ]

        result = revoker.revoke_violations("sg-dup", violations)

        self.assertEqual(result["status"], "REVOKED")
        self.assertEqual(result["revoked_count"], 1)
        self.assertIsInstance(result["containment_ms"], float)
        mock_ec2.revoke_security_group_ingress.assert_called_once_with(
            GroupId="sg-dup",
            IpPermissions=[shared_perm],
        )

    def test_revoker_handles_already_revoked_idempotently(self):
        mock_ec2 = MagicMock()
        mock_ec2.revoke_security_group_ingress.side_effect = ClientError(
            {"Error": {"Code": "InvalidPermission.NotFound", "Message": "Rule not found"}},
            "RevokeSecurityGroupIngress",
        )
        revoker = FastPathRevoker(ec2_client=mock_ec2)
        violations = [
            {
                "resource_id": "sg-gone",
                "revoke_permission": {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                },
            }
        ]

        result = revoker.revoke_violations("sg-gone", violations)

        self.assertEqual(result["status"], "ALREADY_REVOKED")
        self.assertEqual(result["revoked_count"], 0)

    def test_webhook_notifier_skips_gracefully_when_unconfigured(self):
        mock_ssm = MagicMock()
        mock_ssm.get_parameter.side_effect = ClientError(
            {"Error": {"Code": "ParameterNotFound", "Message": "Missing param"}},
            "GetParameter",
        )
        with patch.dict(os.environ, {"ALERT_WEBHOOK_URL": ""}, clear=False):
            notifier = AlertWebhookNotifier(ssm_client=mock_ssm)
            result = notifier.send_alert(
                sg_id="sg-test",
                violations=[{"violating_port": 22, "protocol": "tcp", "cidr_range": "0.0.0.0/0"}],
                containment_result={"status": "REVOKED", "containment_ms": 12.5},
            )
        self.assertEqual(result["status"], "SKIPPED_NO_WEBHOOK")

    @patch("containment.urllib.request.urlopen")
    def test_webhook_notifier_sends_discord_payload(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_response({})
        notifier = AlertWebhookNotifier(
            webhook_url="https://discord.com/api/webhooks/123456/token"
        )
        result = notifier.send_alert(
            sg_id="sg-discord",
            violations=[{"violating_port": 22, "protocol": "tcp", "cidr_range": "0.0.0.0/0"}],
            containment_result={"status": "REVOKED", "containment_ms": 18.2},
            incident_context={
                "trigger_source": "CLOUDTRAIL_REALTIME",
                "event_name": "AuthorizeSecurityGroupIngress",
                "actor": "arn:aws:iam::111122223333:user/admin",
                "source_ip": "203.0.113.10",
            },
        )
        self.assertEqual(result["status"], "ALERT_SENT")
        mock_urlopen.assert_called_once()
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertIn("content", sent_body)
        self.assertIn("embeds", sent_body)
        serialized = json.dumps(sent_body)
        self.assertIn("sg-discord", serialized)
        self.assertIn("arn:aws:iam::111122223333:user/admin", serialized)
        self.assertIn("203.0.113.10", serialized)
        self.assertIn("REVOKED", serialized)

    @patch("lambda_function.github_client")
    @patch("lambda_function.generator")
    @patch("lambda_function.notifier")
    @patch("lambda_function.revoker")
    @patch("lambda_function.collector")
    @patch("lambda_function.analyzer")
    def test_lambda_handler_cloudtrail_event_runs_fast_path_before_slow_path(
        self,
        mock_analyzer,
        mock_collector,
        mock_revoker,
        mock_notifier,
        mock_generator,
        mock_github,
    ):
        call_order = []
        mock_collector.get_security_groups.return_value = [
            {"GroupId": "sg-target", "GroupName": "web-server-sg"},
            {"GroupId": "sg-other", "GroupName": "app-server-sg"},
        ]
        mock_analyzer.allowed_public_ports = {443}
        mock_analyzer.analyze_security_groups.return_value = [
            {
                "incident_id": "INC-CT-01",
                "resource_id": "sg-target",
                "violating_port": 22,
                "protocol": "tcp",
                "cidr_range": "0.0.0.0/0",
                "severity": "CRITICAL",
                "benchmark": "CIS AWS Foundations 5.2",
                "revoke_permission": {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                },
            }
        ]

        def _revoke(*args, **kwargs):
            call_order.append("revoke")
            return {"resource_id": "sg-target", "status": "REVOKED", "containment_ms": 9.4}

        def _alert(*args, **kwargs):
            call_order.append("alert")
            return {"resource_id": "sg-target", "status": "ALERT_SENT"}

        def _generate(*args, **kwargs):
            call_order.append("gemini")
            raise RuntimeError("Gemini API error (503): overloaded")

        mock_revoker.revoke_violations.side_effect = _revoke
        mock_notifier.send_alert.side_effect = _alert
        mock_github.has_open_pr.return_value = None
        mock_github.get_file_content.return_value = ('resource "aws_security_group" "web_sg" {}', "sha1")
        mock_generator.generate_remediation.side_effect = _generate

        event = {
            "detail-type": "AWS API Call via CloudTrail",
            "source": "aws.ec2",
            "detail": {
                "eventName": "AuthorizeSecurityGroupIngress",
                "eventTime": "2026-12-20T04:00:00Z",
                "sourceIPAddress": "198.51.100.42",
                "userIdentity": {"arn": "arn:aws:iam::111122223333:user/tester"},
                "requestParameters": {"groupId": "sg-target"},
            },
        }

        with patch.dict(os.environ, {"AUTO_REVOKE": "true", "AUTO_REMEDIATE": "true"}):
            res = lambda_function.lambda_handler(event, None)

        self.assertEqual(res["statusCode"], 200)
        self.assertEqual(call_order, ["revoke", "alert", "gemini"])
        body = json.loads(res["body"])
        self.assertEqual(body["total_security_groups_scanned"], 1)
        self.assertEqual(body["containment"][0]["status"], "REVOKED")
        self.assertEqual(body["containment"][0]["alert_status"], "ALERT_SENT")
        self.assertEqual(body["remediations"][0]["status"], "REMEDIATION_FAILED")
        gen_kwargs = mock_generator.generate_remediation.call_args.kwargs
        self.assertEqual(gen_kwargs["allowed_public_ports"], [443])
        self.assertEqual(gen_kwargs["incident_context"]["actor"], "arn:aws:iam::111122223333:user/tester")
        self.assertTrue(gen_kwargs["incident_context"]["fast_path_revoked"])

    @patch("lambda_function.collector")
    def test_lambda_handler_modify_sg_rules_and_ignores_error_code(self, mock_collector):
        modify_event = {
            "detail-type": "AWS API Call via CloudTrail",
            "source": "aws.ec2",
            "detail": {
                "eventName": "ModifySecurityGroupRules",
                "eventTime": "2026-12-20T04:05:00Z",
                "sourceIPAddress": "203.0.113.55",
                "userIdentity": {"userName": "operator"},
                "requestParameters": {
                    "ModifySecurityGroupRulesRequest": {"GroupId": "sg-modify-01"}
                },
            },
        }
        ctx = lambda_function._extract_cloudtrail_context(modify_event)
        self.assertEqual(ctx["trigger_source"], "CLOUDTRAIL_REALTIME")
        self.assertEqual(ctx["event_name"], "ModifySecurityGroupRules")
        self.assertEqual(ctx["target_sg_id"], "sg-modify-01")
        self.assertEqual(ctx["actor"], "operator")

        error_event = {
            "detail-type": "AWS API Call via CloudTrail",
            "source": "aws.ec2",
            "detail": {
                "eventName": "AuthorizeSecurityGroupIngress",
                "errorCode": "Client.UnauthorizedOperation",
                "userIdentity": {"userName": "blocked-user"},
                "requestParameters": {"groupId": "sg-denied"},
            },
        }
        res = lambda_function.lambda_handler(error_event, None)
        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        self.assertEqual(body["status"], "SKIPPED_API_ERROR")
        mock_collector.get_security_groups.assert_not_called()


if __name__ == "__main__":
    unittest.main()
