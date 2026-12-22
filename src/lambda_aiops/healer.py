"""
Self-Healing Engine for the public web Security Group.
Re-opens required public ingress rules (HTTPS 443) that were removed out-of-band,
using the exact rule declared in security.tf so Terraform sees no drift.
"""

import logging
import os
import time
from typing import Any, Dict, Iterable, List, Optional

import boto3
from botocore.exceptions import ClientError

from analyzer import PUBLIC_WEB_SG_NAME, parse_allowed_public_ports

logger = logging.getLogger(__name__)

PUBLIC_CIDR = "0.0.0.0/0"
# Must match the ingress description in security.tf, otherwise `terraform plan` reports drift.
RULE_DESCRIPTIONS = {443: "Allow public HTTPS traffic to web showcase"}


class WebIngressHealer:
    """Restores missing public ingress rules on web-server-sg only."""

    def __init__(
        self,
        ec2_client: Optional[Any] = None,
        required_ports: Optional[Iterable[int]] = None,
    ) -> None:
        self._ec2 = ec2_client
        if required_ports is None:
            required_ports = parse_allowed_public_ports(
                os.getenv("REQUIRED_PUBLIC_PORTS", "443")
            )
        # Never heal a port the analyzer would revoke, or the two would fight each other.
        self.required_ports = sorted(set(required_ports) & parse_allowed_public_ports())

    @property
    def ec2(self) -> Any:
        if self._ec2 is None:
            self._ec2 = boto3.client("ec2")
        return self._ec2

    @staticmethod
    def _has_public_rule(permissions: List[Dict[str, Any]], port: int) -> bool:
        """True only for an exact tcp/port rule: broader rules get revoked by the Fast Path."""
        return any(
            perm.get("IpProtocol") == "tcp"
            and perm.get("FromPort") == port
            and perm.get("ToPort") == port
            and any(r.get("CidrIp") == PUBLIC_CIDR for r in perm.get("IpRanges", []))
            for perm in permissions
        )

    def find_missing_ports(self, security_group: Dict[str, Any]) -> List[int]:
        """Returns required public ports that are closed on the web Security Group."""
        permissions = security_group.get("IpPermissions")
        if security_group.get("GroupName") != PUBLIC_WEB_SG_NAME or permissions is None:
            return []
        return [
            port
            for port in self.required_ports
            if not self._has_public_rule(permissions, port)
        ]

    def restore_port(self, sg_id: str, port: int) -> Dict[str, Any]:
        """Re-opens one required port. Never raises; duplicates count as already healed."""
        start = time.perf_counter()
        ip_range = {"CidrIp": PUBLIC_CIDR}
        if port in RULE_DESCRIPTIONS:
            ip_range["Description"] = RULE_DESCRIPTIONS[port]

        result: Dict[str, Any] = {"resource_id": sg_id, "port": port}
        try:
            self.ec2.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[
                    {
                        "IpProtocol": "tcp",
                        "FromPort": port,
                        "ToPort": port,
                        "IpRanges": [ip_range],
                    }
                ],
            )
            result["status"] = "HEALED"
            logger.info("Self-Healing re-opened port %d on %s", port, sg_id)
        except Exception as err:
            code = ""
            if isinstance(err, ClientError):
                code = (err.response or {}).get("Error", {}).get("Code", "")
            if code == "InvalidPermission.Duplicate":
                result["status"] = "ALREADY_HEALED"
            else:
                logger.error("Self-Healing failed on %s port %d: %s", sg_id, port, err)
                result["status"] = "HEAL_FAILED"
                result["error"] = str(err)
        result["containment_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
        return result
