"""
Bounded AI self-correction loop for failed static guardrails on ai-remediation/* PRs.

Uses Python standard library only. Inspects retry markers in git commit history,
calls the Gemini REST API with the failing guardrail output to propose a minimal
HCL patch, and triggers a Discord webhook escalation when retries are exhausted
or remediation cannot safely proceed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

AI_BRANCH_PREFIX = "ai-remediation/"
RETRY_MARKER_RE = re.compile(r"\[aiops-retry-(\d+)\]")
DEFAULT_MAX_RETRIES = 2
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
RETRYABLE_HTTP_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_ERROR_LOG_CHARS = 6000
MAX_DISCORD_FIELD_CHARS = 1024
MAX_DISCORD_EXCERPT_CHARS = 880
SENSITIVE_INGRESS_PORTS = {22, 3389, 3306, 5432, 1433}
REQUIRED_SG_NAMES = ("web-server-sg", "app-server-sg")
PUBLIC_CIDRS = {"0.0.0.0/0", "::/0"}


def count_retry_attempts(commit_messages: list[str]) -> int:
    """Count completed auto-correction retries from [aiops-retry-N] commit markers."""
    max_marker = 0
    matching_commits = 0
    for message in commit_messages:
        matches = RETRY_MARKER_RE.findall(message or "")
        if matches:
            matching_commits += 1
            for raw_num in matches:
                max_marker = max(max_marker, int(raw_num))
    return max(max_marker, matching_commits)


def get_branch_commit_messages(base_ref: str = "origin/main") -> list[str]:
    """Return commit subjects unique to HEAD relative to base_ref; fail closed on git errors."""
    try:
        proc = subprocess.run(
            ["git", "log", f"{base_ref}..HEAD", "--pretty=%s"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as err:
        raise RuntimeError(f"Failed to execute git log for {base_ref}..HEAD: {err}") from err
    if proc.returncode != 0:
        stderr = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(
            f"git log {base_ref}..HEAD failed (exit {proc.returncode}): {stderr}"
        )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def truncate_tail(text: str, max_chars: int) -> str:
    """Keep the trailing portion of a log with output length strictly <= max_chars."""
    if max_chars <= 0:
        return ""
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    prefix = "...(truncated)...\n"
    if max_chars <= len(prefix):
        return cleaned[-max_chars:]
    return prefix + cleaned[-(max_chars - len(prefix)):]


def build_self_correct_prompt(
    target_file: str,
    current_tf: str,
    error_log: str,
    attempt: int,
    max_retries: int,
) -> str:
    """Build a strict JSON-only prompt carrying the failing guardrail output."""
    excerpt = truncate_tail(error_log, MAX_ERROR_LOG_CHARS)
    return f"""You are a Senior AWS Cloud Security & Terraform Engineer performing automated CI self-correction (attempt {attempt}/{max_retries}).
A previous AI remediation PR modifying `{target_file}` FAILED static CI guardrails (terraform fmt, terraform validate, tflint, unit tests, or Trivy).

CURRENT `{target_file}`:
```hcl
{current_tf}
```

CI GUARDRAIL FAILURE LOG:
```text
{excerpt}
```

STRICT RULES:
1. Fix ONLY the reported CI guardrail error(s) in `{target_file}`.
2. Preserve `web-server-sg` (public HTTPS port 443 allowed only when declared) and `app-server-sg` (Zero-Trust, no public ingress).
3. Never delete any `aws_security_group` resource block.
4. Keep formatting compliant with `terraform fmt` (2-space indent, aligned `=`, single trailing newline).
5. Do not introduce hardcoded secrets or broad public ingress (`0.0.0.0/0`, `::/0`) on sensitive ports (22, 3389, 3306, 5432, 1433, or `-1`).

