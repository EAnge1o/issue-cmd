from __future__ import annotations

from datetime import datetime, timezone

BODY_LIMIT = 60_000


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def human_int(value: int) -> str:
    return f"{int(value):,}"


def cell(text: object) -> str:
    """Make arbitrary text safe inside a markdown table cell."""
    return (
        str(text)
        .replace("|", "\\|")
        .replace("\r", " ")
        .replace("\n", " ")
        .replace("`", "'")
        .strip()
    )


def details(summary: str, body: str, limit: int = 8_000) -> str:
    if len(body) > limit:
        body = body[:limit] + "\n\n…（已截断）"
    return f"<details><summary>{summary}</summary>\n\n{body}\n\n</details>"


def _longest_backtick_run(text: str) -> int:
    longest = 0
    current = 0
    for char in text:
        if char == "`":
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def code_block(body: str, language: str = "") -> str:
    fence = "`" * max(3, _longest_backtick_run(body) + 1)
    return f"{fence}{language}\n{body}\n{fence}"


def header(ok: bool, command_name: str, actor: str, duration: float, run_url: str | None) -> str:
    icon = "✅" if ok else "❌"
    meta = f"`{cell(actor)}` · {duration:.1f}s"
    if run_url:
        meta += f" · [运行日志]({run_url})"
    return f"### {icon} `/{command_name}`\n\n<sub>{meta}</sub>"


def marker(key: str) -> str:
    return f"\n\n<!-- ghbot:key={key} -->"


def kv_table(rows: list[tuple[str, str]]) -> str:
    lines = ["| 项目 | 值 |", "| --- | --- |"]
    lines.extend(f"| {name} | {value} |" for name, value in rows)
    return "\n".join(lines)


def bar(share: float, width: int = 18) -> str:
    share = max(0.0, min(1.0, share))
    filled = round(share * width)
    return "█" * filled + "░" * (width - filled)


def truncate(body: str, limit: int = BODY_LIMIT) -> str:
    if len(body) <= limit:
        return body
    return body[: limit - 40] + "\n\n…（响应太长，已截断）"
