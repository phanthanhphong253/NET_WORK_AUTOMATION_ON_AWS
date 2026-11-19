"""
AIOps Engine Lambda Handler.
Scans AWS environment for security compliance and triggers remediation workflows.
"""

from datetime import datetime, timezone
import json
import logging
import os
from typing import Any, Dict

from analyzer import CISSecurityAnalyzer
from collector import AWSResourceCollector

logger = logging.getLogger()
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

collector = AWSResourceCollector()
analyzer = CISSecurityAnalyzer()


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Entry point for AIOps engine execution.
    Triggered periodically by EventBridge or on-demand via API invocation.
    """
    target_vpc_id = event.get("vpc_id") or os.getenv("VPC_ID", "")
    logger.info("Executing AIOps compliance scan for VPC: %s", target_vpc_id)

    try:
        # Collect configuration telemetry
        security_groups = collector.get_security_groups(vpc_id=target_vpc_id if target_vpc_id else None)

        # Evaluate against CIS security baselines
        violations = analyzer.analyze_security_groups(
            security_groups=security_groups,
            target_vpc_id=target_vpc_id
        )

        scan_result = {
            "status": "COMPLETED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "vpc_id": target_vpc_id,
            "total_security_groups_scanned": len(security_groups),
            "total_violations_detected": len(violations),
            "violations": violations
        }

        if violations:
            logger.warning(
                "AIOps scan detected %d security violation(s): %s",
                len(violations),
                json.dumps(violations, indent=2)
            )
        else:
            logger.info("AIOps scan passed. No CIS security violations found.")

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(scan_result)
        }

    except Exception as err:
        logger.error("AIOps engine execution failed: %s", err, exc_info=True)
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"status": "ERROR", "message": str(err)})
        }
