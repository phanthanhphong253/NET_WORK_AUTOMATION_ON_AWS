"""
AIOps Engine Lambda Handler.
Coordinates Two-Speed Active Defense: Fast Path deterministic containment
and webhook alerting, followed by Slow Path Gemini + GitHub Auto-PR remediation.
"""

from collections import defaultdict
from datetime import datetime, timezone
import json
import logging
import os
from typing import Any, Dict, Iterable, List, Optional

from analyzer import CISSecurityAnalyzer
from collector import AWSResourceCollector
from containment import AlertWebhookNotifier, FastPathRevoker
from generator import GeminiRemediationGenerator
from github_client import GitHubPRDispatcher
from healer import WebIngressHealer

logger = logging.getLogger()
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

SUPPORTED_CLOUDTRAIL_EVENTS = {
    "AuthorizeSecurityGroupIngress",
    "ModifySecurityGroupRules",
    "RevokeSecurityGroupIngress",
}

collector = AWSResourceCollector()
analyzer = CISSecurityAnalyzer()
revoker = FastPathRevoker()
healer = WebIngressHealer()
notifier = AlertWebhookNotifier()
generator = GeminiRemediationGenerator()
github_client = GitHubPRDispatcher()


def _extract_cloudtrail_context(event: Dict[str, Any]) -> Dict[str, Any]:
    """Extracts CloudTrail actor/event metadata and target SG ID from EventBridge events."""
    default_context: Dict[str, Any] = {
        "trigger_source": "SCHEDULED",
        "event_name": None,
        "actor": None,
        "source_ip": None,
        "event_time": None,
        "target_sg_id": None,
        "error_code": None,
    }
    if not isinstance(event, dict):
        return default_context

    detail = event.get("detail")
    if not isinstance(detail, dict):
        return default_context

    event_name = detail.get("eventName")
    is_cloudtrail = (
        event.get("detail-type") == "AWS API Call via CloudTrail"
        or event_name in SUPPORTED_CLOUDTRAIL_EVENTS
    )
    if not is_cloudtrail:
        return default_context

    user_identity = detail.get("userIdentity") or {}
    actor = (
        user_identity.get("arn")
        or user_identity.get("userName")
        or user_identity.get("principalId")
    )
    request_params = detail.get("requestParameters") or {}
    target_sg_id: Optional[str] = request_params.get("groupId")
    if not target_sg_id and event_name == "ModifySecurityGroupRules":
        modify_req = request_params.get("ModifySecurityGroupRulesRequest") or {}
        if isinstance(modify_req, dict):
            target_sg_id = modify_req.get("GroupId") or modify_req.get("groupId")

    return {
        "trigger_source": "CLOUDTRAIL_REALTIME",
        "event_name": event_name,
        "actor": actor,
        "source_ip": detail.get("sourceIPAddress"),
        "event_time": detail.get("eventTime") or event.get("time"),
        "target_sg_id": target_sg_id,
        "error_code": detail.get("errorCode"),
    }


def _group_violations_by_sg(
    violations: List[Dict[str, Any]]
) -> Dict[str, List[Dict[str, Any]]]:
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for violation in violations:
        sg_id = violation.get("resource_id") or "unknown-sg"
        grouped[sg_id].append(violation)
    return grouped


