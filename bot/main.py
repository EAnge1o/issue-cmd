"""Entry point: turn an issue_comment event into bot output."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

from bot import __version__, render
from bot import commands  # noqa: F401  (import registers all commands)
from bot.api import ApiError, GithubAPI
from bot.context import Context
from bot.errors import UserError
from bot.router import (
    LEVEL_LABELS,
    ParseError,
    UnknownCommand,
    is_allowed,
    lookup,
    parse,
)


@dataclass
class Settings:
    repo: str
    bot_login: str = "github-actions[bot]"
    server_url: str = "https://github.com"
    run_url: str | None = None


def settings_from_env() -> Settings:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    server_url = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    run_id = os.environ.get("GITHUB_RUN_ID")
    run_url = f"{server_url}/{repo}/actions/runs/{run_id}" if repo and run_id else None
    return Settings(
        repo=repo,
        bot_login=os.environ.get("BOT_LOGIN", "github-actions[bot]"),
        server_url=server_url,
        run_url=run_url,
    )


def log(message: str) -> None:
    print(f"[issue-cmd] {message}", flush=True)


def _upsert(api, settings: Settings, issue_number: int, key: str, body: str) -> dict:
    existing = api.find_bot_comment(settings.repo, issue_number, settings.bot_login, key)
    marker = f"<!-- ghbot:key={key} -->"
    if marker not in body:
        body += render.marker(key)
    if existing:
        return api.update_comment(settings.repo, existing["id"], body)
    return api.create_comment(settings.repo, issue_number, body)


def _deliver(api, settings: Settings, issue_number: int, body: str, key: str | None) -> dict:
    if key:
        return _upsert(api, settings, issue_number, key, body)
    return api.create_comment(settings.repo, issue_number, body)


def _react(api, settings: Settings, comment_id: int | None, content: str) -> int | None:
    if not comment_id:
        return None
    try:
        data = api.add_reaction(settings.repo, comment_id, content)
        return data.get("id") if isinstance(data, dict) else None
    except ApiError as error:
        log(f"reaction {content} failed: {error}")
        return None


def _unreact(api, settings: Settings, comment_id: int | None, reaction_id: int | None) -> None:
    if not comment_id or not reaction_id:
        return
    try:
        api.delete_reaction(settings.repo, comment_id, reaction_id)
    except ApiError as error:
        log(f"reaction cleanup failed: {error}")


def handle_event(payload: dict, api, settings: Settings) -> int:
    if payload.get("action") != "created":
        log(f"skip: action is {payload.get('action')!r}")
        return 0

    comment = payload.get("comment") or {}
    issue = payload.get("issue") or {}
    user = comment.get("user") or {}
    body = comment.get("body") or ""
    actor = (user.get("login") or (payload.get("sender") or {}).get("login") or "unknown")
    association = (comment.get("author_association") or "NONE").upper()
    issue_number = issue.get("number")

    if not issue_number or not settings.repo:
        log("skip: event is missing issue number or repository")
        return 0

    if user.get("type") == "Bot" or actor == settings.bot_login:
        log(f"skip: bot comment by {actor}")
        return 0

    try:
        parsed = parse(body)
    except ParseError as error:
        api.create_comment(
            settings.repo,
            issue_number,
            f"### ⚠️ 命令格式有误\n\n{error}\n\n发 `/help` 看所有命令。",
        )
        log(f"parse error from {actor}: {error}")
        return 0
    except UnknownCommand as error:
        suggested = "、".join(f"`/{name}`" for name in error.suggestions)
        hint = f"你是不是想用：{suggested}" if suggested else "发 `/help` 看所有命令。"
        _upsert(
            api,
            settings,
            issue_number,
            "unknown",
            f"### 🤔 没有 `/{error.name}` 这个命令\n\n{hint}",
        )
        log(f"unknown command from {actor}: {error.name}")
        return 0

    if parsed is None:
        log("skip: not a command")
        return 0

    if len(body) > 8_000:
        api.create_comment(settings.repo, issue_number, "### ⚠️ 命令太长了\n\n评论请控制在 8000 字以内。")
        return 0

    spec = lookup(parsed.name)
    if not is_allowed(spec.level, association):
        reply = "\n".join(
            [
                "### 🔒 权限不足",
                "",
                f"`/{spec.name}` 需要 **{LEVEL_LABELS.get(spec.level, spec.level)}** 权限，"
                f"你当前与仓库的关系是 `{association}`。",
            ]
        )
        _upsert(api, settings, issue_number, "denied", reply)
        log(f"denied /{spec.name} from {actor} ({association})")
        return 0

    started = time.monotonic()
    context = Context(
        api=api,
        repo=settings.repo,
        issue_number=issue_number,
        actor=actor,
        association=association,
        args=parsed.args,
        default_branch=(payload.get("repository") or {}).get("default_branch") or "main",
        bot_login=settings.bot_login,
        server_url=settings.server_url,
        run_url=settings.run_url,
        comment_id=comment.get("id"),
    )
    rocket = _react(api, settings, comment.get("id"), "rocket")

    try:
        content = spec.handler(context)
        ok = True
        exit_code = 0
    except UserError as error:
        content = str(error)
        ok = False
        exit_code = 0
    except Exception:
        content = "命令执行失败，细节见下方。\n\n" + render.details(
            "错误堆栈",
            render.code_block(traceback.format_exc(), "text"),
        )
        ok = False
        exit_code = 1

    duration = time.monotonic() - started
    final = render.header(ok, spec.name, actor, duration, settings.run_url) + "\n\n" + content
    key = spec.name if (ok and spec.mode == "upsert" and not parsed.force_new) else None
    if key:
        final += render.marker(key)

    result = _deliver(api, settings, issue_number, render.truncate(final), key)
    _unreact(api, settings, comment.get("id"), rocket)
    _react(api, settings, comment.get("id"), "+1" if ok else "-1")
    _write_summary(spec.name, actor, association, ok, duration, result, settings)
    log(
        f"/{spec.name} by {actor} ({association}) -> {'ok' if ok else 'fail'} "
        f"in {duration:.1f}s: {result.get('html_url', 'no url')}"
    )
    return exit_code


def _write_summary(
    command_name: str,
    actor: str,
    association: str,
    ok: bool,
    duration: float,
    result: dict,
    settings: Settings,
) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    icon = "✅" if ok else "❌"
    lines = [
        f"## {icon} `/{command_name}`",
        "",
        "| 字段 | 值 |",
        "| --- | --- |",
        f"| 触发者 | `{actor}` |",
        f"| 权限关系 | `{association}` |",
        f"| 耗时 | {duration:.1f}s |",
        f"| 结果 | [评论]({result.get('html_url', '')}) |",
    ]
    if settings.run_url:
        lines.append(f"| 运行 | [日志]({settings.run_url}) |")
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as error:
        log(f"cannot write job summary: {error}")


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-cmd")
    parser.add_argument("--event", help="path to an event payload JSON (defaults to GITHUB_EVENT_PATH)")
    parser.add_argument("--demo", action="store_true", help="print the help output without calling GitHub")
    args = parser.parse_args(argv)

    if args.demo:
        context = Context(
            api=None,
            repo="acme/demo",
            issue_number=1,
            actor="octocat",
            association="OWNER",
            args=[],
            default_branch="main",
            bot_login="github-actions[bot]",
            server_url="https://github.com",
        )
        print(f"IssueBot v{__version__}\n")
        print(lookup("help").handler(context))
        return 0

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        print("GITHUB_TOKEN is not set", file=sys.stderr)
        return 2

    event_path = args.event or os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        print("GITHUB_EVENT_PATH is not set (or pass --event)", file=sys.stderr)
        return 2

    payload = json.loads(Path(event_path).read_text(encoding="utf-8"))
    settings = settings_from_env()
    if not settings.repo:
        settings.repo = (payload.get("repository") or {}).get("full_name", "")
    api = GithubAPI(token)
    return handle_event(payload, api, settings)


if __name__ == "__main__":
    raise SystemExit(run())
