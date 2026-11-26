"""
GitHub Pull Request Dispatcher with Idempotency Guard.
Zero-dependency implementation using Python standard library (urllib) and boto3 SSM.
"""

import base64
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

import boto3

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class GitHubPRDispatcher:
    """Manages GitHub branch creation, file commits, and idempotent PR creation."""

    def __init__(
        self,
        repo: Optional[str] = None,
        base_branch: Optional[str] = None,
        ssm_client: Optional[Any] = None,
        token: Optional[str] = None,
        ssm_param_name: str = "/aiops/github_token",
        timeout_seconds: int = 15,
    ) -> None:
        self.repo = repo or os.getenv(
            "GITHUB_REPO", "phanthanhphong253/NET_WORK_AUTOMATION_ON_AWS"
        )
        self.base_branch = base_branch or os.getenv("GITHUB_BASE_BRANCH", "main")
        self.ssm = ssm_client
        self._token = token
        self.ssm_param_name = ssm_param_name
        self.timeout_seconds = timeout_seconds

    @property
    def owner(self) -> str:
        if "/" not in self.repo:
            raise ValueError(
                f"Invalid GITHUB_REPO '{self.repo}'. Expected 'owner/repo'."
            )
        return self.repo.split("/", 1)[0]

    def _get_token(self) -> str:
        """Retrieves and caches the GitHub PAT from SSM Parameter Store."""
        if self._token:
            return self._token

        env_token = os.getenv("GITHUB_TOKEN")
        if env_token:
            self._token = env_token
            return self._token

        ssm_client = self.ssm or boto3.client("ssm")
        response = ssm_client.get_parameter(
            Name=self.ssm_param_name, WithDecryption=True
        )
        self._token = response["Parameter"]["Value"]
        return self._token

    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Executes an authenticated GitHub REST API v3 request."""
        token = self._get_token()
        url = f"{GITHUB_API_BASE}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None

        req = urllib.request.Request(
            url=url,
            data=data,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "aiops-engine-lambda",
                "Content-Type": "application/json",
            },
            method=method,
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            err_body = err.read().decode("utf-8", errors="replace")
            logger.error("GitHub API %s %s failed (%s): %s", method, path, err.code, err_body)
            raise RuntimeError(
                f"GitHub API error {err.code} on {method} {path}: {err_body}"
            ) from err
        except urllib.error.URLError as err:
            logger.error("GitHub API network error on %s %s: %s", method, path, err.reason)
            raise RuntimeError(f"GitHub API connection failed: {err.reason}") from err

    def has_open_pr(self, branch_name: str) -> Optional[Dict[str, Any]]:
        """
        Idempotency Guard: checks if an open PR already exists for `branch_name`.
        Returns the PR metadata dict if found, otherwise None.
        """
        head_filter = urllib.parse.quote(f"{self.owner}:{branch_name}", safe=":")
        pulls: List[Dict[str, Any]] = self._request(
            "GET", f"/repos/{self.repo}/pulls?state=open&head={head_filter}"
        )
        return pulls[0] if pulls else None

    def get_file_content(
        self, file_path: str, ref: Optional[str] = None
    ) -> Tuple[str, str]:
        """Fetches decoded UTF-8 file content and blob SHA from the repository."""
        target_ref = urllib.parse.quote(ref or self.base_branch, safe="")
        clean_path = file_path.lstrip("/")
        data = self._request(
            "GET", f"/repos/{self.repo}/contents/{clean_path}?ref={target_ref}"
        )
        encoded = data["content"].replace("\n", "")
        decoded = base64.b64decode(encoded).decode("utf-8")
        return decoded, data["sha"]

    def create_branch(
        self, branch_name: str, base_branch: Optional[str] = None
    ) -> str:
        """
        Creates `branch_name` pointing to the HEAD SHA of `base_branch`.
        If a stale branch already exists (HTTP 422), resets it to `base_sha`.
        """
        source_branch = base_branch or self.base_branch
        ref_data = self._request(
            "GET", f"/repos/{self.repo}/git/ref/heads/{source_branch}"
        )
        base_sha = ref_data["object"]["sha"]

        try:
            self._request(
                "POST",
                f"/repos/{self.repo}/git/refs",
                payload={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            )
        except RuntimeError as err:
            if "error 422" not in str(err):
                raise
            logger.warning(
                "Branch '%s' already exists; resetting ref to %s.",
                branch_name,
                base_sha,
            )
            self._request(
                "PATCH",
                f"/repos/{self.repo}/git/refs/heads/{branch_name}",
                payload={"sha": base_sha, "force": True},
            )
        return base_sha

    def commit_file(
        self,
        file_path: str,
        content: str,
        message: str,
        branch: str,
        sha: str,
    ) -> Dict[str, Any]:
        """Commits updated file content onto `branch` using the GitHub Contents API."""
        clean_path = file_path.lstrip("/")
        encoded_content = base64.b64encode(content.encode("utf-8")).decode("ascii")
        return self._request(
            "PUT",
            f"/repos/{self.repo}/contents/{clean_path}",
            payload={
                "message": message,
                "content": encoded_content,
                "branch": branch,
                "sha": sha,
            },
        )

    def create_pull_request(
        self,
        title: str,
        body: str,
        head: str,
        base: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Opens a new Pull Request from `head` into `base`."""
        return self._request(
            "POST",
            f"/repos/{self.repo}/pulls",
            payload={
                "title": title,
                "body": body,
                "head": head,
                "base": base or self.base_branch,
            },
        )
