from bot.main import Settings, handle_event
from fakes import FakeAPI, make_payload

SETTINGS = Settings(repo="acme/demo", run_url="https://example.test/run/1")


def bot_comments(api: FakeAPI) -> list[dict]:
    return [comment for comment in api.comments if comment["user"]["login"] == "github-actions[bot]"]


def test_ping_creates_comment_and_reactions():
    api = FakeAPI()
    code = handle_event(make_payload("/ping", association="CONTRIBUTOR"), api, SETTINGS)
    assert code == 0
    assert len(bot_comments(api)) == 1
    assert "✅" in bot_comments(api)[0]["body"]
    assert [reaction["content"] for reaction in api.reactions] == ["+1"]


def test_ignores_bot_comments():
    api = FakeAPI()
    handle_event(make_payload("/stats", user_type="Bot", login="renovate[bot]"), api, SETTINGS)
    assert api.comments == []


def test_ignores_plain_comments():
    api = FakeAPI()
    handle_event(make_payload("今天天气不错"), api, SETTINGS)
    assert api.comments == []


def test_ignores_old_events():
    api = FakeAPI()
    handle_event(make_payload("/ping", action="edited"), api, SETTINGS)
    assert api.comments == []


def test_unknown_command_suggests_close_match():
    api = FakeAPI()
    handle_event(make_payload("/stat"), api, SETTINGS)
    body = bot_comments(api)[0]["body"]
    assert "没有 `/stat`" in body
    assert "`/stats`" in body


def test_repeated_unknown_commands_share_one_comment():
    api = FakeAPI()
    handle_event(make_payload("/nope"), api, SETTINGS)
    handle_event(make_payload("/nope2"), api, SETTINGS)
    assert len(bot_comments(api)) == 1


def test_malformed_command_reports_parse_error():
    api = FakeAPI()
    handle_event(make_payload('/note add "oops'), api, SETTINGS)
    assert "格式有误" in bot_comments(api)[0]["body"]


def test_permission_denied_for_non_member():
    api = FakeAPI()
    handle_event(make_payload("/deploy", association="NONE"), api, SETTINGS)
    assert "权限不足" in bot_comments(api)[0]["body"]
    assert api.dispatched == []


def test_user_error_does_not_fail_the_job():
    api = FakeAPI()
    code = handle_event(make_payload("/note add", association="OWNER"), api, SETTINGS)
    assert code == 0
    assert "❌" in bot_comments(api)[0]["body"]


def test_upsert_keeps_one_stats_comment():
    api = FakeAPI()
    handle_event(make_payload("/stats"), api, SETTINGS)
    handle_event(make_payload("/stats"), api, SETTINGS)
    assert len(bot_comments(api)) == 1
    assert "✅" in bot_comments(api)[0]["body"]


def test_force_new_creates_second_comment():
    api = FakeAPI()
    handle_event(make_payload("/stats"), api, SETTINGS)
    handle_event(make_payload("/stats --new"), api, SETTINGS)
    assert len(bot_comments(api)) == 2


def test_note_state_survives_between_runs():
    api = FakeAPI()
    handle_event(make_payload("/note add 第一条"), api, SETTINGS)
    handle_event(make_payload("/note add 第二条"), api, SETTINGS)
    assert len(bot_comments(api)) == 1
    body = bot_comments(api)[0]["body"]
    assert "第一条" in body
    assert "第二条" in body
    assert "2/20" in body


def test_note_remove_updates_same_comment():
    api = FakeAPI()
    handle_event(make_payload("/note add 要删掉的"), api, SETTINGS)
    handle_event(make_payload("/note rm 1"), api, SETTINGS)
    body = bot_comments(api)[0]["body"]
    assert "要删掉的" not in body
    assert "0/20" in body


def test_deploy_from_comment_triggers_workflow():
    api = FakeAPI()
    code = handle_event(make_payload("/deploy staging"), api, SETTINGS)
    assert code == 0
    assert api.dispatched[0]["inputs"]["environment"] == "staging"
    assert api.dispatched[0]["ref"] == "main"
    assert "运行 #2" in bot_comments(api)[0]["body"]


def test_label_command_uses_api():
    api = FakeAPI()
    handle_event(make_payload("/label add bug"), api, SETTINGS)
    assert api.labels == ["bug"]
