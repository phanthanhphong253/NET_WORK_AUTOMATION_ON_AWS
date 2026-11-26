"""
AIOps Engine Lambda Handler.
Scans AWS environment for security compliance and triggers Gemini + GitHub Auto-PR workflows.
"""

from collections import defaultdict
from datetime import datetime, timezone
import json
import logging
import os
from typing import Any, Dict, List

from analyzer import CISSecurityAnalyzer
from collector import AWSResourceCollector
from generator import GeminiRemediationGenerator
from github_client import GitHubPRDispatcher

logger = logging.getLogger()
logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))

collector = AWSResourceCollector()
analyzer = CISSecurityAnalyzer()
generator = GeminiRemediationGenerator()
github_client = GitHubPRDispatcher()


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
        f"## 🛡️ AIOps Auto-Remediation Report (`{sg_id}`)\n\n"
        f"{table}\n\n"
        f"### 🤖 Giải trình & Khuyến nghị từ Gemini AIOps\n\n"
        f"{explanation_markdown}\n\n"
        f"---\n"
        f"> **Human-in-the-Loop:** PR này được tạo tự động bởi `aiops-engine`. "
        f"Vui lòng kiểm tra `terraform plan` trên PR và phê duyệt (Approve & Merge) trước khi áp dụng lên AWS.\n"
    )


def _remediate_security_group(
    sg_id: str,
    sg_violations: List[Dict[str, Any]],
    target_file: str,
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


def _dispatch_remediations(violations: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Groups violations by Security Group ID and dispatches remediation PRs."""
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for violation in violations:
        sg_id = violation.get("resource_id") or "unknown-sg"
        grouped[sg_id].append(violation)

    target_file = os.getenv("TARGET_SECURITY_FILE", "security.tf")
    results: List[Dict[str, Any]] = []
    for sg_id, sg_violations in grouped.items():
        try:
            results.append(
                _remediate_security_group(sg_id, sg_violations, target_file)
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
    Triggered periodically by EventBridge or on-demand via API invocation.
    """
    event = event or {}
    target_vpc_id = event.get("vpc_id") or os.getenv("VPC_ID", "")
    auto_remediate_env = os.getenv("AUTO_REMEDIATE", "true").lower() == "true"
    auto_remediate = bool(event.get("auto_remediate", auto_remediate_env))
    logger.info("Executing AIOps compliance scan for VPC: %s", target_vpc_id)

    try:
        security_groups = collector.get_security_groups(
            vpc_id=target_vpc_id if target_vpc_id else None
        )

        violations = analyzer.analyze_security_groups(
            security_groups=security_groups,
            target_vpc_id=target_vpc_id,
        )

        remediations: List[Dict[str, Any]] = []
        if violations:
            logger.warning(
                "AIOps scan detected %d security violation(s): %s",
                len(violations),
                json.dumps(violations, indent=2),
            )
            if auto_remediate:
                remediations = _dispatch_remediations(violations)
        else:
            logger.info("AIOps scan passed. No CIS security violations found.")

        scan_result = {
            "status": "COMPLETED",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "vpc_id": target_vpc_id,
            "total_security_groups_scanned": len(security_groups),
            "total_violations_detected": len(violations),
            "violations": violations,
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
