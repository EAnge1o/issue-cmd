from __future__ import annotations

import base64
import json
import re
from dataclasses import asdict, dataclass

MAX_NOTES = 20
MAX_NOTE_LENGTH = 200

PAYLOAD_RE = re.compile(r"<!-- ghbot:data:([A-Za-z0-9+/=]+) -->")


def encode_payload(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def decode_payload(comment_body: str) -> dict:
    match = PAYLOAD_RE.search(comment_body)
    if not match:
        return {}
    try:
        return json.loads(base64.b64decode(match.group(1)).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}


@dataclass
class Note:
    id: int
    text: str
    author: str
    created_at: str


class NoteStore:
    """Notes persisted inside one bot comment, which acts as a tiny document DB."""

    def __init__(self, notes: list[Note] | None = None) -> None:
        self.notes = list(notes or [])

    @classmethod
    def from_comment(cls, body: str) -> "NoteStore":
        data = decode_payload(body)
        notes: list[Note] = []
        for item in data.get("notes", []):
            try:
                notes.append(
                    Note(
                        id=int(item["id"]),
                        text=str(item["text"]),
                        author=str(item["author"]),
                        created_at=str(item["created_at"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return cls(notes)

    def add(self, text: str, author: str, created_at: str) -> Note:
        text = text.strip()
        if not text:
            raise ValueError("内容不能为空")
        if len(text) > MAX_NOTE_LENGTH:
            raise ValueError(f"内容最多 {MAX_NOTE_LENGTH} 个字符")
        if len(self.notes) >= MAX_NOTES:
            raise ValueError(f"最多存 {MAX_NOTES} 条，先删几条再加")
        note = Note(
            id=max((note.id for note in self.notes), default=0) + 1,
            text=text,
            author=author,
            created_at=created_at,
        )
        self.notes.append(note)
        return note

    def remove(self, note_id: int) -> bool:
        before = len(self.notes)
        self.notes = [note for note in self.notes if note.id != note_id]
        return len(self.notes) < before

    def to_payload(self) -> dict:
        return {"v": 1, "notes": [asdict(note) for note in self.notes]}
