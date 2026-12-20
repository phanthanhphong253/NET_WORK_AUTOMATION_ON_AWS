"""
CIS Security Compliance Analyzer for AWS Security Groups and Routing.
Evaluates configurations against CIS AWS Foundations Benchmark standards
using a zero-trust per-Security-Group public port whitelist.
"""

from datetime import datetime, timezone
import ipaddress
import logging
import os
from typing import Any, Dict, Iterable, List, Optional, Set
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
DEFAULT_ALLOWED_PUBLIC_PORTS_ENV = "443"
PUBLIC_WEB_SG_NAME = "web-server-sg"


def parse_allowed_public_ports(raw: Optional[str] = None) -> Set[int]:
    """Parses comma-separated allowed public ports for web-server-sg."""
    raw_value = os.getenv("ALLOWED_PUBLIC_PORTS", DEFAULT_ALLOWED_PUBLIC_PORTS_ENV) if raw is None else raw
    ports: Set[int] = set()
    if not raw_value or not raw_value.strip():
        return ports

    for token in raw_value.split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        try:
            port = int(cleaned)
        except ValueError:
            logger.warning("Ignoring invalid port entry in ALLOWED_PUBLIC_PORTS: %s", cleaned)
            continue
        if 1 <= port <= 65535:
            ports.add(port)
        else:
            logger.warning("Ignoring out-of-range port in ALLOWED_PUBLIC_PORTS: %d", port)
    return ports


class CISSecurityAnalyzer:
    """Performs compliance analysis on EC2 Security Group configurations."""

    def __init__(self, allowed_public_ports: Optional[Iterable[int]] = None) -> None:
        if allowed_public_ports is not None:
            self.allowed_public_ports: Set[int] = {int(p) for p in allowed_public_ports}
        else:
            self.allowed_public_ports = parse_allowed_public_ports()

    @staticmethod
    def _is_port_in_range(port: int, from_port: int, to_port: int) -> bool:
        return from_port <= port <= to_port

    @staticmethod
    def _is_range_whitelisted(
        from_port: int, to_port: int, allowed_ports: Set[int]
    ) -> bool:
        if not allowed_ports or from_port > to_port:
            return False
        if (to_port - from_port + 1) > len(allowed_ports):
            return False
        return all(port in allowed_ports for port in range(from_port, to_port + 1))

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

    @staticmethod
    def _build_revoke_permission(
        perm: Dict[str, Any], cidr: str, is_ipv6: bool
    ) -> Dict[str, Any]:
        """Builds an exact EC2 revoke_security_group_ingress IpPermission payload."""
        protocol = str(perm.get("IpProtocol", ""))
        revoke_perm: Dict[str, Any] = {"IpProtocol": protocol}
        if protocol != "-1":
            if perm.get("FromPort") is not None:
                revoke_perm["FromPort"] = perm["FromPort"]
            if perm.get("ToPort") is not None:
                revoke_perm["ToPort"] = perm["ToPort"]
        if is_ipv6:
            revoke_perm["Ipv6Ranges"] = [{"CidrIpv6": cidr}]
        else:
            revoke_perm["IpRanges"] = [{"CidrIp": cidr}]
        return revoke_perm

    def analyze_security_groups(
        self, security_groups: List[Dict[str, Any]], target_vpc_id: str = ""
    ) -> List[Dict[str, Any]]:
        """
        Scans security group ingress permissions for non-compliant public exposures
        using a per-SG whitelist (web-server-sg allows configured ports; all others deny all).
        """
        violations: List[Dict[str, Any]] = []

        for sg in security_groups:
            sg_id = sg.get("GroupId", "")
            sg_name = sg.get("GroupName", "")
            vpc_id = sg.get("VpcId", target_vpc_id)
            sg_allowed_ports = (
                self.allowed_public_ports if sg_name == PUBLIC_WEB_SG_NAME else set()
            )

            for perm in sg.get("IpPermissions", []):
                protocol = str(perm.get("IpProtocol", ""))
                from_port = perm.get("FromPort")
                to_port = perm.get("ToPort")

                exposed_cidrs = [
                    (ip_range.get("CidrIp", ""), False)
                    for ip_range in perm.get("IpRanges", [])
                    if self._is_broad_public_cidr(ip_range.get("CidrIp", ""))
                ]
                exposed_cidrs.extend([
                    (ipv6_range.get("CidrIpv6", ""), True)
                    for ipv6_range in perm.get("Ipv6Ranges", [])
                    if self._is_broad_public_cidr(ipv6_range.get("CidrIpv6", ""))
                ])

                if not exposed_cidrs:
                    continue

                for cidr, is_ipv6 in exposed_cidrs:
                    revoke_permission = self._build_revoke_permission(
                        perm, cidr, is_ipv6
                    )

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
                            "recommended_action": "RESTRICT_SECURITY_GROUP_INGRESS",
                            "revoke_permission": revoke_permission,
                        })
                        continue

                    if from_port is None or to_port is None:
                        violations.append({
                            "incident_id": f"INC-{uuid.uuid4().hex[:8].upper()}",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "resource_type": "AWS::EC2::SecurityGroup",
                            "resource_id": sg_id,
                            "resource_name": sg_name,
                            "vpc_id": vpc_id,
                            "violation_type": "CIS_UNAUTHORIZED_PUBLIC_PORT_EXPOSED",
                            "violating_port": "UNKNOWN",
                            "protocol": protocol,
                            "cidr_range": cidr,
                            "severity": "HIGH",
                            "benchmark": "CIS / Unauthorized Public Port Exposed",
                            "description": f"Protocol {protocol} open to broad public CIDR ({cidr}) outside SG whitelist.",
                            "recommended_action": "REVOKE_UNAUTHORIZED_PUBLIC_INGRESS",
                            "revoke_permission": revoke_permission,
                        })
                        continue

                    if self._is_range_whitelisted(from_port, to_port, sg_allowed_ports):
                        continue

                    matched_sensitive = False
                    for port, meta in SENSITIVE_PORTS.items():
                        if self._is_port_in_range(port, from_port, to_port):
                            matched_sensitive = True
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
                                "recommended_action": meta["recommendation"],
                                "revoke_permission": revoke_permission,
                            })

                    if not matched_sensitive:
                        port_label: Any = (
                            from_port if from_port == to_port else f"{from_port}-{to_port}"
                        )
                        violations.append({
                            "incident_id": f"INC-{uuid.uuid4().hex[:8].upper()}",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "resource_type": "AWS::EC2::SecurityGroup",
                            "resource_id": sg_id,
                            "resource_name": sg_name,
                            "vpc_id": vpc_id,
                            "violation_type": "CIS_UNAUTHORIZED_PUBLIC_PORT_EXPOSED",
                            "violating_port": port_label,
                            "protocol": protocol,
                            "cidr_range": cidr,
                            "severity": "HIGH",
                            "benchmark": "CIS / Unauthorized Public Port Exposed",
                            "description": (
                                f"Port {port_label} ({protocol}) open to broad public CIDR ({cidr}) "
                                f"outside whitelist for {sg_name or sg_id}."
                            ),
                            "recommended_action": "REVOKE_UNAUTHORIZED_PUBLIC_INGRESS",
                            "revoke_permission": revoke_permission,
                        })

        logger.info("Analysis completed. Found %d security violations", len(violations))
        return violations
