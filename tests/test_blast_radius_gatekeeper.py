"""
Unit tests for Blast Radius Gatekeeper (.github/scripts/blast_radius_gatekeeper.py).
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_PATH = Path(__file__).resolve().parent.parent / ".github" / "scripts"
if str(SCRIPTS_PATH) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_PATH))

import blast_radius_gatekeeper as gatekeeper  # noqa: E402


def _make_plan(*changes: tuple[str, str, list[str]]) -> dict:
    return {
        "resource_changes": [
            {
                "address": address,
                "type": rtype,
                "change": {"actions": actions},
            }
            for address, rtype, actions in changes
        ]
    }


class TestBlastRadiusGatekeeper(unittest.TestCase):
    def test_allows_human_pr_with_no_core_deletes(self):
        plan = _make_plan(
            ("data.aws_ami.amazon_linux_2023", "aws_ami", ["read"]),
            ("aws_security_group.web_sg", "aws_security_group", ["update"]),
            ("aws_instance.web_server[0]", "aws_instance", ["create"]),
        )
        violations, summary = gatekeeper.evaluate_plan(plan, head_ref="feat/week4-guardrails")
        self.assertTrue(summary["passed"])
        self.assertEqual(violations, [])
        self.assertEqual(summary["mutating_count"], 2)

    def test_blocks_core_vpc_delete_or_replace_on_any_pr(self):
        for rtype in ("aws_vpc", "aws_subnet", "aws_internet_gateway"):
            plan = _make_plan(
                (f"{rtype}.main", rtype, ["delete", "create"]),
            )
            violations, summary = gatekeeper.evaluate_plan(plan, head_ref="feat/human-change")
            self.assertFalse(summary["passed"])
            self.assertEqual(len(violations), 1)
            self.assertEqual(violations[0]["rule"], "CORE_RESOURCE_DELETE_BLOCKED")

    def test_allows_ai_remediation_sg_in_place_update_and_data_reads(self):
        plan = _make_plan(
            ("data.aws_ami.amazon_linux_2023", "aws_ami", ["read"]),
            ("aws_vpc.main_network", "aws_vpc", ["no-op"]),
            ("aws_security_group.web_sg", "aws_security_group", ["update"]),
        )
        violations, summary = gatekeeper.evaluate_plan(
            plan, head_ref="ai-remediation/fix-sg-0123"
        )
        self.assertTrue(summary["passed"])
        self.assertEqual(violations, [])

    def test_blocks_ai_remediation_sg_delete_or_replace(self):
        plan = _make_plan(
            ("aws_security_group.web_sg", "aws_security_group", ["delete", "create"]),
        )
        violations, summary = gatekeeper.evaluate_plan(
            plan, head_ref="ai-remediation/fix-sg-0123"
        )
        self.assertFalse(summary["passed"])
        self.assertEqual(violations[0]["rule"], "AI_REMEDIATION_DELETE_BLOCKED")

    def test_blocks_ai_remediation_out_of_scope_resource_change(self):
        plan = _make_plan(
            ("aws_security_group.web_sg", "aws_security_group", ["update"]),
            ("aws_instance.web_server[0]", "aws_instance", ["create"]),
        )
        violations, summary = gatekeeper.evaluate_plan(
            plan, head_ref="ai-remediation/fix-sg-0123"
        )
        self.assertFalse(summary["passed"])
        self.assertEqual(violations[0]["rule"], "AI_REMEDIATION_OUT_OF_SCOPE")

    def test_cli_exit_codes_and_summary_file(self):
        plan = _make_plan(("aws_vpc.main_network", "aws_vpc", ["delete"]))
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            plan_file = tmp / "plan.json"
            summary_file = tmp / "summary.md"
            markdown_out = tmp / "report.md"
            plan_file.write_text(json.dumps(plan), encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                exit_code = gatekeeper.main([
                    "--plan", str(plan_file),
                    "--head-ref", "feat/risky",
                    "--summary-file", str(summary_file),
                    "--markdown-out", str(markdown_out),
                ])
            self.assertEqual(exit_code, 1)
            self.assertIn("BLOCKED", summary_file.read_text(encoding="utf-8"))
            self.assertIn("BLOCKED", markdown_out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
