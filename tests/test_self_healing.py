"""Unit tests for Self-Healing of public HTTPS ingress on web-server-sg."""

import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Reuses the boto3/botocore stubs and sys.path setup.
import test_fast_path_containment
from containment import AlertWebhookNotifier
import healer
import lambda_function
from healer import ClientError, WebIngressHealer

HTTPS_RULE = {
    "IpProtocol": "tcp",
    "FromPort": 443,
    "ToPort": 443,
    "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
}


def _web_sg(permissions):
    return {
        "GroupId": "sg-web",
        "GroupName": "web-server-sg",
        "VpcId": "vpc-1",
        "IpPermissions": permissions,
    }


class TestWebIngressHealer(unittest.TestCase):
    def test_finds_missing_port_only_on_web_sg(self):
        h = WebIngressHealer(ec2_client=MagicMock())
        self.assertEqual(h.find_missing_ports(_web_sg([])), [443])
        self.assertEqual(h.find_missing_ports(_web_sg([HTTPS_RULE])), [])
        app_sg = dict(_web_sg([]), GroupName="app-server-sg")
        self.assertEqual(h.find_missing_ports(app_sg), [])

    def test_restricted_cidr_counts_as_missing(self):
        rule = dict(HTTPS_RULE, IpRanges=[{"CidrIp": "10.0.0.0/16"}])
        h = WebIngressHealer(ec2_client=MagicMock())
        self.assertEqual(h.find_missing_ports(_web_sg([rule])), [443])

    def test_never_heals_port_outside_whitelist(self):
        h = WebIngressHealer(ec2_client=MagicMock(), required_ports={22, 443})
        self.assertEqual(h.required_ports, [443])

    def test_restore_uses_exact_rule_from_security_tf(self):
        ec2 = MagicMock()
        result = WebIngressHealer(ec2_client=ec2).restore_port("sg-web", 443)
        self.assertEqual(result["status"], "HEALED")
        description = healer.RULE_DESCRIPTIONS[443]
        ec2.authorize_security_group_ingress.assert_called_once_with(
            GroupId="sg-web",
            IpPermissions=[
                dict(
                    HTTPS_RULE,
                    IpRanges=[{"CidrIp": "0.0.0.0/0", "Description": description}],
                )
            ],
        )
        security_tf = Path(__file__).resolve().parent.parent / "security.tf"
        self.assertIn(f'"{description}"', security_tf.read_text(encoding="utf-8"))

    def test_restore_handles_duplicate_and_failure(self):
        for code, expected in (
            ("InvalidPermission.Duplicate", "ALREADY_HEALED"),
            ("UnauthorizedOperation", "HEAL_FAILED"),
        ):
            ec2 = MagicMock()
            ec2.authorize_security_group_ingress.side_effect = ClientError(
                {"Error": {"Code": code, "Message": code}}, "Authorize"
            )
            result = WebIngressHealer(ec2_client=ec2).restore_port("sg-web", 443)
            self.assertEqual(result["status"], expected)


class TestSelfHealingHandler(unittest.TestCase):
    def _run(self, permissions, event):
        ec2 = MagicMock()
        with patch("lambda_function.collector") as collector, patch(
            "lambda_function.notifier"
        ) as notifier, patch("lambda_function.revoker") as revoker, patch(
            "lambda_function.github_client"
        ) as github, patch(
            "lambda_function.healer", WebIngressHealer(ec2_client=ec2)
        ):
            collector.get_security_groups.return_value = [_web_sg(permissions)]
            notifier.send_alert.return_value = {"status": "ALERT_SENT"}
            revoker.revoke_violations.return_value = {
                "resource_id": "sg-web",
                "status": "REVOKED",
            }
            github.has_open_pr.side_effect = lambda *_: (
                ec2.authorize_security_group_ingress.assert_called_once()
                or {"number": 1, "html_url": "x"}
            )
            res = lambda_function.lambda_handler(event, None)
        self.assertEqual(res["statusCode"], 200)
        return json.loads(res["body"]), ec2

    def test_revoke_event_reopens_443(self):
        event = {
            "detail-type": "AWS API Call via CloudTrail",
            "detail": {
                "eventName": "RevokeSecurityGroupIngress",
                "requestParameters": {"groupId": "sg-web"},
            },
        }
        body, _ = self._run([], event)
        self.assertEqual(body["trigger_context"]["target_sg_id"], "sg-web")
        self.assertEqual(body["healing"][0]["status"], "HEALED")
        self.assertEqual(body["healing"][0]["alert_status"], "ALERT_SENT")
        self.assertEqual(body["remediations"], [])

    def test_heals_before_gemini_when_port_22_open_and_443_closed(self):
        ssh = dict(HTTPS_RULE, FromPort=22, ToPort=22)
        body, _ = self._run([ssh], {})
        self.assertEqual(body["containment"][0]["status"], "REVOKED")
        self.assertEqual(body["healing"][0]["status"], "HEALED")
        self.assertEqual(body["remediations"][0]["status"], "SKIPPED_PR_EXISTS")

    def test_no_action_when_healthy_or_disabled(self):
        for permissions, event in (([HTTPS_RULE], {}), ([], {"auto_heal": False})):
            body, ec2 = self._run(permissions, event)
            self.assertEqual(body["healing"], [])
            ec2.authorize_security_group_ingress.assert_not_called()

    @patch("containment.urllib.request.urlopen")
    def test_self_healing_discord_alert_uses_recovery_wording(self, mock_urlopen):
        mock_urlopen.return_value = test_fast_path_containment._mock_http_response({})
        notifier = AlertWebhookNotifier(
            webhook_url="https://discord.com/api/webhooks/123456/token"
        )
        result = notifier.send_alert(
            sg_id="sg-web",
            violations=[{"violating_port": 443, "protocol": "tcp", "cidr_range": "0.0.0.0/0"}],
            containment_result={"status": "HEALED", "containment_ms": 11.4},
            incident_context={
                "trigger_source": "CLOUDTRAIL_REALTIME",
                "event_name": "RevokeSecurityGroupIngress",
            },
        )
        self.assertEqual(result["status"], "ALERT_SENT")
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertIn("[AIOps Self-Healing]", sent_body["content"])
        embed = sent_body["embeds"][0]
        self.assertIn("Self-Healing Alert:", embed["title"])
        self.assertEqual(embed["color"], 0x57F287)
        field_names = {f["name"] for f in embed["fields"]}
        self.assertIn("Restored Rule(s)", field_names)
        self.assertIn("Recovery (ms)", field_names)
        self.assertNotIn("Exposed Rule(s)", json.dumps(sent_body))


if __name__ == "__main__":
    unittest.main()