Return ONLY a single valid JSON object with exactly these keys:
{{
  "patched_hcl": string,
  "fix_summary": string
}}"""


def parse_gemini_json(raw_text: str) -> dict[str, Any]:
    """Parse JSON from Gemini response text, stripping fences and ignoring trailing prose."""
    cleaned = (raw_text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        end_idx = next(
            (i for i, line in enumerate(lines) if line.strip().startswith("```")),
            None,
        )
        if end_idx is not None:
            lines = lines[:end_idx]
        cleaned = "\n".join(lines).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        if start == -1:
            raise
        parsed, _ = json.JSONDecoder().raw_decode(cleaned, start)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini self-correction response must be a JSON object.")
    return parsed


def normalize_hcl(hcl_content: str) -> str:
    """Normalize Terraform HCL line endings and blank lines with zero external dependencies."""
    normalized = (hcl_content or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip(" \t") for line in normalized.split("\n")]
    collapsed: list[str] = []
    prev_blank = False
    for line in lines:
        is_blank = line == ""
        if is_blank and prev_blank:
            continue
        collapsed.append(line)
        prev_blank = is_blank
    result = "\n".join(collapsed).strip("\n")
    return f"{result}\n" if result else ""


def _strip_hcl_comments(text: str) -> str:
    """Remove # and // line comments outside double-quoted HCL strings."""
    out: list[str] = []
    i = 0
    length = len(text)
    in_string = False
    while i < length:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < length:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue
        if ch == "#" or (ch == "/" and i + 1 < length and text[i + 1] == "/"):
            while i < length and text[i] != "\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_hcl_block_bodies(hcl_text: str, header_pattern: str) -> list[str]:
    """Return the inner body text for each top-level or nested HCL block matching header_pattern."""
    bodies: list[str] = []
    for match in re.finditer(header_pattern, hcl_text):
        brace_start = match.end() - 1
        depth = 0
        in_string = False
        i = brace_start
        while i < len(hcl_text):
            ch = hcl_text[i]
            if in_string:
                if ch == "\\" and i + 1 < len(hcl_text):
                    i += 2
                    continue
                if ch == '"':
                    in_string = False
            else:
                if ch == '"':
                    in_string = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        bodies.append(hcl_text[brace_start + 1 : i])
                        break
            i += 1
    return bodies


def _check_broad_sensitive_ingress(block_body: str) -> None:
    """Raise ValueError if an ingress block exposes sensitive ports or all protocols publicly."""
    cidrs: set[str] = set()
    for list_match in re.finditer(
        r"\b(?:ipv6_)?cidr_blocks\s*=\s*\[([^\]]*)\]", block_body
    ):
        for cidr in re.findall(r'"([^"]+)"', list_match.group(1)):
            cidrs.add(cidr.strip())
    for single_match in re.finditer(
        r'\bcidr_ipv(?:4|6)\s*=\s*"([^"]+)"', block_body
    ):
        cidrs.add(single_match.group(1).strip())

    if not (cidrs & PUBLIC_CIDRS):
        return

    proto_match = re.search(
        r'\b(?:ip_)?protocol\s*=\s*"?([^"\s#]+)"?', block_body
    )
    protocol = proto_match.group(1).strip().lower() if proto_match else ""
    if protocol in {"-1", "all"}:
        raise ValueError(
            'patched_hcl introduces broad public ingress with protocol = "-1".'
        )

    from_match = re.search(r"\bfrom_port\s*=\s*(-?\d+)", block_body)
    to_match = re.search(r"\bto_port\s*=\s*(-?\d+)", block_body)
    if from_match and to_match:
        low, high = sorted((int(from_match.group(1)), int(to_match.group(1))))
        exposed = sorted(p for p in SENSITIVE_INGRESS_PORTS if low <= p <= high)
        if exposed:
            raise ValueError(
                f"patched_hcl introduces broad public ingress on sensitive port(s): {exposed}."
            )


