from __future__ import annotations

import difflib
import shlex
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from bot.context import Context

Handler = Callable[["Context"], str]

LEVEL_ANYONE = "anyone"
LEVEL_CONTRIBUTOR = "contributor"
LEVEL_MEMBER = "member"

LEVEL_LABELS = {
    LEVEL_ANYONE: "所有人",
    LEVEL_CONTRIBUTOR: "贡献者",
    LEVEL_MEMBER: "维护者",
}

_ALLOWED_ASSOCIATIONS = {
    LEVEL_ANYONE: None,
    LEVEL_CONTRIBUTOR: frozenset({"OWNER", "MEMBER", "COLLABORATOR", "CONTRIBUTOR"}),
    LEVEL_MEMBER: frozenset({"OWNER", "MEMBER", "COLLABORATOR"}),
}


@dataclass(frozen=True)
class Command:
    name: str
    summary: str
    usage: str
    level: str
    mode: str
    handler: Handler
    aliases: tuple[str, ...] = ()


COMMANDS: dict[str, Command] = {}
_ALIASES: dict[str, str] = {}


def command(
    name: str,
    summary: str,
    usage: str,
    *,
    level: str = LEVEL_MEMBER,
    mode: str = "append",
    aliases: tuple[str, ...] = (),
):
    """Register a handler for /name. mode is "append" or "upsert"."""

    def register(handler: Handler) -> Handler:
        spec = Command(
            name=name,
            summary=summary,
            usage=usage,
            level=level,
            mode=mode,
            handler=handler,
            aliases=tuple(aliases),
        )
        COMMANDS[name] = spec
        for alias in spec.aliases:
            _ALIASES[alias] = name
        return handler

    return register


class ParseError(ValueError):
    pass


class UnknownCommand(LookupError):
    def __init__(self, name: str, suggestions: list[str]) -> None:
        super().__init__(name)
        self.name = name
        self.suggestions = suggestions


@dataclass(frozen=True)
class Parsed:
    name: str
    args: list[str]
    force_new: bool


def parse(body: str) -> Parsed | None:
    text = body.strip()
    if len(text) < 2 or not text.startswith("/"):
        return None
    try:
        tokens = shlex.split(text)
    except ValueError as error:
        raise ParseError("命令里的引号没有配对") from error
    if not tokens:
        return None
    name = tokens[0][1:].strip().lower()
    if not name:
        return None
    args = tokens[1:]
    force_new = "--new" in args
    args = [arg for arg in args if arg != "--new"]
    name = _ALIASES.get(name, name)
    if name not in COMMANDS:
        raise UnknownCommand(name, difflib.get_close_matches(name, sorted(COMMANDS), n=3))
    return Parsed(name=name, args=args, force_new=force_new)


def lookup(name: str) -> Command:
    return COMMANDS[name]


def is_allowed(level: str, association: str) -> bool:
    allowed = _ALLOWED_ASSOCIATIONS.get(level)
    if allowed is None:
        return True
    return (association or "NONE").upper() in allowed
