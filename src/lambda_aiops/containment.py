"""
Fast Path Active Defense Engine.
Executes deterministic EC2 ingress revocation and sends real-time webhook alerts
without external Python dependencies (boto3 + stdlib urllib only).
"""

import json
import logging
import os
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class FastPathRevoker:
    """Deterministically revokes non-compliant EC2 Security Group ingress rules."""

    def __init__(self, ec2_client: Optional[Any] = None) -> None:
        self._ec2 = ec2_client

    @property
    def ec2(self) -> Any:
        if self._ec2 is None:
            self._ec2 = boto3.client("ec2")
        return self._ec2

    @staticmethod
    def deduplicate_permissions(
        sg_violations: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Deduplicates exact revoke_permission payloads while preserving order."""
        seen = set()
        unique_perms: List[Dict[str, Any]] = []
        for violation in sg_violations:
            perm = violation.get("revoke_permission")
            if not isinstance(perm, dict) or not perm:
                continue
            key = json.dumps(perm, sort_keys=True)
            if key not in seen:
                seen.add(key)
                unique_perms.append(perm)
        return unique_perms

    def revoke_violations(
        self, sg_id: str, sg_violations: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Revokes all unique offending ingress rules for the given Security Group.
        Handles InvalidPermission.NotFound idempotently without raising.
        """
        start = time.perf_counter()
        ip_permissions = self.deduplicate_permissions(sg_violations)
        if not ip_permissions:
            return {
                "resource_id": sg_id,
                "status": "SKIPPED_NO_PERMISSIONS",
                "revoked_count": 0,
                "containment_ms": round((time.perf_counter() - start) * 1000.0, 2),
            }

        try:
            self.ec2.revoke_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=ip_permissions,
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            logger.info(
                "Fast Path revoked %d permission(s) on %s in %.2f ms",
                len(ip_permissions),
                sg_id,
                elapsed_ms,
            )
            return {
                "resource_id": sg_id,
                "status": "REVOKED",
                "revoked_count": len(ip_permissions),
                "revoked_permissions": ip_permissions,
                "containment_ms": elapsed_ms,
            }
        except ClientError as err:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            response = getattr(err, "response", {}) or {}
            code = response.get("Error", {}).get("Code", "")
            if code == "InvalidPermission.NotFound":
                logger.info(
                    "Fast Path rule already absent on %s (idempotent): %s",
                    sg_id,
                    err,
                )
                return {
                    "resource_id": sg_id,
                    "status": "ALREADY_REVOKED",
                    "revoked_count": 0,
                    "containment_ms": elapsed_ms,
                }
            logger.error("Fast Path revoke failed on %s: %s", sg_id, err)
            return {
                "resource_id": sg_id,
                "status": "REVOKE_FAILED",
                "revoked_count": 0,
                "containment_ms": elapsed_ms,
                "error": str(err),
            }
        except Exception as err:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            logger.error("Unexpected Fast Path revoke error on %s: %s", sg_id, err)
            return {
                "resource_id": sg_id,
                "status": "REVOKE_FAILED",
                "revoked_count": 0,
                "containment_ms": elapsed_ms,
                "error": str(err),
            }


class AlertWebhookNotifier:
    """Sends real-time containment alerts to Discord, Telegram, or generic webhooks."""

    def __init__(
        self,
        ssm_client: Optional[Any] = None,
        webhook_url: Optional[str] = None,
        ssm_param_name: str = "/aiops/alert_webhook_url",
        timeout_seconds: int = 5,
    ) -> None:
        self._ssm = ssm_client
        self._webhook_url = webhook_url
        self.ssm_param_name = ssm_param_name
        self.timeout_seconds = timeout_seconds

    @property
    def ssm(self) -> Any:
        if self._ssm is None:
            self._ssm = boto3.client("ssm")
        return self._ssm

    def _get_webhook_url(self) -> Optional[str]:
        """Resolves webhook URL from explicit argument, environment, or SSM Parameter Store."""
        if self._webhook_url:
            return self._webhook_url

        env_url = os.getenv("ALERT_WEBHOOK_URL", "").strip()
        if env_url:
            self._webhook_url = env_url
            return self._webhook_url

        try:
            response = self.ssm.get_parameter(
                Name=self.ssm_param_name, WithDecryption=True
            )
            value = str(response.get("Parameter", {}).get("Value", "")).strip()
            if value:
                self._webhook_url = value
                return self._webhook_url
        except Exception as err:
            logger.warning(
                "Alert webhook parameter %s unavailable, skipping alert: %s",
                self.ssm_param_name,
                err,
            )
        return None

    @staticmethod
    def _build_payload(
        webhook_url: str,
        sg_id: str,
        violations: List[Dict[str, Any]],
        containment_result: Dict[str, Any],
        incident_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ctx = incident_context or {}
        status = containment_result.get("status", "UNKNOWN")
        containment_ms = containment_result.get("containment_ms", 0.0)
        actor = ctx.get("actor") or "unknown"
        source_ip = ctx.get("source_ip") or "unknown"
        event_name = ctx.get("event_name") or "SCHEDULED_SCAN"
        trigger_source = ctx.get("trigger_source") or "SCHEDULED"

        rules_summary = ", ".join(
            f"{v.get('violating_port', '?')} ({v.get('protocol', '?')}) <- {v.get('cidr_range', '?')}"
            for v in violations
        ) or "N/A"

        is_healing = status in {"HEALED", "HEAL_FAILED", "ALREADY_HEALED"}
        prefix = "[AIOps Self-Healing]" if is_healing else "[AIOps Fast Path]"

        lower_url = webhook_url.lower()
        if "discord.com/api/webhooks" in lower_url or "discordapp.com/api/webhooks" in lower_url:
            color = (
                0x57F287
                if status == "HEALED"
                else (
                    0xED4245
                    if status in {"REVOKED", "REVOKE_FAILED", "HEAL_FAILED"}
                    else 0xFEE75C
                )
            )
            return {
                "content": f"{prefix} `{status}` on `{sg_id}` ({containment_ms} ms)",
                "embeds": [
                    {
                        "title": (
                            f"Self-Healing Alert: {sg_id}"
                            if is_healing
                            else f"Active Defense Alert: {sg_id}"
                        ),
                        "color": color,
                        "fields": [
                            {"name": "Status", "value": str(status), "inline": True},
                            {
                                "name": "Recovery (ms)" if is_healing else "Containment (ms)",
                                "value": str(containment_ms),
                                "inline": True,
                            },
                            {"name": "Trigger", "value": f"{trigger_source} / {event_name}", "inline": False},
                            {
                                "name": "Restored Rule(s)" if is_healing else "Exposed Rule(s)",
                                "value": rules_summary,
                                "inline": False,
                            },
                            {"name": "Actor", "value": str(actor), "inline": True},
                            {"name": "Source IP", "value": str(source_ip), "inline": True},
                        ],
                    }
                ],
            }

        summary_text = (
            f"{prefix} {status} on {sg_id} in {containment_ms} ms | "
            f"Rules: {rules_summary} | Actor: {actor} | Source IP: {source_ip} | "
            f"Event: {event_name}"
        )
        if "api.telegram.org" in lower_url:
            payload: Dict[str, Any] = {"text": summary_text}
            chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
            if chat_id:
                payload["chat_id"] = chat_id
            return payload

        return {
            "event": "SELF_HEALING_RECOVERY" if is_healing else "FAST_PATH_CONTAINMENT",
            "sg_id": sg_id,
            "status": status,
            "containment_ms": containment_ms,
            "actor": actor,
            "source_ip": source_ip,
            "event_name": event_name,
            "trigger_source": trigger_source,
            "violations": violations,
            "message": summary_text,
        }

    def send_alert(
        self,
        sg_id: str,
        violations: List[Dict[str, Any]],
        containment_result: Dict[str, Any],
        incident_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Posts a JSON alert to the configured webhook without raising on failure."""
        webhook_url = self._get_webhook_url()
        if not webhook_url:
            return {"resource_id": sg_id, "status": "SKIPPED_NO_WEBHOOK"}

        payload = self._build_payload(
            webhook_url=webhook_url,
            sg_id=sg_id,
            violations=violations,
            containment_result=containment_result,
            incident_context=incident_context,
        )
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url=webhook_url,
            data=data,
            headers={"Content-Type": "application/json", "User-Agent": "aiops-engine/1.0"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                resp.read()
            logger.info("Sent Fast Path alert for %s", sg_id)
            return {"resource_id": sg_id, "status": "ALERT_SENT"}
        except (urllib.error.HTTPError, urllib.error.URLError, OSError, ValueError, Exception) as err:
            logger.warning("Failed to send Fast Path alert for %s: %s", sg_id, err)
            return {"resource_id": sg_id, "status": "ALERT_FAILED", "error": str(err)}
