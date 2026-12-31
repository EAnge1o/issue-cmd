# issue-cmd

把 issue 评论当命令行，把 GitHub Actions 当后端。零服务器、自带鉴权、自带审计。

在线预览：https://eange1o.github.io/issue-cmd/

```
用户评论：  /stats
              │
              │  issue_comment 事件
              ▼
GitHub Actions（永远用默认分支的代码）
              │
              │  bot/main.py：解析 → 鉴权 → 执行
              ▼
GitHub REST API（评论、标签、reactions、workflow_dispatch）
              │
              ▼
回帖：视图类命令原地更新，事件类命令追加一条
```

## 5 分钟跑起来

1. 新建一个仓库（公开仓库的 Actions 分钟数免费，推荐），把本目录整个推上去。
2. 打开仓库的 **Settings → Actions → General → Workflow permissions**，选 **Read and write permissions**，保存。
   - 不打开这个，`GITHUB_TOKEN` 只能读，bot 没法回帖。
3. 开一个 issue，评论 `/help`。
4. 几秒后 bot 会用 `github-actions[bot]` 的身份回复命令列表。

注意：`issue_comment` 工作流只会从**默认分支**加载。改完 `bot.yml` 记得合进 `main`。

想试部署命令，评论 `/deploy production`，会把 `site/` 发布到 https://eange1o.github.io/issue-cmd/；用 `/deploy staging` 只构建不发布。跑完 `deploy.yml` 会把结果回帖到这个 issue。

## 内置命令

| 命令 | 权限 | 说明 |
| --- | --- | --- |
| `/help` | 所有人 | 命令列表和用法 |
| `/ping` | 贡献者 | 检查 bot 在线，顺带显示你的权限关系 |
| `/stats` | 贡献者 | star、fork、语言分布、最新 release |
| `/note add 内容` | 维护者 | 把一条备忘存进“评论数据库” |
| `/note list` / `/note rm <id>` | 维护者 | 查看 / 删除备忘 |
| `/label add bug` / `/label rm bug` / `/label list` | 维护者 | 管理当前 issue 的标签 |
| `/deploy [staging\|production\|preview]` | 维护者 | production 发布 Pages，staging/preview 只构建 |

别名：`/h`、`/ship`。加 `--new` 可以强制另起一条评论（默认视图类命令会更新原来那条）。

权限三级：

- **所有人**：任何能评论的人。
- **贡献者**：`OWNER`、`MEMBER`、`COLLABORATOR`、`CONTRIBUTOR`。
- **维护者**：`OWNER`、`MEMBER`、`COLLABORATOR`。

级别来自评论自带的 `author_association`，不需要额外查询。

## 部署到 GitHub Pages

这个仓库已经接好 Pages，发布源是 **GitHub Actions**：

- `/deploy production`：把 `site/` 发布到 https://eange1o.github.io/issue-cmd/
- `/deploy staging`、`/deploy preview`：只构建并上传 artifact，不发布，适合先验证
- 跑完 `deploy.yml` 会把结果回帖到触发命令的 issue

页面内容都在 `site/`，改完 HTML/CSS 再发一次 `/deploy production` 就更新。换成你自己的项目时，把 `deploy.yml` 里 `upload-pages-artifact` 的 `path` 指向构建产物（比如 `dist`），并在它前面加构建步骤。

> 如果是 fork 出去的仓库，需要先在 Settings → Pages 里把 Source 设为 **GitHub Actions**。

## 三个关键设计

**1. 只跑默认分支的代码。** 工作流 `checkout` 时显式指定默认分支。别人在 PR 评论里发命令，执行的也是合并后的 bot 代码，PR 无法偷偷改 bot 逻辑。用户输入也不会进 shell：命令经过 `shlex` 解析后按参数传递，没有 `eval`、没有字符串拼命令。

**2. 视图命令 upsert，事件命令 append。** `/stats`、`/help`、`/note` 会找到自己上一条带标记的评论并原地更新，issue 不会越刷越长；`/deploy`、`/label` 追加新评论，保留完整操作记录。标记长这样：

```html
<!-- ghbot:key=stats -->
```

**3. 评论就是数据库。** `/note` 的状态直接编码在它自己的评论里：

```html
<!-- ghbot:data:eyJ2IjoxLCJub3RlcyI6W119 -->
```

base64 里是 JSON（`{"v":1,"notes":[...]}`），上限 20 条、每条 200 字。想导出数据，拿评论 API 一查就行：

```bash
gh api repos/OWNER/REPO/issues/1/comments \
  --jq '.[] | select(.body | contains("ghbot:data:")) | .body'
```

