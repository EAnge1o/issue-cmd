"""Minimal GitHub REST client used by the command handlers."""
from __future__ import annotations

import time
from typing import Any
from urllib.parse import quote

import requests

DEFAULT_BASE_URL = "https://api.github.com"


class ApiError(RuntimeError):
    """Non-2xx response from the GitHub API."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"GitHub API {status}: {message}")
        self.status = status
        self.message = message


class GithubAPI:
    def __init__(
        self,
        token: str,
        base_url: str = DEFAULT_BASE_URL,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "issue-cmd-bot",
            }
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
    ) -> Any:
        response = self.session.request(
            method,
            self.base_url + path,
            params=params,
            json=json,
            timeout=30,
        )
        if response.status_code >= 400:
            raise ApiError(response.status_code, _error_message(response))
        if not response.content:
            return None
        return response.json()

    # --- repository -----------------------------------------------------
    def get_repo(self, repo: str) -> dict[str, Any]:
        return self.request("GET", f"/repos/{repo}")

    def get_languages(self, repo: str) -> dict[str, int]:
        return self.request("GET", f"/repos/{repo}/languages")

    def get_latest_release(self, repo: str) -> dict[str, Any] | None:
        try:
            return self.request("GET", f"/repos/{repo}/releases/latest")
        except ApiError as error:
            if error.status == 404:
                return None
            raise

    # --- issue comments -------------------------------------------------
    def list_issue_comments(
        self,
        repo: str,
        issue_number: int,
        max_pages: int = 5,
    ) -> list[dict[str, Any]]:
        comments: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            batch = self.request(
                "GET",
                f"/repos/{repo}/issues/{issue_number}/comments",
                params={"per_page": 100, "page": page},
            )
            comments.extend(batch)
            if len(batch) < 100:
                break
        return comments

    def create_comment(self, repo: str, issue_number: int, body: str) -> dict[str, Any]:
        return self.request(
            "POST",
            f"/repos/{repo}/issues/{issue_number}/comments",
            json={"body": body},
        )

    def update_comment(self, repo: str, comment_id: int, body: str) -> dict[str, Any]:
        return self.request(
            "PATCH",
            f"/repos/{repo}/issues/comments/{comment_id}",
            json={"body": body},
        )

    def find_bot_comment(self, repo: str, issue_number: int, login: str, key: str) -> dict[str, Any] | None:
        marker = f"<!-- ghbot:key={key} -->"
        for comment in reversed(self.list_issue_comments(repo, issue_number)):
            if comment.get("user", {}).get("login") == login and marker in (comment.get("body") or ""):
                return comment
        return None

    # --- reactions ------------------------------------------------------
    def add_reaction(self, repo: str, comment_id: int, content: str) -> dict[str, Any]:
        return self.request(
            "POST",
            f"/repos/{repo}/issues/comments/{comment_id}/reactions",
            json={"content": content},
        )

    def delete_reaction(self, repo: str, comment_id: int, reaction_id: int) -> None:
        self.request(
            "DELETE",
            f"/repos/{repo}/issues/comments/{comment_id}/reactions/{reaction_id}",
        )

    # --- labels / issue -------------------------------------------------
    def get_issue(self, repo: str, issue_number: int) -> dict[str, Any]:
        return self.request("GET", f"/repos/{repo}/issues/{issue_number}")

    def add_labels(self, repo: str, issue_number: int, labels: list[str]) -> list[dict[str, Any]]:
        return self.request(
            "POST",
            f"/repos/{repo}/issues/{issue_number}/labels",
            json={"labels": labels},
        )

    def remove_label(self, repo: str, issue_number: int, label: str) -> bool:
        try:
            encoded = quote(label, safe="")
            self.request("DELETE", f"/repos/{repo}/issues/{issue_number}/labels/{encoded}")
            return True
        except ApiError as error:
            if error.status == 404:
                return False
            raise

    # --- actions --------------------------------------------------------
    def get_workflow(self, repo: str, workflow_id: str) -> dict[str, Any] | None:
        try:
            return self.request("GET", f"/repos/{repo}/actions/workflows/{workflow_id}")
        except ApiError as error:
            if error.status == 404:
                return None
            raise

    def latest_workflow_run(self, repo: str, workflow_id: str) -> dict[str, Any] | None:
        runs = self.request(
            "GET",
            f"/repos/{repo}/actions/workflows/{workflow_id}/runs",
            params={"per_page": 1},
        )
        items = runs.get("workflow_runs") or []
        return items[0] if items else None

    def dispatch_workflow(self, repo: str, workflow_id: str, ref: str, inputs: dict[str, str]) -> None:
        self.request(
            "POST",
            f"/repos/{repo}/actions/workflows/{workflow_id}/dispatches",
            json={"ref": ref, "inputs": inputs},
        )

    def wait_for_new_run(
        self,
        repo: str,
        workflow_id: str,
        previous_run_id: int | None,
        timeout: float = 20.0,
        interval: float = 2.0,
    ) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.latest_workflow_run(repo, workflow_id)
            if run and run.get("id") != previous_run_id:
                return run
            time.sleep(interval)
        return None


def _error_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text[:300]
    message = str(payload.get("message") or response.text[:300])
    errors = payload.get("errors") or []
    details = []
    for item in errors:
        if isinstance(item, dict):
            details.append(str(item.get("message") or item))
        else:
            details.append(str(item))
    if details:
        message = f"{message}: {'; '.join(details)}"
    return message
