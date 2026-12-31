from __future__ import annotations

from bot.context import Context


class FakeAPI:
    """In-memory stand-in for GithubAPI; no network calls."""

    def __init__(self) -> None:
        self.repo_data = {
            "full_name": "acme/demo",
            "description": "Demo repository",
            "stargazers_count": 1234,
            "forks_count": 56,
            "subscribers_count": 7,
            "open_issues_count": 8,
            "size": 900,
            "license": {"spdx_id": "MIT"},
            "default_branch": "main",
            "pushed_at": "2025-01-02T03:04:05Z",
            "created_at": "2020-01-01T00:00:00Z",
        }
        self.languages = {"Python": 8000, "JavaScript": 2000}
        self.release = {
            "name": "v1.0.0",
            "tag_name": "v1.0.0",
            "html_url": "https://example.test/release",
            "published_at": "2024-12-01T00:00:00Z",
        }
        self.comments: list[dict] = []
        self.labels: list[str] = []
        self.workflow: dict | None = {"id": 1, "path": ".github/workflows/deploy.yml"}
        self.runs: list[dict] = [
            {"id": 10, "run_number": 1, "html_url": "https://example.test/run/10", "status": "queued"}
        ]
        self.dispatched: list[dict] = []
        self.reactions: list[dict] = []
        self._next_comment_id = 1000
        self._next_reaction_id = 1
        self._next_run_id = 20

    # --- repository -----------------------------------------------------
    def get_repo(self, repo: str) -> dict:
        return dict(self.repo_data)

    def get_languages(self, repo: str) -> dict:
        return dict(self.languages)

    def get_latest_release(self, repo: str) -> dict | None:
        return dict(self.release) if self.release else None

    # --- comments -------------------------------------------------------
    def list_issue_comments(self, repo: str, issue_number: int, max_pages: int = 5) -> list[dict]:
        return list(self.comments)

    def create_comment(self, repo: str, issue_number: int, body: str) -> dict:
        comment = {
            "id": self._next_comment_id,
            "body": body,
            "user": {"login": "github-actions[bot]", "type": "Bot"},
            "html_url": f"https://example.test/comment/{self._next_comment_id}",
        }
        self._next_comment_id += 1
        self.comments.append(comment)
        return comment

    def update_comment(self, repo: str, comment_id: int, body: str) -> dict:
        for comment in self.comments:
            if comment["id"] == comment_id:
                comment["body"] = body
                return comment
        raise AssertionError(f"comment {comment_id} not found")

    def find_bot_comment(self, repo: str, issue_number: int, login: str, key: str) -> dict | None:
        marker = f"<!-- ghbot:key={key} -->"
        for comment in reversed(self.comments):
            if comment.get("user", {}).get("login") == login and marker in (comment.get("body") or ""):
                return comment
        return None

    # --- reactions ------------------------------------------------------
    def add_reaction(self, repo: str, comment_id: int, content: str) -> dict:
        reaction = {"id": self._next_reaction_id, "comment_id": comment_id, "content": content}
        self._next_reaction_id += 1
        self.reactions.append(reaction)
        return reaction

    def delete_reaction(self, repo: str, comment_id: int, reaction_id: int) -> None:
        self.reactions = [item for item in self.reactions if item["id"] != reaction_id]

    # --- issue / labels -------------------------------------------------
    def get_issue(self, repo: str, issue_number: int) -> dict:
        return {"number": issue_number, "labels": [{"name": name} for name in self.labels]}

    def add_labels(self, repo: str, issue_number: int, labels: list[str]) -> list[dict]:
        for label in labels:
            if label not in self.labels:
                self.labels.append(label)
        return [{"name": name} for name in self.labels]

    def remove_label(self, repo: str, issue_number: int, label: str) -> bool:
        if label in self.labels:
            self.labels.remove(label)
            return True
        return False

    # --- actions --------------------------------------------------------
    def get_workflow(self, repo: str, workflow_id: str) -> dict | None:
        return self.workflow

    def latest_workflow_run(self, repo: str, workflow_id: str) -> dict | None:
        return self.runs[-1] if self.runs else None

    def dispatch_workflow(self, repo: str, workflow_id: str, ref: str, inputs: dict[str, str]) -> None:
        self.dispatched.append(
            {"workflow_id": workflow_id, "ref": ref, "inputs": dict(inputs)}
        )
        self._next_run_id += 1
        self.runs.append(
            {
                "id": self._next_run_id,
                "run_number": len(self.runs) + 1,
                "html_url": f"https://example.test/run/{self._next_run_id}",
                "status": "queued",
            }
        )

    def wait_for_new_run(
        self,
        repo: str,
        workflow_id: str,
        previous_run_id: int | None,
        timeout: float = 20.0,
        interval: float = 2.0,
    ) -> dict | None:
        run = self.latest_workflow_run(repo, workflow_id)
        if run and run.get("id") != previous_run_id:
            return run
        return None


def make_context(api, args: list[str] | None = None, actor: str = "alice", association: str = "OWNER") -> Context:
    return Context(
        api=api,
        repo="acme/demo",
        issue_number=1,
        actor=actor,
        association=association,
        args=list(args or []),
        default_branch="main",
        bot_login="github-actions[bot]",
        server_url="https://github.com",
    )


def make_payload(
    body: str,
    *,
    association: str = "OWNER",
    login: str = "alice",
    user_type: str = "User",
    issue_number: int = 1,
    action: str = "created",
) -> dict:
    return {
        "action": action,
        "comment": {
            "id": 555,
            "body": body,
            "user": {"login": login, "type": user_type},
            "author_association": association,
        },
        "issue": {"number": issue_number},
        "repository": {"full_name": "acme/demo", "default_branch": "main"},
        "sender": {"login": login, "type": user_type},
    }
