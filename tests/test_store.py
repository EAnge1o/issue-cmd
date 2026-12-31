import base64

import pytest

from bot.store import (
    MAX_NOTE_LENGTH,
    MAX_NOTES,
    NoteStore,
    decode_payload,
    encode_payload,
)


def test_payload_roundtrip_with_unicode():
    store = NoteStore()
    store.add("中文备忘 with emoji 🚀", "alice", "2025-01-01 00:00 UTC")
    encoded = encode_payload(store.to_payload())
    restored = NoteStore.from_comment(f"<!-- ghbot:data:{encoded} -->")
    assert len(restored.notes) == 1
    assert restored.notes[0].text == "中文备忘 with emoji 🚀"
    assert restored.notes[0].author == "alice"


def test_decode_missing_marker():
    assert decode_payload("just a comment") == {}


def test_decode_invalid_json():
    encoded = base64.b64encode(b"not json").decode()
    assert decode_payload(f"<!-- ghbot:data:{encoded} -->") == {}


def test_from_comment_skips_bad_entries():
    encoded = encode_payload({"notes": [{"id": 1, "text": "ok", "author": "a", "created_at": "t"}, {"bad": True}]})
    store = NoteStore.from_comment(f"<!-- ghbot:data:{encoded} -->")
    assert len(store.notes) == 1


def test_ids_increment_after_removal():
    store = NoteStore()
    first = store.add("one", "a", "t")
    second = store.add("two", "a", "t")
    assert first.id == 1
    assert second.id == 2
    assert store.remove(1)
    third = store.add("three", "a", "t")
    assert third.id == 3


def test_remove_missing_returns_false():
    assert NoteStore().remove(99) is False


def test_empty_text_rejected():
    with pytest.raises(ValueError):
        NoteStore().add("   ", "a", "t")


def test_length_limit():
    with pytest.raises(ValueError):
        NoteStore().add("x" * (MAX_NOTE_LENGTH + 1), "a", "t")


def test_count_limit():
    store = NoteStore()
    for index in range(MAX_NOTES):
        store.add(f"note {index}", "a", "t")
    with pytest.raises(ValueError):
        store.add("one too many", "a", "t")
