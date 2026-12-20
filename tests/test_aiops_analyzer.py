"""
Unit tests for AIOps CIS Security Analyzer.
Zero-dependency test suite running on standard Python unittest.
"""

import sys
from pathlib import Path
import unittest

# Ensure src/lambda_aiops is on python path
src_path = Path(__file__).resolve().parent.parent / "src" / "lambda_aiops"
sys.path.insert(0, str(src_path))

from analyzer import CISSecurityAnalyzer  # noqa: E402


class TestCISSecurityAnalyzer(unittest.TestCase):
    """Test cases for verifying CIS Security Group violation detection."""

    def setUp(self):
        self.analyzer = CISSecurityAnalyzer()

    def test_clean_security_group_no_violations(self):
        """Security Group with only private ingress and no sensitive public ports must pass."""
        clean_sg = [{
            "GroupId": "sg-clean123",
            "GroupName": "web-private-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 80,
                    "ToPort": 80,
                    "IpRanges": [{"CidrIp": "10.0.0.0/16"}]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(clean_sg)
        self.assertEqual(len(violations), 0)

    def test_detect_port_22_exposed_to_public(self):
        """Security Group exposing port 22 to 0.0.0.0/0 must trigger a CRITICAL violation."""
        violating_sg = [{
            "GroupId": "sg-violating22",
            "GroupName": "bad-ssh-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(violating_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 22)
        self.assertEqual(violations[0]["severity"], "CRITICAL")
        self.assertEqual(violations[0]["recommended_action"], "REVOKE_INGRESS_AND_MIGRATE_TO_SSM")

    def test_detect_port_range_covering_sensitive_port(self):
        """A port range such as 20-25 exposed to 0.0.0.0/0 must flag port 22."""
        range_sg = [{
            "GroupId": "sg-range123",
            "GroupName": "broad-range-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 20,
                    "ToPort": 25,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(range_sg)
        self.assertTrue(any(v["violating_port"] == 22 for v in violations))

    def test_detect_database_port_3306(self):
        """Exposing MySQL port 3306 to public Internet must be flagged as HIGH severity."""
        db_sg = [{
            "GroupId": "sg-db123",
            "GroupName": "public-db-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 3306,
                    "ToPort": 3306,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(db_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 3306)
        self.assertEqual(violations[0]["severity"], "HIGH")

    def test_detect_all_traffic_exposed(self):
        """Allowing all traffic (-1) to 0.0.0.0/0 must trigger a CRITICAL violation."""
        all_traffic_sg = [{
            "GroupId": "sg-alltraffic",
            "GroupName": "open-all-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "-1",
                    "IpRanges": [{"CidrIp": "0.0.0.0/0"}]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(all_traffic_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violation_type"], "CIS_ALL_TRAFFIC_EXPOSED")
        self.assertEqual(violations[0]["severity"], "CRITICAL")

    def test_detect_split_cidr_bypass_ipv4(self):
        """Split-CIDR bypasses like 0.0.0.0/1 and 128.0.0.0/1 must trigger CRITICAL violations."""
        split_cidr_sg = [{
            "GroupId": "sg-splitv4",
            "GroupName": "split-cidr-ssh-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [
                        {"CidrIp": "0.0.0.0/1"},
                        {"CidrIp": "128.0.0.0/1"}
                    ]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(split_cidr_sg)
        self.assertEqual(len(violations), 2)
        self.assertEqual({v["cidr_range"] for v in violations}, {"0.0.0.0/1", "128.0.0.0/1"})
        self.assertTrue(all(v["severity"] == "CRITICAL" for v in violations))

    def test_detect_split_cidr_bypass_ipv6(self):
        """Broad IPv6 CIDRs like ::/0 and ::/1 on sensitive ports must trigger violations."""
        ipv6_sg = [{
            "GroupId": "sg-splitv6",
            "GroupName": "split-cidr-v6-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "Ipv6Ranges": [
                        {"CidrIpv6": "::/1"}
                    ]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(ipv6_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["cidr_range"], "::/1")
        self.assertEqual(violations[0]["severity"], "CRITICAL")

    def test_allow_private_rfc1918_cidrs_on_sensitive_ports(self):
        """RFC1918 private CIDRs (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16) must pass."""
        private_sg = [{
            "GroupId": "sg-private",
            "GroupName": "internal-admin-db-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [
                        {"CidrIp": "10.0.0.0/8"},
                        {"CidrIp": "10.0.0.0/16"}
                    ]
                },
                {
                    "IpProtocol": "tcp",
                    "FromPort": 3306,
                    "ToPort": 3306,
                    "IpRanges": [
                        {"CidrIp": "172.16.0.0/12"},
                        {"CidrIp": "192.168.0.0/16"}
                    ]
                }
            ]
        }]
        violations = self.analyzer.analyze_security_groups(private_sg)
        self.assertEqual(len(violations), 0)

    def test_web_sg_allows_443_and_blocks_80(self):
        """Per-SG whitelist allows only 443 on web-server-sg and flags HTTP port 80."""
        web_sg = [{
            "GroupId": "sg-web-zt",
            "GroupName": "web-server-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
                {"IpProtocol": "tcp", "FromPort": 80, "ToPort": 80, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
            ]
        }]
        violations = self.analyzer.analyze_security_groups(web_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 80)
        self.assertEqual(violations[0]["violation_type"], "CIS_UNAUTHORIZED_PUBLIC_PORT_EXPOSED")

    def test_app_sg_denies_all_public_ports_including_443(self):
        """Per-SG whitelist is strictly empty for app-server-sg (even port 443 is flagged)."""
        app_sg = [{
            "GroupId": "sg-app-zt",
            "GroupName": "app-server-sg",
            "VpcId": "vpc-0123456789abcdef0",
            "IpPermissions": [
                {"IpProtocol": "tcp", "FromPort": 443, "ToPort": 443, "IpRanges": [{"CidrIp": "0.0.0.0/0"}]},
            ]
        }]
        violations = self.analyzer.analyze_security_groups(app_sg)
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["violating_port"], 443)
        self.assertEqual(violations[0]["severity"], "HIGH")


if __name__ == "__main__":
    unittest.main()