def _run_fast_path(
    grouped: Dict[str, List[Dict[str, Any]]],
    auto_revoke: bool,
    trigger_context: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Executes deterministic ingress revocation and fault-isolated webhook alerts."""
    containment_results: List[Dict[str, Any]] = []
    for sg_id, sg_violations in grouped.items():
        if auto_revoke:
            raw_result = revoker.revoke_violations(sg_id, sg_violations)
            result = dict(raw_result) if isinstance(raw_result, dict) else {
                "resource_id": sg_id,
                "status": "REVOKE_FAILED",
            }
        else:
            result = {
                "resource_id": sg_id,
                "status": "SKIPPED_AUTO_REVOKE_DISABLED",
            }

        try:
            alert_result = notifier.send_alert(
                sg_id=sg_id,
                violations=sg_violations,
                containment_result=result,
                incident_context=trigger_context,
            )
            result["alert_status"] = (
                alert_result.get("status", "UNKNOWN")
                if isinstance(alert_result, dict)
                else "UNKNOWN"
            )
        except Exception as err:
            logger.warning("Fast Path alert failed for %s: %s", sg_id, err)
            result["alert_status"] = "ALERT_FAILED"

        containment_results.append(result)
    return containment_results


def _run_self_healing(
    security_groups: List[Dict[str, Any]],
    trigger_context: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """Re-opens required public ports missing from web-server-sg and sends alerts."""
    healing_results: List[Dict[str, Any]] = []
    for sg in security_groups:
        sg_id = sg.get("GroupId", "unknown-sg")
        for port in healer.find_missing_ports(sg):
            result = healer.restore_port(sg_id, port)
            if result["status"] != "ALREADY_HEALED":
                try:
                    alert = notifier.send_alert(
                        sg_id=sg_id,
                        violations=[
                            {
                                "violating_port": port,
                                "protocol": "tcp",
                                "cidr_range": "0.0.0.0/0",
                            }
                        ],
                        containment_result=result,
                        incident_context=trigger_context,
                    )
                    result["alert_status"] = alert.get("status", "UNKNOWN")
                except Exception as err:
                    logger.warning("Self-Healing alert failed for %s: %s", sg_id, err)
                    result["alert_status"] = "ALERT_FAILED"
            healing_results.append(result)
    return healing_results


def _format_pr_body(
    sg_id: str,
    sg_violations: List[Dict[str, Any]],
    explanation_markdown: str,
) -> str:
    """Formats a clear Markdown Pull Request body for Admin review."""
    summary_lines = [
        "| Incident ID | Port | Protocol | CIDR | Severity | Benchmark |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in sg_violations:
        summary_lines.append(
            f"| `{item.get('incident_id', '-')}` "
            f"| `{item.get('violating_port', '-')}` "
            f"| `{item.get('protocol', '-')}` "
            f"| `{item.get('cidr_range', '-')}` "
            f"| **{item.get('severity', '-')}** "
            f"| {item.get('benchmark', '-')} |"
        )

    table = "\n".join(summary_lines)
    return (
        f"## AIOps Auto-Remediation Report (`{sg_id}`)\n\n"
        f"{table}\n\n"
        f"### Giải trình & Khuyến nghị từ Gemini AIOps\n\n"
        f"{explanation_markdown}\n\n"
        f"---\n"
        f"> **Human-in-the-Loop:** PR này được tạo tự động bởi `aiops-engine`. "
        f"Vui lòng kiểm tra `terraform plan` trên PR và phê duyệt (Approve & Merge) trước khi áp dụng lên AWS.\n"
    )


def _get_allowed_public_ports() -> Optional[List[int]]:
    raw_ports = getattr(analyzer, "allowed_public_ports", None)
    if isinstance(raw_ports, (set, list, tuple, frozenset)):
        return sorted(raw_ports)
    return None


def _remediate_security_group(
    sg_id: str,
    sg_violations: List[Dict[str, Any]],
    target_file: str,
    incident_context: Optional[Dict[str, Any]] = None,
    allowed_public_ports: Optional[Iterable[int]] = None,
) -> Dict[str, Any]:
    """Runs idempotency check, Gemini HCL generation, and PR creation for one SG."""
    branch_name = f"ai-remediation/fix-sg-{sg_id}"

    existing_pr = github_client.has_open_pr(branch_name)
    if existing_pr:
        logger.info(
            "Idempotency Guard: open PR #%s already exists for %s (%s).",
            existing_pr.get("number"),
            sg_id,
            existing_pr.get("html_url"),
        )
        return {
            "resource_id": sg_id,
            "status": "SKIPPED_PR_EXISTS",
            "branch": branch_name,
            "pr_number": existing_pr.get("number"),
            "pr_url": existing_pr.get("html_url"),
        }

    current_tf, file_sha = github_client.get_file_content(target_file)
    remediation = generator.generate_remediation(
        violations=sg_violations,
        current_tf_content=current_tf,
        file_path=target_file,
        incident_context=incident_context,
        allowed_public_ports=allowed_public_ports,
    )

    if not remediation["has_code_fix"]:
        logger.warning(
            "Out-of-Band Drift detected for %s: %s is already compliant.",
            sg_id,
            target_file,
        )
        return {
            "resource_id": sg_id,
            "status": "DRIFT_ONLY_NO_IAC_CHANGE",
            "explanation": remediation["explanation_markdown"],
        }

    github_client.create_branch(branch_name)
    github_client.commit_file(
        file_path=target_file,
        content=remediation["patched_hcl"],
        message=f"fix(security): remediate CIS violation for {sg_id}",
        branch=branch_name,
        sha=file_sha,
    )

    pr_body = _format_pr_body(
        sg_id=sg_id,
        sg_violations=sg_violations,
        explanation_markdown=remediation["explanation_markdown"],
    )
    pr = github_client.create_pull_request(
        title=remediation["pr_title"],
        body=pr_body,
        head=branch_name,
    )
    logger.info(
        "Created remediation PR #%s for %s: %s",
        pr.get("number"),
        sg_id,
        pr.get("html_url"),
    )
    return {
        "resource_id": sg_id,
        "status": "PR_CREATED",
        "branch": branch_name,
        "pr_number": pr.get("number"),
        "pr_url": pr.get("html_url"),
    }


def _dispatch_remediations(
    grouped: Dict[str, List[Dict[str, Any]]],
    trigger_context: Dict[str, Any],
    containment_by_sg: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Dispatches Slow Path Gemini + GitHub Auto-PR remediation per violated SG."""
    target_file = os.getenv("TARGET_SECURITY_FILE", "security.tf")
    allowed_ports = _get_allowed_public_ports()
    results: List[Dict[str, Any]] = []
    for sg_id, sg_violations in grouped.items():
        containment_status = containment_by_sg.get(sg_id, {}).get("status")
        incident_context = dict(trigger_context)
        incident_context["fast_path_revoked"] = containment_status in {
            "REVOKED",
            "ALREADY_REVOKED",
        }
        incident_context["containment_status"] = containment_status
        try:
            results.append(
                _remediate_security_group(
                    sg_id=sg_id,
                    sg_violations=sg_violations,
                    target_file=target_file,
                    incident_context=incident_context,
                    allowed_public_ports=allowed_ports,
                )
            )
        except Exception as err:
            logger.error("Remediation failed for %s: %s", sg_id, err, exc_info=True)
            results.append(
                {
                    "resource_id": sg_id,
                    "status": "REMEDIATION_FAILED",
                    "error": str(err),
                }
            )
    return results


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Entry point for AIOps engine execution.
    Triggered in near real-time by CloudTrail/EventBridge or periodically by schedule.
    """
    event = event or {}
    trigger_context = _extract_cloudtrail_context(event)

    if trigger_context.get("error_code"):
        logger.info(
            "Skipping CloudTrail event %s due to API errorCode: %s",
            trigger_context.get("event_name"),
            trigger_context.get("error_code"),
        )
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({
                "status": "SKIPPED_API_ERROR",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "trigger_context": trigger_context,
                "containment": [],
                "remediations": [],
            }),
        }

    target_vpc_id = event.get("vpc_id") or os.getenv("VPC_ID", "")
    auto_revoke_env = os.getenv("AUTO_REVOKE", "true").lower() == "true"
    auto_revoke = bool(event.get("auto_revoke", auto_revoke_env))
    auto_remediate_env = os.getenv("AUTO_REMEDIATE", "true").lower() == "true"
    auto_remediate = bool(event.get("auto_remediate", auto_remediate_env))
    auto_heal_env = os.getenv("AUTO_HEAL", "true").lower() == "true"
    auto_heal = bool(event.get("auto_heal", auto_heal_env))
    logger.info(
        "Executing AIOps scan (trigger=%s, vpc=%s, target_sg=%s)",
        trigger_context.get("trigger_source"),
        target_vpc_id,
        trigger_context.get("target_sg_id"),
    )

    try:
        security_groups = collector.get_security_groups(
            vpc_id=target_vpc_id if target_vpc_id else None
        )
        target_sg_id = trigger_context.get("target_sg_id")
        if target_sg_id:
            security_groups = [
                sg for sg in security_groups if sg.get("GroupId") == target_sg_id
            ]

        violations = analyzer.analyze_security_groups(
            security_groups=security_groups,
            target_vpc_id=target_vpc_id,
        )

        containment: List[Dict[str, Any]] = []
        healing: List[Dict[str, Any]] = []
        remediations: List[Dict[str, Any]] = []
        if violations:
            logger.warning(
                "AIOps scan detected %d security violation(s): %s",
                len(violations),
                json.dumps(violations, indent=2),
            )
            grouped = _group_violations_by_sg(violations)
            containment = _run_fast_path(
                grouped=grouped,
                auto_revoke=auto_revoke,
                trigger_context=trigger_context,
            )
            containment_by_sg = {
                item["resource_id"]: item for item in containment if "resource_id" in item
            }
        else:
            logger.info("AIOps scan passed. No CIS security violations found.")

        # Heal before the Slow Path so the website never waits for Gemini or GitHub.
        if auto_heal:
            healing = _run_self_healing(security_groups, trigger_context)

        if violations and auto_remediate:
            remediations = _dispatch_remediations(
                grouped=grouped,
                trigger_context=trigger_context,
                containment_by_sg=containment_by_sg,
            )

        scan_result = {
            "status": "COMPLETED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "vpc_id": target_vpc_id,
            "trigger_context": trigger_context,
            "total_security_groups_scanned": len(security_groups),
            "total_violations_detected": len(violations),
            "violations": violations,
            "containment": containment,
            "healing": healing,
            "remediations": remediations,
        }

        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps(scan_result),
        }

    except Exception as err:
        logger.error("AIOps engine execution failed: %s", err, exc_info=True)
        return {
            "statusCode": 500,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"status": "ERROR", "message": str(err)}),
        }
