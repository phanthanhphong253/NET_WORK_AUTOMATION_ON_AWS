"""
Unit tests for AIOps Engine: Collector, CIS Analyzer, and Lambda Handler.
Zero external test dependencies (uses standard unittest and unittest.mock).
"""

import json
import os
import unittest
from unittest.mock import MagicMock, patch

# Provide default AWS region for boto3 in tests if none configured in environment
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-southeast-1")

from analyzer import CISSecurityAnalyzer, SENSITIVE_PORTS
from collector import AWSResourceCollector
import lambda_function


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
                        "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "SSH anywhere"}],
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

    def test_allow_safe_http_https_ports(self):
        sample_sgs = [
            {
                "GroupId": "sg-web-safe",
                "GroupName": "web-alb-sg",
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
        self.assertEqual(len(violations), 0)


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


class TestLambdaHandler(unittest.TestCase):
    @patch("lambda_function.collector")
    @patch("lambda_function.analyzer")
    def test_lambda_handler_flow_with_violation(self, mock_analyzer, mock_collector):
        mock_collector.get_security_groups.return_value = [{"GroupId": "sg-vuln"}]
        mock_analyzer.analyze_security_groups.return_value = [
            {
                "incident_id": "INC-TEST-01",
                "resource_id": "sg-vuln",
                "severity": "CRITICAL",
                "violating_port": 22,
            }
        ]

        event = {"vpc_id": "vpc-test"}
        res = lambda_function.lambda_handler(event, None)

        self.assertEqual(res["statusCode"], 200)
        body = json.loads(res["body"])
        self.assertEqual(body["status"], "COMPLETED")
        self.assertEqual(body["total_violations_detected"], 1)
        self.assertEqual(body["violations"][0]["violating_port"], 22)


if __name__ == "__main__":
    unittest.main()
