"""
Generative AI Remediation Engine using Google Gemini REST API.
Zero-dependency implementation using Python standard library (urllib) and boto3 SSM.
"""

import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, Iterable, List, Optional

import boto3

from analyzer import parse_allowed_public_ports

logger = logging.getLogger(__name__)

DEFAULT_PR_TITLE = (
    "[AIOps-AutoFix] Thu hồi cổng nhạy cảm 0.0.0.0/0 và bảo vệ máy chủ qua AWS SSM"
)
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
RETRYABLE_HTTP_STATUS_CODES = {429, 500, 502, 503, 504}


class GeminiRemediationGenerator:
    """Generates validated Terraform HCL fixes and PR explanations via Gemini API."""

    def __init__(
        self,
        ssm_client: Optional[Any] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        ssm_param_name: str = "/aiops/llm_key",
        timeout_seconds: int = 20,
        max_retries: int = 3,
        retry_backoff_seconds: float = 2.0,
    ) -> None:
        self.ssm = ssm_client
        self._api_key = api_key
        self.model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        self.ssm_param_name = ssm_param_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, max_retries)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)

    def _get_api_key(self) -> str:
        """Retrieves and caches the Gemini API key from SSM Parameter Store."""
        if self._api_key:
            return self._api_key

        env_key = os.getenv("GEMINI_API_KEY")
        if env_key:
            self._api_key = env_key
            return self._api_key

        ssm_client = self.ssm or boto3.client("ssm")
        response = ssm_client.get_parameter(
            Name=self.ssm_param_name, WithDecryption=True
        )
        self._api_key = response["Parameter"]["Value"]
        return self._api_key

    @staticmethod
    def _build_prompt(
        violations: List[Dict[str, Any]],
        current_tf_content: str,
        file_path: str,
        incident_context: Optional[Dict[str, Any]] = None,
        allowed_public_ports: Optional[Iterable[int]] = None,
    ) -> str:
        """Builds a strict Prompt Contract enforcing JSON output and safe HCL patching."""
        violations_json = json.dumps(violations, indent=2, ensure_ascii=False)
        ports = sorted(
            {int(p) for p in allowed_public_ports}
            if allowed_public_ports is not None
            else parse_allowed_public_ports()
        )
        ports_desc = (
            ", ".join(str(p) for p in ports)
            if ports
            else "NONE (strict default-deny)"
        )
        context_section = ""
        if incident_context:
            context_json = json.dumps(incident_context, indent=2, ensure_ascii=False)
            context_section = (
                f"\nINCIDENT CONTEXT (CLOUDTRAIL & FAST PATH CONTAINMENT):\n"
                f"{context_json}\n"
            )

        return f"""You are a Senior AWS Cloud Security & Terraform Engineer.
Your task is to analyze CIS AWS Foundations security group violations and produce a minimal, safe Terraform HCL remediation for `{file_path}`.

ZERO-TRUST PER-SG PUBLIC PORT WHITELIST:
- `web-server-sg`: ONLY allowed public ingress port(s): [{ports_desc}]. Every other port (including HTTP port 80 if not listed) or `-1` all-traffic exposed to broad public CIDR (`0.0.0.0/0`, `::/0`, or split-CIDR) is non-compliant and MUST be removed.
- `app-server-sg` and ALL other security groups: empty whitelist `[]` — NO public ingress is allowed.
{context_section}
DETECTED VIOLATIONS (JSON):
{violations_json}

CURRENT `{file_path}` ON `main`:
```hcl
{current_tf_content}
```

STRICT RULES:
1. Inspect whether `{file_path}` actually defines any non-compliant public ingress rule outside the per-SG whitelist above matching the violations.
2. CASE A — IaC Misconfiguration exists in `{file_path}`:
   - Set `"has_code_fix": true`.
   - In `"patched_hcl"`, return the COMPLETE updated `{file_path}` content with ONLY the violating public ingress block(s) removed.
   - Preserve ONLY explicitly whitelisted rules for `web-server-sg` (port(s): [{ports_desc}]), all egress blocks, resource names, tags, and comments.
   - Never delete an `aws_security_group` resource block itself.
3. CASE B — Out-of-Band Runtime Drift (`{file_path}` is already compliant and does NOT contain the violating rule):
   - Set `"has_code_fix": false` and `"patched_hcl": ""`.
   - Do NOT invent or alter HCL code unnecessarily.
   - In `"explanation_markdown"`, explain clearly that this is an Out-of-Band Drift on AWS and recommend running `terraform apply` from `main` or confirming the rule is revoked, while reminding administrators to use AWS Systems Manager (SSM) Session Manager.
4. `"pr_title"` must be concise; if fixing public sensitive ports, use:
   "{DEFAULT_PR_TITLE}"
5. `"explanation_markdown"` should be written clearly in Vietnamese + technical English terms, citing the CIS benchmark, affected Security Group ID/port, CloudTrail RCA (`event_name`, `actor`, `source_ip`, and `fast_path_revoked` status when provided), and why AWS SSM replaces direct SSH/RDP access.

Return ONLY a single valid JSON object with exactly these keys:
{{
  "has_code_fix": boolean,
  "patched_hcl": string,
  "pr_title": string,
  "explanation_markdown": string
}}"""

    @staticmethod
    def _parse_json_response(raw_text: str) -> Dict[str, Any]:
        """Parses Gemini response text into JSON, stripping optional markdown fences."""
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return json.loads(cleaned)

    @staticmethod
    def _validate_result(
        result: Dict[str, Any], current_tf_content: str
    ) -> Dict[str, Any]:
        """Validates LLM output against the Prompt Contract before any PR is opened."""
        if not isinstance(result, dict):
            raise ValueError("Gemini output must be a JSON object.")

        has_code_fix = result.get("has_code_fix")
        if not isinstance(has_code_fix, bool):
            raise ValueError("Gemini output missing boolean 'has_code_fix'.")

        patched_hcl = result.get("patched_hcl", "")
        if not isinstance(patched_hcl, str):
            raise ValueError("Gemini output 'patched_hcl' must be a string.")

        if has_code_fix:
            if not patched_hcl.strip():
                raise ValueError("has_code_fix=true but patched_hcl is empty.")
            if patched_hcl.strip() == current_tf_content.strip():
                raise ValueError(
                    "has_code_fix=true but patched_hcl is identical to input."
                )
            if 'resource "aws_security_group"' not in patched_hcl:
                raise ValueError(
                    "patched_hcl failed safety check: missing aws_security_group resource."
                )

        pr_title = str(result.get("pr_title") or DEFAULT_PR_TITLE).strip()
        explanation = str(result.get("explanation_markdown") or "").strip()

        return {
            "has_code_fix": has_code_fix,
            "patched_hcl": patched_hcl,
            "pr_title": pr_title or DEFAULT_PR_TITLE,
            "explanation_markdown": explanation,
        }

    def _call_model_with_retry(
        self,
        body: bytes,
        api_key: str,
    ) -> Dict[str, Any]:
        """Invokes the configured Gemini model endpoint with exponential backoff on transient errors."""
        url = f"{GEMINI_API_BASE}/{self.model}:generateContent"
        req = urllib.request.Request(
            url=url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )

        last_err: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                err_body = err.read().decode("utf-8", errors="replace")
                last_err = RuntimeError(
                    f"Gemini API error ({err.code}) on {self.model}: {err_body}"
                )
                if err.code not in RETRYABLE_HTTP_STATUS_CODES:
                    logger.error(
                        "Gemini API non-retryable HTTP %s on %s: %s",
                        err.code,
                        self.model,
                        err_body,
                    )
                    raise last_err from err
                logger.warning(
                    "Gemini API transient HTTP %s on %s (attempt %d/%d): %s",
                    err.code,
                    self.model,
                    attempt,
                    self.max_retries,
                    err_body,
                )
            except urllib.error.URLError as err:
                last_err = RuntimeError(
                    f"Gemini API connection failed on {self.model}: {err.reason}"
                )
                logger.warning(
                    "Gemini API network error on %s (attempt %d/%d): %s",
                    self.model,
                    attempt,
                    self.max_retries,
                    err.reason,
                )

            if attempt < self.max_retries and self.retry_backoff_seconds > 0:
                delay = self.retry_backoff_seconds * (2 ** (attempt - 1))
                time.sleep(delay)

        raise last_err or RuntimeError("Gemini API failed with unknown error.")

    def generate_remediation(
        self,
        violations: List[Dict[str, Any]],
        current_tf_content: str,
        file_path: str = "security.tf",
        incident_context: Optional[Dict[str, Any]] = None,
        allowed_public_ports: Optional[Iterable[int]] = None,
    ) -> Dict[str, Any]:
        """Calls Gemini API to generate a validated Terraform remediation payload."""
        api_key = self._get_api_key()
        prompt = self._build_prompt(
            violations=violations,
            current_tf_content=current_tf_content,
            file_path=file_path,
            incident_context=incident_context,
            allowed_public_ports=allowed_public_ports,
        )

        body = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.1,
                    "responseMimeType": "application/json",
                },
            }
        ).encode("utf-8")

        raw_payload = self._call_model_with_retry(body=body, api_key=api_key)

        candidates = raw_payload.get("candidates", [])
        if not candidates:
            raise ValueError(f"Gemini API returned no candidates: {raw_payload}")

        parts = candidates[0].get("content", {}).get("parts", [])
        if not parts or "text" not in parts[0]:
            raise ValueError(f"Gemini API candidate missing text content: {raw_payload}")

        parsed = self._parse_json_response(parts[0]["text"])
        return self._validate_result(parsed, current_tf_content)
