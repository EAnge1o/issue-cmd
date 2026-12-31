from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Context:
    """Everything a command handler needs to know about the current invocation."""

    api: Any
    repo: str
    issue_number: int
    actor: str
    association: str
    args: list[str]
    default_branch: str
    bot_login: str
    server_url: str
    run_url: str | None = None
    comment_id: int | None = None