def validate_patched_hcl(patched_hcl: str, current_tf: str = "") -> None:
    """Reject empty, destructive, or insecure patches."""
    if not isinstance(patched_hcl, str) or not patched_hcl.strip():
        raise ValueError("Gemini returned empty patched_hcl.")
    if 'resource "aws_security_group"' not in patched_hcl:
        raise ValueError('patched_hcl must preserve resource "aws_security_group" blocks.')

    stripped_current = _strip_hcl_comments(current_tf or "")
    stripped_patched = _strip_hcl_comments(patched_hcl)

    if stripped_current:
        for sg_name in REQUIRED_SG_NAMES:
            pattern = rf'\bname\s*=\s*"{re.escape(sg_name)}"'
            if re.search(pattern, stripped_current) and not re.search(
                pattern, stripped_patched
            ):
                raise ValueError(
                    f'patched_hcl must preserve security group "{sg_name}".'
                )

    for body in _extract_hcl_block_bodies(stripped_patched, r"\bingress\s*\{"):
        _check_broad_sensitive_ingress(body)
    for body in _extract_hcl_block_bodies(
        stripped_patched, r'resource\s+"aws_security_group_rule"\s+"[^"]+"\s*\{'
    ):
        if re.search(r'\btype\s*=\s*"ingress"', body):
            _check_broad_sensitive_ingress(body)
    for body in _extract_hcl_block_bodies(
        stripped_patched, r'resource\s+"aws_vpc_security_group_ingress_rule"\s+"[^"]+"\s*\{'
    ):
        _check_broad_sensitive_ingress(body)


