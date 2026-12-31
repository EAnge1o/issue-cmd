from __future__ import annotations

from bot import render
from bot.context import Context
from bot.errors import UserError
from bot.router import COMMANDS, LEVEL_LABELS, command
from bot.store import MAX_NOTE_LENGTH, MAX_NOTES, NoteStore, encode_payload

DEPLOY_WORKFLOW = "deploy.yml"
DEPLOY_ENVIRONMENTS = ("staging", "production", "preview")


@command(
    "help",
    summary="列出所有命令",
    usage="/help",
    level="anyone",
    mode="upsert",
    aliases=("h",),
)
def cmd_help(ctx: Context) -> str:
    rows = ["| 命令 | 权限 | 说明 |", "| --- | --- | --- |"]
    for spec in sorted(COMMANDS.values(), key=lambda item: item.name):
        names = f"`/{spec.name}`"
        if spec.aliases:
            names += " / " + " / ".join(f"`/{alias}`" for alias in spec.aliases)
        rows.append(f"| {names} | {LEVEL_LABELS.get(spec.level, spec.level)} | {spec.summary} |")
    usage = "\n".join(spec.usage for spec in sorted(COMMANDS.values(), key=lambda item: item.name))
    return "\n".join(
        [
            "在任意 issue 里发评论就能调用，命令必须以 `/` 开头。",
            "",
            *rows,
            "",
            render.details("用法示例", render.code_block(usage)),
            "",
            "<sub>加 `--new` 可以让结果另起一条评论。</sub>",
        ]
    )


@command(
    "ping",
    summary="检查 bot 是否在线",
    usage="/ping",
    level="contributor",
    mode="upsert",
)
def cmd_ping(ctx: Context) -> str:
    rows = [
        ("仓库", f"`{render.cell(ctx.repo)}`"),
        ("Issue", f"#{ctx.issue_number}"),
        ("触发者", f"`{render.cell(ctx.actor)}`"),
        ("权限关系", f"`{render.cell(ctx.association or 'NONE')}`"),
        ("默认分支", f"`{render.cell(ctx.default_branch)}`"),
        ("Bot 账号", f"`{render.cell(ctx.bot_login)}`"),
        ("服务器时间", render.utc_now()),
    ]
    return "pong 🏓\n\n" + render.kv_table(rows)


@command(
    "stats",
    summary="仓库概览（star、语言、release）",
    usage="/stats",
    level="contributor",
    mode="upsert",
)
def cmd_stats(ctx: Context) -> str:
    repo = ctx.api.get_repo(ctx.repo)
    languages = ctx.api.get_languages(ctx.repo)
    release = ctx.api.get_latest_release(ctx.repo)

    rows = [
        ("⭐ Stars", render.human_int(repo.get("stargazers_count") or 0)),
        ("🍴 Forks", render.human_int(repo.get("forks_count") or 0)),
        ("👀 Watchers", render.human_int(repo.get("subscribers_count") or repo.get("watchers_count") or 0)),
        ("🎫 打开的 Issue/PR", render.human_int(repo.get("open_issues_count") or 0)),
        ("💾 体积", f"{render.human_int(repo.get('size') or 0)} KB"),
        ("🧾 License", (repo.get("license") or {}).get("spdx_id") or "无"),
        ("🌿 默认分支", f"`{render.cell(repo.get('default_branch') or '-')}`"),
        ("🕒 最近推送", (repo.get("pushed_at") or "-")[:10]),
        ("📅 创建于", (repo.get("created_at") or "-")[:10]),
    ]
    parts = [f"**{repo.get('full_name') or ctx.repo}**", ""]
    description = repo.get("description")
    if description:
        parts.extend([description, ""])
    parts.append(render.kv_table(rows))

    if languages:
        total = sum(languages.values()) or 1
        top = sorted(languages.items(), key=lambda item: item[1], reverse=True)[:6]
        lines = [
            f"{name:<12} {render.bar(value / total)} {value / total:5.1%}"
            for name, value in top
        ]
        parts.extend(["", "**语言分布**", "", render.code_block("\n".join(lines))])

    if release:
        name = release.get("name") or release.get("tag_name") or "release"
        published = (release.get("published_at") or "")[:10]
        parts.extend(
            [
                "",
                f"**最新 Release**：[{render.cell(name)}]({release.get('html_url')}) · `{published}`",
            ]
        )
    return "\n".join(parts)


