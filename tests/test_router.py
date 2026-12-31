import pytest

from bot import commands  # noqa: F401
from bot.router import (
    COMMANDS,
    ParseError,
    UnknownCommand,
    is_allowed,
    parse,
)


def test_parse_basic():
    parsed = parse("/stats")
    assert parsed is not None
    assert parsed.name == "stats"
    assert parsed.args == []
    assert parsed.force_new is False


def test_parse_requires_slash():
    assert parse("hello") is None
    assert parse("") is None
    assert parse("/") is None


def test_parse_quoted_args():
    parsed = parse('/note add "hello world" 第二句')
    assert parsed is not None
    assert parsed.args == ["add", "hello world", "第二句"]


def test_parse_force_new_flag():
    parsed = parse("/stats --new")
    assert parsed is not None
    assert parsed.args == []
    assert parsed.force_new is True


def test_parse_alias():
    parsed = parse("/h")
    assert parsed is not None
    assert parsed.name == "help"


def test_parse_case_insensitive():
    parsed = parse("/STATS")
    assert parsed is not None
    assert parsed.name == "stats"


def test_parse_unknown_command_suggests():
    with pytest.raises(UnknownCommand) as error:
        parse("/stat")
    assert "stats" in error.value.suggestions


def test_parse_unclosed_quote():
    with pytest.raises(ParseError):
        parse('/note add "unclosed')


def test_permission_matrix():
    assert is_allowed("anyone", "NONE")
    assert is_allowed("contributor", "CONTRIBUTOR")
    assert not is_allowed("contributor", "NONE")
    assert is_allowed("member", "COLLABORATOR")
    assert not is_allowed("member", "CONTRIBUTOR")
    assert not is_allowed("member", "")


def test_every_command_has_docs():
    for spec in COMMANDS.values():
        assert spec.summary
        assert spec.usage.startswith("/")
        assert spec.level in {"anyone", "contributor", "member"}
        assert spec.mode in {"append", "upsert"}