def call_gemini_fix(
    prompt: str,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    timeout_seconds: int = 25,
    max_http_retries: int = 3,
    retry_backoff_seconds: float = 2.0,
) -> dict[str, Any]:
    """Invoke the Gemini REST API with exponential backoff on transient failures."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    url = f"{GEMINI_API_BASE}/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    data = json.dumps(payload).encode("utf-8")

    last_error: Optional[Exception] = None
    attempts = max(1, max_http_retries)
    for attempt in range(1, attempts + 1):
        req = urllib.request.Request(
            url=url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                raw_body = json.loads(resp.read().decode("utf-8"))
            candidates = raw_body.get("candidates") or []
            if not candidates:
                raise RuntimeError("Gemini response contained no candidates.")
            parts = (candidates[0].get("content") or {}).get("parts") or []
            raw_text = "".join(str(p.get("text", "")) for p in parts)
            parsed = parse_gemini_json(raw_text)
            raw_hcl = parsed.get("patched_hcl")
            patched_hcl = normalize_hcl("" if raw_hcl is None else str(raw_hcl))
            validate_patched_hcl(patched_hcl)
            return {
                "patched_hcl": patched_hcl,
                "fix_summary": (parsed.get("fix_summary") or "").strip()
                or "Applied targeted HCL correction based on guardrail failure logs.",
            }
        except urllib.error.HTTPError as err:
            body = err.read().decode("utf-8", errors="replace") if err.fp else ""
            last_error = RuntimeError(f"Gemini HTTP {err.code}: {body[:300]}")
            if err.code not in RETRYABLE_HTTP_STATUS_CODES or attempt == attempts:
                raise last_error
            time.sleep(retry_backoff_seconds * (2 ** (attempt - 1)))
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last_error = RuntimeError(f"Gemini network error: {err}")
            if attempt == attempts:
                raise last_error
            time.sleep(retry_backoff_seconds * (2 ** (attempt - 1)))

    raise last_error or RuntimeError("Gemini request failed.")


def send_discord_escalation(
    webhook_url: str,
    pr_number: str,
    pr_url: str,
    branch: str,
    attempts: int,
    max_retries: int,
    reason: str,
    error_excerpt: str,
    timeout_seconds: int = 8,
) -> dict[str, Any]:
    """Post a circuit-breaker escalation alert to Discord without raising."""
    cleaned_url = (webhook_url or "").strip()
    if not cleaned_url:
        return {"status": "SKIPPED_NO_WEBHOOK"}

    safe_excerpt = (error_excerpt or "").replace("```", "`\u200b``")
    trimmed_excerpt = truncate_tail(safe_excerpt, MAX_DISCORD_EXCERPT_CHARS)
    pr_label = f"PR #{pr_number}" if pr_number else branch
    pr_value = (f"[{pr_label}]({pr_url})" if pr_url else pr_label)[:MAX_DISCORD_FIELD_CHARS]
    branch_value = f"`{branch[:MAX_DISCORD_FIELD_CHARS - 2]}`"
    reason_value = (reason or "")[:MAX_DISCORD_FIELD_CHARS]

    payload = {
        "content": (
            f"[AIOps Circuit Breaker] AI self-correction stopped on `{branch}` "
            f"({attempts}/{max_retries} retries). Manual Admin review required."
        ),
        "embeds": [
            {
                "title": f"AI Self-Correction Escalation: {pr_label}",
                "color": 0xED4245,
                "fields": [
                    {"name": "Pull Request", "value": pr_value, "inline": True},
                    {"name": "Retries Used", "value": f"{attempts}/{max_retries}", "inline": True},
                    {"name": "Branch", "value": branch_value, "inline": False},
                    {"name": "Reason", "value": reason_value, "inline": False},
                    {
                        "name": "Error Excerpt",
                        "value": f"```text\n{trimmed_excerpt}\n```"
                        if trimmed_excerpt
                        else "No log excerpt available.",
                        "inline": False,
                    },
                ],
            }
        ],
    }

    req = urllib.request.Request(
        url=cleaned_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "aiops-guardrails/1.0"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
            resp.read()
        return {"status": "ALERT_SENT"}
    except Exception as err:
        return {"status": "ALERT_FAILED", "error": str(err)}


def format_retry_comment(
    branch: str,
    next_attempt: int,
    max_retries: int,
    fix_summary: str,
    has_pat: bool = True,
) -> str:
    """Format PR comment posted after pushing an automated retry patch."""
    retrigger_note = (
        "- Tier 2 guardrails will re-run automatically on this updated commit.\n"
        if has_pat
        else "- **Note:** `AIOPS_GITHUB_TOKEN` is not configured, so Tier 2 guardrails will not auto re-trigger on this push.\n"
    )
    return (
        f"### AIOps Self-Correction (`{next_attempt}/{max_retries}`)\n\n"
        f"- **Branch:** `{branch}`\n"
        f"- **Summary:** {fix_summary}\n"
        f"{retrigger_note}"
    )


def format_escalation_comment(
    branch: str,
    attempts: int,
    max_retries: int,
    reason: str,
    error_excerpt: str,
    discord_status: str,
) -> str:
    """Format PR comment posted when Circuit Breaker escalates to manual review."""
    trimmed = truncate_tail(error_excerpt, 2000) or "No Tier 2 failure log captured."
    return (
        f"### AIOps Circuit Breaker Activated — Manual Review Required\n\n"
        f"- **Branch:** `{branch}`\n"
        f"- **Self-Correction Attempts:** `{attempts}/{max_retries}`\n"
        f"- **Reason:** {reason}\n"
        f"- **Discord Notification:** `{discord_status}`\n"
        f"- **Label Applied:** `ai-needs-human`\n\n"
        f"<details><summary>Latest Guardrail Error Log</summary>\n\n"
        f"```text\n{trimmed}\n```\n"
        f"</details>\n\n"
        f"> Please inspect the PR diff and workflow logs, fix manually, or close this PR before merging to `main`.\n"
    )


def _build_escalation_result(
    *,
    webhook_url: str,
    pr_number: str,
    pr_url: str,
    branch: str,
    attempts: int,
    max_retries: int,
    reason: str,
    error_log: str,
) -> dict[str, Any]:
    """Send Discord alert and construct the standard escalation payload."""
    discord_res = send_discord_escalation(
        webhook_url=webhook_url,
        pr_number=pr_number,
        pr_url=pr_url,
        branch=branch,
        attempts=attempts,
        max_retries=max_retries,
        reason=reason,
        error_excerpt=error_log,
    )
    discord_status = discord_res.get("status", "UNKNOWN")
    return {
        "action": "ESCALATE",
        "attempt": attempts,
        "max_retries": max_retries,
        "commit_message": "",
        "fix_summary": "",
        "reason": reason,
        "discord_status": discord_status,
        "comment_markdown": format_escalation_comment(
            branch=branch,
            attempts=attempts,
            max_retries=max_retries,
            reason=reason,
            error_excerpt=error_log,
            discord_status=discord_status,
        ),
    }


def run_self_correction(
    target_file: Path,
    error_log: str,
    branch: str,
    commit_messages: list[str],
    max_retries: int = DEFAULT_MAX_RETRIES,
    api_key: str = "",
    model: str = DEFAULT_GEMINI_MODEL,
    webhook_url: str = "",
    pr_number: str = "",
    pr_url: str = "",
    gemini_fn: Optional[Callable[..., dict[str, Any]]] = None,
    has_pat: bool = True,
) -> dict[str, Any]:
    """Execute one bounded self-correction iteration or escalate to Admin."""
    attempts = count_retry_attempts(commit_messages)

    if attempts >= max_retries:
        return _build_escalation_result(
            webhook_url=webhook_url,
            pr_number=pr_number,
            pr_url=pr_url,
            branch=branch,
            attempts=attempts,
            max_retries=max_retries,
            reason=f"Exhausted maximum auto-correction retries ({attempts}/{max_retries}).",
            error_log=error_log,
        )

    next_attempt = attempts + 1
    fixer = gemini_fn or call_gemini_fix

    try:
        current_tf = target_file.read_text(encoding="utf-8")
        prompt = build_self_correct_prompt(
            target_file=target_file.as_posix(),
            current_tf=current_tf,
            error_log=error_log,
            attempt=next_attempt,
            max_retries=max_retries,
        )
        fix_result = fixer(prompt=prompt, api_key=api_key, model=model)
        raw_hcl = fix_result.get("patched_hcl")
        patched_hcl = normalize_hcl("" if raw_hcl is None else str(raw_hcl))
        validate_patched_hcl(patched_hcl, current_tf)
        if patched_hcl == normalize_hcl(current_tf):
            raise ValueError("Generated patch is identical to the failing file.")
    except Exception as err:
        return _build_escalation_result(
            webhook_url=webhook_url,
            pr_number=pr_number,
            pr_url=pr_url,
            branch=branch,
            attempts=next_attempt,
            max_retries=max_retries,
            reason=f"AI self-correction attempt {next_attempt}/{max_retries} failed: {err}",
            error_log=error_log,
        )

    target_file.write_text(patched_hcl, encoding="utf-8")
    fix_summary = (fix_result.get("fix_summary") or "").strip() or "Applied guardrail fix."
    return {
        "action": "PATCHED",
        "attempt": next_attempt,
        "max_retries": max_retries,
        "commit_message": f"fix(aiops): auto-correct Tier 2 failure [aiops-retry-{next_attempt}]",
        "fix_summary": fix_summary,
        "reason": "",
        "discord_status": "NOT_NEEDED",
        "comment_markdown": format_retry_comment(
            branch=branch,
            next_attempt=next_attempt,
            max_retries=max_retries,
            fix_summary=fix_summary,
            has_pat=has_pat,
        ),
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run bounded AI self-correction on failed Tier 2 guardrails."
    )
    parser.add_argument("--target-file", default="security.tf")
    parser.add_argument("--error-log", default="tier2_failure.log")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base-ref", default="origin/main")
    parser.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES)
    parser.add_argument("--pr-number", default="")
    parser.add_argument("--pr-url", default="")
    parser.add_argument("--output-json", default="self_correct_result.json")
    args = parser.parse_args(argv)

    max_retries = max(0, args.max_retries)
    webhook_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
    has_pat = os.getenv("HAS_PAT", "true").strip().lower() != "false"
    error_log_path = Path(args.error_log)
    error_log = (
        error_log_path.read_text(encoding="utf-8", errors="replace")
        if error_log_path.is_file()
        else "Failure log artifact was not found."
    )

    try:
        commit_messages = get_branch_commit_messages(base_ref=args.base_ref)
    except RuntimeError as err:
        result = _build_escalation_result(
            webhook_url=webhook_url,
            pr_number=args.pr_number,
            pr_url=args.pr_url,
            branch=args.branch,
            attempts=0,
            max_retries=max_retries,
            reason=f"Circuit breaker could not inspect git history (fail-closed): {err}",
            error_log=error_log,
        )
    else:
        result = run_self_correction(
            target_file=Path(args.target_file),
            error_log=error_log,
            branch=args.branch,
            commit_messages=commit_messages,
            max_retries=max_retries,
            api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            model=os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL,
            webhook_url=webhook_url,
            pr_number=args.pr_number,
            pr_url=args.pr_url,
            has_pat=has_pat,
        )

    Path(args.output_json).write_text(
        json.dumps(result, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(json.dumps({"action": result["action"], "attempt": result["attempt"], "discord_status": result["discord_status"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
