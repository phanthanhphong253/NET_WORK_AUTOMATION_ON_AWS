"""
CIS Security Compliance Analyzer for AWS Security Groups and Routing.
Evaluates configurations against CIS AWS Foundations Benchmark standards.
"""

from datetime import datetime, timezone
import ipaddress
import logging
from typing import Any, Dict, List
import uuid

logger = logging.getLogger(__name__)

# Sensitive management and database ports subject to CIS compliance checks
SENSITIVE_PORTS = {
    22: {
        "service": "SSH",
        "severity": "CRITICAL",
        "benchmark": "CIS AWS Foundations 5.2",
        "recommendation": "REVOKE_INGRESS_AND_MIGRATE_TO_SSM",
        "description": "Port 22 (SSH) open to public Internet (0.0.0.0/0). Admin access must use AWS Systems Manager Session Manager."
    },
    3389: {
        "service": "RDP",
        "severity": "CRITICAL",
        "benchmark": "CIS AWS Foundations 5.3",
        "recommendation": "REVOKE_INGRESS_AND_MIGRATE_TO_SSM",
        "description": "Port 3389 (RDP) open to public Internet (0.0.0.0/0). Remote desktop access must be protected behind SSM or private Bastion."
    },
    3306: {
        "service": "MySQL",
        "severity": "HIGH",
        "benchmark": "CIS Database Hardening",
        "recommendation": "RESTRICT_TO_APPLICATION_SUBNET",
        "description": "Port 3306 (MySQL) open to public Internet. Database ports must only accept ingress from private application tiers."
    },
    5432: {
        "service": "PostgreSQL",
        "severity": "HIGH",
        "benchmark": "CIS Database Hardening",
        "recommendation": "RESTRICT_TO_APPLICATION_SUBNET",
        "description": "Port 5432 (PostgreSQL) open to public Internet. Database ports must only accept ingress from private application tiers."
    },
    1433: {
        "service": "MSSQL",
        "severity": "HIGH",
        "benchmark": "CIS Database Hardening",
        "recommendation": "RESTRICT_TO_APPLICATION_SUBNET",
        "description": "Port 1433 (MSSQL) open to public Internet. Database ports must only accept ingress from private application tiers."
    }
}

BROAD_PUBLIC_PREFIX_THRESHOLD = 4


class CISSecurityAnalyzer:
    """Performs compliance analysis on EC2 Security Group configurations."""

    @staticmethod
    def _is_port_in_range(port: int, from_port: int, to_port: int) -> bool:
        return from_port <= port <= to_port

    @staticmethod
    def _is_broad_public_cidr(cidr: str) -> bool:
        """
        Detects wildcard and split-CIDR public exposures (e.g. 0.0.0.0/0, 0.0.0.0/1,
        128.0.0.0/1, ::/0, ::/1) while ignoring RFC1918/ULA private networks.
        """
        if not cidr or not isinstance(cidr, str):
            return False
        try:
            network = ipaddress.ip_network(cidr.strip(), strict=False)
        except ValueError:
            logger.warning("Skipping invalid CIDR entry: %s", cidr)
            return False

        # Every RFC1918 (10/8, 172.16/12, 192.168/16) and IPv6 ULA (fc00::/7) range
        # has prefixlen >= 7, so prefixlen <= 4 strictly flags broad Internet exposures.
        return network.prefixlen <= BROAD_PUBLIC_PREFIX_THRESHOLD

    def analyze_security_groups(
        self, security_groups: List[Dict[str, Any]], target_vpc_id: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Scans security group ingress permissions for non-compliant public exposures.
        """
        violations: List[Dict[str, Any]] = []

        for sg in security_groups:
            sg_id = sg.get("GroupId", "")
            sg_name = sg.get("GroupName", "")
            vpc_id = sg.get("VpcId", target_vpc_id)

            for perm in sg.get("IpPermissions", []):
                protocol = perm.get("IpProtocol", "")
                from_port = perm.get("FromPort")
                to_port = perm.get("ToPort")

                # Extract broad public CIDR ranges (exact wildcard and split-CIDR bypasses)
                exposed_cidrs = [
                    ip_range.get("CidrIp", "")
                    for ip_range in perm.get("IpRanges", [])
                    if self._is_broad_public_cidr(ip_range.get("CidrIp", ""))
                ]
                exposed_cidrs.extend([
                    ipv6_range.get("CidrIpv6", "")
                    for ipv6_range in perm.get("Ipv6Ranges", [])
                    if self._is_broad_public_cidr(ipv6_range.get("CidrIpv6", ""))
                ])

                if not exposed_cidrs:
                    continue

                for cidr in exposed_cidrs:
                    # Check for all-traffic wildcard (-1 protocol)
                    if protocol == "-1":
                        violations.append({
                            "incident_id": f"INC-{uuid.uuid4().hex[:8].upper()}",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "resource_type": "AWS::EC2::SecurityGroup",
                            "resource_id": sg_id,
                            "resource_name": sg_name,
                            "vpc_id": vpc_id,
                            "violation_type": "CIS_ALL_TRAFFIC_EXPOSED",
                            "violating_port": "ALL",
                            "protocol": "ALL",
                            "cidr_range": cidr,
                            "severity": "CRITICAL",
                            "benchmark": "CIS AWS Foundations 5.1",
                            "description": f"All traffic open to broad public CIDR ({cidr}).",
                            "recommended_action": "RESTRICT_SECURITY_GROUP_INGRESS"
                        })
                        continue

                    # Check sensitive ports
                    for port, meta in SENSITIVE_PORTS.items():
                        if from_port is not None and to_port is not None:
                            if self._is_port_in_range(port, from_port, to_port):
                                violations.append({
                                    "incident_id": f"INC-{uuid.uuid4().hex[:8].upper()}",
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                    "resource_type": "AWS::EC2::SecurityGroup",
                                    "resource_id": sg_id,
                                    "resource_name": sg_name,
                                    "vpc_id": vpc_id,
                                    "violation_type": f"CIS_{meta['service']}_PORT_EXPOSED",
                                    "violating_port": port,
                                    "protocol": protocol,
                                    "cidr_range": cidr,
                                    "severity": meta["severity"],
                                    "benchmark": meta["benchmark"],
                                    "description": meta["description"],
                                    "recommended_action": meta["recommendation"]
                                })

        logger.info("Analysis completed. Found %d security violations", len(violations))
        return violations
