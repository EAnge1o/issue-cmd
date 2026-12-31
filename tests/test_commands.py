import pytest

from bot import commands  # noqa: F401
from bot.errors import UserError
from bot.router import COMMANDS, lookup
from fakes import FakeAPI, make_context


def test_help_lists_every_registered_command():
    body = lookup("help").handler(make_context(None))
    for name in COMMANDS:
        assert f"/{name}" in body
    assert "所有人" in body


def test_ping_reports_actor_and_association():
    body = lookup("ping").handler(make_context(FakeAPI(), association="CONTRIBUTOR"))
    assert "pong" in body
    assert "alice" in body
    assert "CONTRIBUTOR" in body


def test_stats_renders_repo_numbers():
    body = lookup("stats").handler(make_context(FakeAPI()))
    assert "1,234" in body
    assert "Python" in body
    assert "v1.0.0" in body
    assert "MIT" in body


def test_note_add_then_list():
    api = FakeAPI()
    added = lookup("note").handler(make_context(api, ["add", "记住", "这件事"]))
    assert "已保存第 1 条" in added
    assert "记住 这件事" in added


def test_note_requires_text():
    with pytest.raises(UserError):
        lookup("note").handler(make_context(FakeAPI(), ["add"]))


def test_note_remove_unknown_id():
    with pytest.raises(UserError):
        lookup("note").handler(make_context(FakeAPI(), ["rm", "9"]))


def test_label_list():
    api = FakeAPI()
    api.labels = ["bug", "help wanted"]
    body = lookup("label").handler(make_context(api, ["list"]))
    assert "bug" in body
    assert "help wanted" in body


def test_label_add_and_remove():
    api = FakeAPI()
    lookup("label").handler(make_context(api, ["add", "bug"]))
    assert api.labels == ["bug"]
    lookup("label").handler(make_context(api, ["rm", "bug"]))
    assert api.labels == []


def test_deploy_dispatches_workflow():
    api = FakeAPI()
    body = lookup("deploy").handler(make_context(api, ["production"]))
    assert api.dispatched[0]["inputs"]["environment"] == "production"
    assert api.dispatched[0]["inputs"]["requested_by"] == "alice"
    assert api.dispatched[0]["inputs"]["issue"] == "1"
    assert "运行 #2" in body


def test_deploy_defaults_to_staging():
    api = FakeAPI()
    lookup("deploy").handler(make_context(api))
    assert api.dispatched[0]["inputs"]["environment"] == "staging"


def test_deploy_rejects_unknown_environment():
    with pytest.raises(UserError):
        lookup("deploy").handler(make_context(FakeAPI(), ["qa"]))


def test_deploy_without_workflow():
    api = FakeAPI()
    api.workflow = None
    with pytest.raises(UserError):
        lookup("deploy").handler(make_context(api))
