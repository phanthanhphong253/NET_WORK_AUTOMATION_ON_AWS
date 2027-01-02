"""Unit tests for the bounded GitHub Actions AI self-correction script."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / ".github" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import aiops_self_correct as sc  # noqa: E402

SAMPLE_FAILING_TF = """resource "aws_security_group" "web_sg" {
  name = "web-server-sg"
  ingress {
    from_port = 443
    to_port   = 443
    protocol  = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
"""

SAMPLE_FIXED_TF = """resource "aws_security_group" "web_sg" {
  name = "web-server-sg"

  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
"""


def _mock_http_ok():
    resp = MagicMock()
    resp.read.return_value = b"{}"
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestAIOpsSelfCorrect(unittest.TestCase):
    def test_count_retry_attempts(self):
        self.assertEqual(sc.count_retry_attempts([]), 0)
        self.assertEqual(
            sc.count_retry_attempts(["fix(security): remediate CIS violation"]), 0
        )
        self.assertEqual(
            sc.count_retry_attempts(
                ["fix(aiops): auto-correct Tier 2 failure [aiops-retry-1]"]
            ),
            1,
        )
        self.assertEqual(
            sc.count_retry_attempts(
                [
                    "fix(aiops): auto-correct Tier 2 failure [aiops-retry-2]",
                    "fix(aiops): auto-correct Tier 2 failure [aiops-retry-1]",
                ]
            ),
            2,
        )

    def test_run_self_correction_patches_on_first_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tf_path = Path(tmp) / "security.tf"
            tf_path.write_text(SAMPLE_FAILING_TF, encoding="utf-8")

            gemini_stub = MagicMock(
                return_value={
                    "patched_hcl": SAMPLE_FIXED_TF,
                    "fix_summary": "Aligned HCL attributes for terraform fmt.",
                }
            )
            result = sc.run_self_correction(
                target_file=tf_path,
                error_log="Error: terraform fmt check failed",
                branch="ai-remediation/fix-sg-123",
                commit_messages=["fix(security): initial AI fix"],
                max_retries=2,
                api_key="test-key",
                gemini_fn=gemini_stub,
            )

            self.assertEqual(result["action"], "PATCHED")
            self.assertEqual(result["attempt"], 1)
            self.assertIn("[aiops-retry-1]", result["commit_message"])
            self.assertEqual(result["discord_status"], "NOT_NEEDED")
            gemini_stub.assert_called_once()
            updated = tf_path.read_text(encoding="utf-8")
            self.assertIn('resource "aws_security_group" "web_sg"', updated)

    @patch("aiops_self_correct.urllib.request.urlopen")
    def test_circuit_breaker_escalates_and_sends_discord_alert(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_ok()
        with tempfile.TemporaryDirectory() as tmp:
            tf_path = Path(tmp) / "security.tf"
            tf_path.write_text(SAMPLE_FAILING_TF, encoding="utf-8")
            gemini_stub = MagicMock()

            result = sc.run_self_correction(
                target_file=tf_path,
                error_log="Error: Unsupported argument on line 5",
                branch="ai-remediation/fix-sg-123",
                commit_messages=[
                    "fix(aiops): auto-correct Tier 2 failure [aiops-retry-2]",
                    "fix(aiops): auto-correct Tier 2 failure [aiops-retry-1]",
                ],
                max_retries=2,
                webhook_url="https://discord.com/api/webhooks/111/abc",
                pr_number="42",
                pr_url="https://github.com/example/repo/pull/42",
                gemini_fn=gemini_stub,
            )

            self.assertEqual(result["action"], "ESCALATE")
            self.assertEqual(result["attempt"], 2)
            self.assertEqual(result["discord_status"], "ALERT_SENT")
            self.assertIn("ai-needs-human", result["comment_markdown"])
            gemini_stub.assert_not_called()

            req = mock_urlopen.call_args[0][0]
            payload = json.loads(req.data.decode("utf-8"))
            self.assertIn("Circuit Breaker", payload["content"])
            self.assertEqual(payload["embeds"][0]["color"], 0xED4245)
            self.assertIn("PR #42", payload["embeds"][0]["title"])

    @patch("aiops_self_correct.urllib.request.urlopen")
    def test_gemini_error_or_identical_patch_escalates_cleanly(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_ok()
        with tempfile.TemporaryDirectory() as tmp:
            tf_path = Path(tmp) / "security.tf"
            tf_path.write_text(SAMPLE_FIXED_TF, encoding="utf-8")

            for stub in (
                MagicMock(side_effect=RuntimeError("Gemini 503")),
                MagicMock(return_value={"patched_hcl": SAMPLE_FIXED_TF, "fix_summary": "no-op"}),
                MagicMock(return_value={"patched_hcl": "invalid", "fix_summary": "bad"}),
            ):
                result = sc.run_self_correction(
                    target_file=tf_path,
                    error_log="tflint failed",
                    branch="ai-remediation/fix-sg-123",
                    commit_messages=[],
                    max_retries=2,
                    webhook_url="https://discord.com/api/webhooks/111/abc",
                    gemini_fn=stub,
                )
                self.assertEqual(result["action"], "ESCALATE")
                self.assertEqual(result["discord_status"], "ALERT_SENT")

    def test_send_discord_escalation_skips_when_unconfigured(self):
        result = sc.send_discord_escalation(
            webhook_url="",
            pr_number="1",
            pr_url="",
            branch="ai-remediation/test",
            attempts=2,
            max_retries=2,
            reason="Max retries",
            error_excerpt="error",
        )
        self.assertEqual(result["status"], "SKIPPED_NO_WEBHOOK")

    @patch("aiops_self_correct.subprocess.run")
    def test_get_branch_commit_messages_fails_closed(self, mock_run):
        mock_run.return_value = MagicMock(returncode=128, stderr="fatal: bad revision", stdout="")
        with self.assertRaises(RuntimeError):
            sc.get_branch_commit_messages("origin/main")

        mock_run.side_effect = OSError("git not found")
        with self.assertRaises(RuntimeError):
            sc.get_branch_commit_messages("origin/main")

    @patch("aiops_self_correct.urllib.request.urlopen")
    @patch("aiops_self_correct.get_branch_commit_messages")
    def test_main_escalates_on_git_log_failure(self, mock_git_log, mock_urlopen):
        mock_git_log.side_effect = RuntimeError("git log failed")
        mock_urlopen.return_value = _mock_http_ok()
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "result.json"
            with patch.dict(
                "os.environ",
                {"ALERT_WEBHOOK_URL": "https://discord.com/api/webhooks/111/abc"},
                clear=False,
            ):
                rc = sc.main(
                    [
                        "--target-file",
                        str(Path(tmp) / "security.tf"),
                        "--error-log",
                        str(Path(tmp) / "missing.log"),
                        "--branch",
                        "ai-remediation/git-fail",
                        "--output-json",
                        str(out_json),
                    ]
                )
            self.assertEqual(rc, 0)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["action"], "ESCALATE")
            self.assertEqual(data["discord_status"], "ALERT_SENT")
            self.assertIn("git history", data["reason"])

    @patch("aiops_self_correct.urllib.request.urlopen")
    def test_missing_target_file_escalates_cleanly(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_ok()
        with tempfile.TemporaryDirectory() as tmp:
            missing_tf = Path(tmp) / "does_not_exist.tf"
            result = sc.run_self_correction(
                target_file=missing_tf,
                error_log="validate failed",
                branch="ai-remediation/missing-tf",
                commit_messages=[],
                max_retries=2,
                webhook_url="https://discord.com/api/webhooks/111/abc",
                gemini_fn=MagicMock(),
            )
            self.assertEqual(result["action"], "ESCALATE")
            self.assertEqual(result["discord_status"], "ALERT_SENT")
            self.assertEqual(result["attempt"], 1)

    def test_truncate_tail_exact_bound(self):
        long_log = "X" * 1000 + "TAIL_SENTINEL"
        for limit in (0, 5, 18, 50, 880):
            out = sc.truncate_tail(long_log, limit)
            self.assertLessEqual(len(out), limit)
        out_880 = sc.truncate_tail(long_log, 880)
        self.assertTrue(out_880.endswith("TAIL_SENTINEL"))
        self.assertEqual(sc.truncate_tail("short", 100), "short")

    @patch("aiops_self_correct.urllib.request.urlopen")
    def test_discord_preserves_tail_escapes_backticks_and_caps_fields(self, mock_urlopen):
        mock_urlopen.return_value = _mock_http_ok()
        long_log = ("A" * 1500) + "\n```hcl\nFINAL_SENTINEL_123\n"
        sc.send_discord_escalation(
            webhook_url="https://discord.com/api/webhooks/111/abc",
            pr_number="99",
            pr_url="https://example.com/" + ("u" * 1200),
            branch="ai-remediation/" + ("b" * 1200),
            attempts=2,
            max_retries=2,
            reason="R" * 1500,
            error_excerpt=long_log,
        )
        req = mock_urlopen.call_args[0][0]
        payload = json.loads(req.data.decode("utf-8"))
        fields = {f["name"]: f["value"] for f in payload["embeds"][0]["fields"]}
        self.assertLessEqual(len(fields["Pull Request"]), 1024)
        self.assertLessEqual(len(fields["Branch"]), 1024)
        self.assertLessEqual(len(fields["Reason"]), 1024)
        self.assertLessEqual(len(fields["Error Excerpt"]), 1024)
        self.assertIn("FINAL_SENTINEL_123", fields["Error Excerpt"])
        inner = fields["Error Excerpt"][len("```text\n") : -len("\n```")]
        self.assertNotIn("```", inner)
        self.assertIn("`\u200b``", inner)

    def test_null_fix_summary_handled_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            tf_path = Path(tmp) / "security.tf"
            tf_path.write_text(SAMPLE_FAILING_TF, encoding="utf-8")
            result = sc.run_self_correction(
                target_file=tf_path,
                error_log="fmt failed",
                branch="ai-remediation/null-summary",
                commit_messages=[],
                gemini_fn=MagicMock(
                    return_value={"patched_hcl": SAMPLE_FIXED_TF, "fix_summary": None}
                ),
            )
            self.assertEqual(result["action"], "PATCHED")
            self.assertNotEqual(result["fix_summary"], "None")
            self.assertTrue(result["fix_summary"])

        fake_body = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {"patched_hcl": SAMPLE_FIXED_TF, "fix_summary": None}
                                )
                            }
                        ]
                    }
                }
            ]
        }
        resp = MagicMock()
        resp.read.return_value = json.dumps(fake_body).encode("utf-8")
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = False
        with patch("aiops_self_correct.urllib.request.urlopen", return_value=resp):
            fixed = sc.call_gemini_fix(prompt="fix", api_key="key")
            self.assertNotEqual(fixed["fix_summary"], "None")
            self.assertTrue(fixed["fix_summary"])

    def test_parse_gemini_json_with_trailing_prose(self):
        fenced = (
            '```json\n{"patched_hcl": "resource", "fix_summary": "ok"}\n```\n'
            "Hope this fixes the CI failure!"
        )
        self.assertEqual(sc.parse_gemini_json(fenced)["fix_summary"], "ok")

        unfenced = '{"patched_hcl": "resource", "fix_summary": "ok2"}\nTrailing note.'
        self.assertEqual(sc.parse_gemini_json(unfenced)["fix_summary"], "ok2")

    def test_normalize_hcl_without_boto3(self):
        with patch.dict(sys.modules, {"boto3": None, "generator": None}):
            self.assertEqual(sc.normalize_hcl(""), "")
            self.assertEqual(sc.normalize_hcl("   \r\n\t\n"), "")
            raw = 'resource "a" "b" {   \r\n\r\n\r\n  x = 1\t\r\n}\r\n\r\n'
            self.assertEqual(sc.normalize_hcl(raw), 'resource "a" "b" {\n\n  x = 1\n}\n')

    def test_validate_patched_hcl_security_and_sg_preservation(self):
        base_tf = """
resource "aws_security_group" "web_sg" {
  name = "web-server-sg"
  ingress {
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
resource "aws_security_group" "app_sg" {
  name = "app-server-sg"
}
"""
        sc.validate_patched_hcl(base_tf, base_tf)

        missing_app = base_tf.replace('"app-server-sg"', '"other-sg"')
        with self.assertRaises(ValueError):
            sc.validate_patched_hcl(missing_app, base_tf)

        for port_from, port_to, proto, cidr_key, cidr_val in (
            (22, 22, "tcp", "cidr_blocks", "0.0.0.0/0"),
            (3389, 3389, "tcp", "ipv6_cidr_blocks", "::/0"),
            (3306, 3306, "tcp", "cidr_blocks", "0.0.0.0/0"),
            (5432, 5432, "tcp", "cidr_blocks", "0.0.0.0/0"),
            (1433, 1433, "tcp", "cidr_blocks", "0.0.0.0/0"),
            (0, 65535, "tcp", "cidr_blocks", "0.0.0.0/0"),
            (0, 0, "-1", "cidr_blocks", "0.0.0.0/0"),
        ):
            bad_tf = f"""
resource "aws_security_group" "web_sg" {{
  name = "web-server-sg"
  ingress {{
    from_port   = {port_from}
    to_port     = {port_to}
    protocol    = "{proto}"
    {cidr_key} = ["{cidr_val}"]
  }}
}}
resource "aws_security_group" "app_sg" {{
  name = "app-server-sg"
}}
"""
            with self.assertRaises(ValueError):
                sc.validate_patched_hcl(bad_tf, base_tf)

    def test_retry_comment_warns_when_pat_missing(self):
        with_pat = sc.format_retry_comment("ai-remediation/x", 1, 2, "fix", has_pat=True)
        no_pat = sc.format_retry_comment("ai-remediation/x", 1, 2, "fix", has_pat=False)
        self.assertIn("re-run automatically", with_pat)
        self.assertIn("AIOPS_GITHUB_TOKEN", no_pat)
        self.assertIn("will not auto re-trigger", no_pat)

    @patch("aiops_self_correct.get_branch_commit_messages", return_value=[])
    def test_main_allows_max_retries_zero(self, _mock_git_log):
        with tempfile.TemporaryDirectory() as tmp:
            tf_path = Path(tmp) / "security.tf"
            tf_path.write_text(SAMPLE_FAILING_TF, encoding="utf-8")
            out_json = Path(tmp) / "result.json"
            rc = sc.main(
                [
                    "--target-file",
                    str(tf_path),
                    "--error-log",
                    str(Path(tmp) / "missing.log"),
                    "--branch",
                    "ai-remediation/zero-retries",
                    "--max-retries",
                    "0",
                    "--output-json",
                    str(out_json),
                ]
            )
            self.assertEqual(rc, 0)
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["action"], "ESCALATE")
            self.assertEqual(data["max_retries"], 0)
            self.assertEqual(data["attempt"], 0)


if __name__ == "__main__":
    unittest.main()