@command(
    "note",
    summary="用评论当数据库存备忘",
    usage="/note add 内容 | /note list | /note rm <id>",
    level="member",
    mode="upsert",
)
def cmd_note(ctx: Context) -> str:
    existing = ctx.api.find_bot_comment(ctx.repo, ctx.issue_number, ctx.bot_login, "note")
    store = NoteStore.from_comment(existing["body"]) if existing else NoteStore()

    args = ctx.args
    sub = (args[0] if args else "list").lower()
    message = ""
    if sub in {"add", "a"}:
        text = " ".join(args[1:]).strip()
        if not text:
            raise UserError("用法：`/note add 要存的内容`")
        try:
            note = store.add(text, ctx.actor, render.utc_now())
        except ValueError as error:
            raise UserError(str(error)) from error
        message = f"已保存第 {note.id} 条。"
    elif sub in {"rm", "remove", "del", "delete"}:
        if len(args) < 2 or not args[1].isdigit():
            raise UserError("用法：`/note rm <编号>`")
        if not store.remove(int(args[1])):
            raise UserError(f"没有编号为 {args[1]} 的备忘。")
        message = f"已删除第 {args[1]} 条。"
    elif sub not in {"list", "ls"}:
        raise UserError("用法：`/note add 内容`、`/note list`、`/note rm <id>`")

    parts = []
    if message:
        parts.extend([message, ""])
    parts.append(_render_notes(store))
    payload = encode_payload(store.to_payload())
    return f"<!-- ghbot:data:{payload} -->\n" + "\n".join(parts)


def _render_notes(store: NoteStore) -> str:
    parts = [f"**备忘**（{len(store.notes)}/{MAX_NOTES}）", ""]
    if not store.notes:
        parts.append("还没有备忘，用 `/note add 内容` 存第一条。")
        return "\n".join(parts)
    parts.extend(["| # | 内容 | 作者 | 时间 |", "| --- | --- | --- | --- |"])
    for note in store.notes:
        parts.append(
            f"| {note.id} | {render.cell(note.text)} | `{render.cell(note.author)}` | {render.cell(note.created_at)} |"
        )
    parts.extend(
        [
            "",
            f"<sub>上限 {MAX_NOTES} 条 / 每条 {MAX_NOTE_LENGTH} 字 · `/note rm <id>` 删除</sub>",
        ]
    )
    return "\n".join(parts)


@command(
    "label",
    summary="增删当前 issue 的标签",
    usage="/label add bug | /label rm bug | /label list",
    level="member",
    mode="append",
)
def cmd_label(ctx: Context) -> str:
    args = ctx.args
    sub = (args[0] if args else "list").lower()

    if sub in {"list", "ls"}:
        issue = ctx.api.get_issue(ctx.repo, ctx.issue_number)
        labels = issue.get("labels") or []
        if not labels:
            return "当前 issue 没有标签。"
        names = "、".join(f"`{render.cell(item.get('name', ''))}`" for item in labels)
        return f"当前标签（{len(labels)}）：{names}"

    name = " ".join(args[1:]).strip()
    if not name:
        raise UserError("用法：`/label add <标签名>` 或 `/label rm <标签名>`")
    if sub == "add":
        ctx.api.add_labels(ctx.repo, ctx.issue_number, [name])
        return f"已添加标签 `{render.cell(name)}`。"
    if sub in {"rm", "remove", "del"}:
        if not ctx.api.remove_label(ctx.repo, ctx.issue_number, name):
            raise UserError(f"issue 上没有 `{render.cell(name)}` 这个标签。")
        return f"已移除标签 `{render.cell(name)}`。"
    raise UserError("用法：`/label add <标签名>`、`/label rm <标签名>`、`/label list`")


@command(
    "deploy",
    summary="触发 deploy.yml 工作流",
    usage="/deploy [staging|production|preview]",
    level="member",
    mode="append",
    aliases=("ship",),
)
def cmd_deploy(ctx: Context) -> str:
    workflow = ctx.api.get_workflow(ctx.repo, DEPLOY_WORKFLOW)
    if workflow is None:
        raise UserError("仓库里没有 `.github/workflows/deploy.yml`，先放一个部署工作流（模板自带一个占位的）。")

    environment = (ctx.args[0].lower() if ctx.args else "staging")
    if environment not in DEPLOY_ENVIRONMENTS:
        raise UserError("环境只支持：" + "、".join(f"`{item}`" for item in DEPLOY_ENVIRONMENTS))

    previous = ctx.api.latest_workflow_run(ctx.repo, DEPLOY_WORKFLOW)
    ctx.api.dispatch_workflow(
        ctx.repo,
        DEPLOY_WORKFLOW,
        ctx.default_branch,
        {
            "environment": environment,
            "requested_by": ctx.actor,
            "issue": str(ctx.issue_number),
        },
    )
    run = ctx.api.wait_for_new_run(
        ctx.repo,
        DEPLOY_WORKFLOW,
        previous.get("id") if previous else None,
    )
    if not run:
        actions_url = f"{ctx.server_url}/{ctx.repo}/actions/workflows/{DEPLOY_WORKFLOW}"
        return f"已触发部署 → **{environment}**，暂时没拿到运行记录，去 [Actions]({actions_url}) 看。"

    return "\n".join(
        [
            f"已触发部署 → **{environment}**",
            "",
            f"[运行 #{run.get('run_number', '?')}]({run.get('html_url')}) · 状态 `{run.get('status', 'queued')}`",
            "",
            "<sub>跑完 deploy.yml 会把结果回帖到这个 issue。</sub>",
        ]
    )
