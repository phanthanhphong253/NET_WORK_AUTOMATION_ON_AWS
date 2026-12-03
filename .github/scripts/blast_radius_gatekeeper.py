"""
Blast Radius Gatekeeper for Terraform plans.

Evaluates Terraform `plan.json` (`terraform show -json tfplan`) before PR approval:
1. All runs: blocks any destroy or force-replacement (`delete` action) on core
   networking resources (`aws_vpc`, `aws_subnet`, `aws_internet_gateway`).
2. AI remediation PRs (`ai-remediation/*`): forbids all `delete` actions and
   restricts infrastructure modifications strictly to `aws_security_group`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROTECTED_CORE_TYPES = frozenset({
    "aws_vpc",
    "aws_subnet",
    "aws_internet_gateway",
})

AI_REMEDIATION_ALLOWED_TYPES = frozenset({
    "aws_security_group",
})

AI_BRANCH_PREFIX = "ai-remediation/"
READ_ONLY_ACTIONS = frozenset({"no-op", "read"})


def is_mutating(actions: list[str]) -> bool:
    """Return True if a resource change mutates state (create, update, delete)."""
    return any(action not in READ_ONLY_ACTIONS for action in actions)


def evaluate_plan(
    plan_data: dict[str, Any],
    head_ref: str = "",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """
    Evaluate a parsed Terraform JSON plan against Blast Radius guardrails.

    Returns (violations, summary) where violations is a list of blocking findings.
    """
    is_ai_pr = head_ref.startswith(AI_BRANCH_PREFIX)
    resource_changes = plan_data.get("resource_changes") or []

    violations: list[dict[str, Any]] = []
    mutating_resources: list[dict[str, Any]] = []

    for rc in resource_changes:
        actions = (rc.get("change") or {}).get("actions") or []
        if not is_mutating(actions):
            continue

        address = rc.get("address", "<unknown>")
        resource_type = rc.get("type", "<unknown>")
        mutating_resources.append({
            "address": address,
            "type": resource_type,
            "actions": actions,
        })

        has_delete = "delete" in actions

        if has_delete and resource_type in PROTECTED_CORE_TYPES:
            violations.append({
                "rule": "CORE_RESOURCE_DELETE_BLOCKED",
                "address": address,
                "type": resource_type,
                "actions": actions,
                "message": (
                    f"Blocked destructive action {actions} on protected core "
                    f"networking resource '{address}' ({resource_type})."
                ),
            })
            continue

        if is_ai_pr:
            if has_delete:
                violations.append({
                    "rule": "AI_REMEDIATION_DELETE_BLOCKED",
                    "address": address,
                    "type": resource_type,
                    "actions": actions,
                    "message": (
                        f"AI remediation branch '{head_ref}' cannot perform "
                        f"destructive action {actions} on '{address}' ({resource_type})."
                    ),
                })
            elif resource_type not in AI_REMEDIATION_ALLOWED_TYPES:
                violations.append({
                    "rule": "AI_REMEDIATION_OUT_OF_SCOPE",
                    "address": address,
                    "type": resource_type,
                    "actions": actions,
                    "message": (
                        f"AI remediation branch '{head_ref}' may only modify "
                        f"{sorted(AI_REMEDIATION_ALLOWED_TYPES)}, found '{address}' ({resource_type})."
                    ),
                })

    summary = {
        "head_ref": head_ref or "<none>",
        "is_ai_remediation_pr": is_ai_pr,
        "mutating_count": len(mutating_resources),
        "mutating_resources": mutating_resources,
        "violation_count": len(violations),
        "passed": len(violations) == 0,
    }
    return violations, summary


def format_markdown_report(
    violations: list[dict[str, Any]],
    summary: dict[str, Any],
) -> str:
    """Format a concise Markdown report suitable for GitHub Step Summary or PR comments."""
    status_badge = "PASS" if summary["passed"] else "BLOCKED"
    lines = [
        f"### Blast Radius Gatekeeper: `{status_badge}`",
        f"- **Branch:** `{summary['head_ref']}` (AI Remediation Scope: `{summary['is_ai_remediation_pr']}`)",
        f"- **Mutating Resource Changes:** {summary['mutating_count']}",
    ]

    if summary["mutating_resources"]:
        lines.append("- **Planned Mutations:**")
        for item in summary["mutating_resources"]:
            lines.append(f"  - `{item['address']}` (`{item['type']}`): `{item['actions']}`")

    if violations:
        lines.append("")
        lines.append("#### Blocking Violations")
        for v in violations:
            lines.append(f"- **[{v['rule']}]** {v['message']}")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate Terraform plan.json against Blast Radius policies."
    )
    parser.add_argument(
        "--plan",
        default="plan.json",
        help="Path to Terraform JSON plan file generated by `terraform show -json`.",
    )
    parser.add_argument(
        "--head-ref",
        default="",
        help="Pull request source branch name (e.g. github.head_ref).",
    )
    parser.add_argument(
        "--summary-file",
        default="",
        help="Optional Markdown file path to append the gatekeeper report.",
    )
    parser.add_argument(
        "--markdown-out",
        default="",
        help="Optional Markdown file path to write (overwrite) the gatekeeper report.",
    )
    args = parser.parse_args(argv)

    plan_path = Path(args.plan)
    if not plan_path.is_file():
        print(f"ERROR: Plan JSON file not found: {plan_path}", file=sys.stderr)
        return 2

    try:
        plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"ERROR: Invalid JSON in {plan_path}: {exc}", file=sys.stderr)
        return 2

    violations, summary = evaluate_plan(plan_data, head_ref=args.head_ref)
    report = format_markdown_report(violations, summary)
    print(report)

    if args.markdown_out:
        Path(args.markdown_out).write_text(report, encoding="utf-8")

    if args.summary_file:
        summary_path = Path(args.summary_file)
        with summary_path.open("a", encoding="utf-8") as handle:
            handle.write(report)

    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