这个模式可以随便扩展：投票、清单、定时任务的状态，都能塞进一条评论里。

## 加自己的命令

在 `bot/commands.py` 里加一个函数，重启（下次评论）就生效：

```python
from bot.router import command
from bot.errors import UserError

@command(
    "echo",
    summary="原样复读",
    usage="/echo <内容>",
    level="member",      # anyone / contributor / member
    mode="append",       # append / upsert
    aliases=("say",),
)
def cmd_echo(ctx):
    if not ctx.args:
        raise UserError("用法：`/echo 内容`")
    return " ".join(ctx.args)
```

`ctx` 里能拿到 `api`（REST 客户端）、`repo`、`issue_number`、`actor`、`association`、`args`、`default_branch` 等。抛 `UserError` 会显示成一条友好的 ❌ 回复，不会把堆栈刷到 issue 里。

需要新的 API 能力，就在 `bot/api.py` 的 `GithubAPI` 上加方法，并在 `tests/fakes.py` 里补一个假实现。

## 安全模型

- **默认分支执行 + 最小权限**：`contents: read`、`issues: write`、`actions: write`，仅此而已。
- **写操作全部锁在维护者**：公开仓库里任何人都能触发 `/help`，但 `/deploy`、`/note`、`/label` 只有维护者能跑。
- **防循环**：`user.type == "Bot"` 和 `BOT_LOGIN` 都会被忽略，bot 回复自己不会再次触发。
- **同一 issue 串行**：`concurrency` 按 issue 分组，两个命令不会同时改同一条评论。
- **PR 评论可以用，但跑的永远是默认分支代码**；fork 来的 PR 也改不了 bot。
- **公开仓库防滥用**：如果担心有人刷 `/stats` 消耗 Actions 分钟，把 `bot/commands.py` 里对应命令的 `level` 从 `contributor` 改成 `member` 即可。

## 审计

- 每次运行的 **Actions → 运行记录 → Summary** 里都有一张小表：谁、什么权限、耗时、结果链接。
- issue 里的评论本身就是操作日志；`/deploy` 这类事件命令永不覆盖。
- 运行日志里还有一行 `[issue-cmd] /stats by alice (OWNER) -> ok ...`，方便 grep。

## 本地开发

```bash
python -m venv .venv
.venv\Scripts\activate        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

python -m bot.main --demo     # 离线预览 /help 的渲染结果
pytest                        # 全部用 FakeAPI，不联网
ruff check .
```

目录：

```
.github/workflows/bot.yml     # 入口：issue_comment
.github/workflows/deploy.yml  # /deploy 触发：构建 site/ 并发布 Pages
site/                         # GitHub Pages 落地页
bot/main.py                   # 事件→解析→鉴权→执行→回帖
bot/router.py                 # 命令注册表和权限
bot/commands.py               # 所有命令实现
bot/store.py                  # 评论当数据库
bot/api.py                    # GitHub REST 客户端
tests/                        # 50+ 个离线测试
```

## 常见问题

**评论了没反应？**
检查默认分支上有没有 `bot.yml`、Actions 是否启用、评论第一个字符是不是 `/`、Workflow permissions 是不是读写。

**报 `Resource not accessible by integration`？**
基本都是 Workflow permissions 没开成 Read and write，或者 `bot.yml` 里的 `permissions` 被改小了。

**bot 的回复为什么不触发其他工作流？**
`GITHUB_TOKEN` 产生的事件默认不会触发新工作流（防递归）。`workflow_dispatch` 和 `repository_dispatch` 是例外，所以 `/deploy` 能正常派发。确实需要 PAT 时，把 token 换掉并设置 `BOT_LOGIN` 为那个账号的用户名。

**私有仓库注意额度。**
私有仓库每月 2000 分钟（Free 计划），每条命令都会起一个 job，大约 15–25 秒。公开仓库不计量。

**标签不存在？**
`/label add` 只能应用仓库里已经存在的标签，不会自动创建。先在 Issues → Labels 里建好。

**能在 PR 评论里用吗？**
能，`/stats`、`/label` 在 PR 线程里也正常。`/deploy` 一样受维护者权限保护。

## 接下来可以加

- `/remind 2d 内容` + 一个每日 `schedule` 工作流，把提醒发回 issue。
- `/approve` 两段式部署：先申请，另一个维护者批准后再 dispatch。
- issue 表单当 UI：选环境、填参数，提交后自动生成一条命令评论。
- 多仓库 dispatch：一个控制台 issue 管理多个下游仓库。
