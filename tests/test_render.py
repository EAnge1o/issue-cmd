from bot import render


def test_header_contains_actor_duration_and_run_link():
    text = render.header(True, "stats", "alice", 2.14, "https://example.test/run/1")
    assert "✅" in text
    assert "`/stats`" in text
    assert "`alice`" in text
    assert "2.1s" in text
    assert "https://example.test/run/1" in text


def test_header_failure_icon():
    assert "❌" in render.header(False, "deploy", "bob", 0.5, None)


def test_cell_escapes_markdown():
    assert render.cell("a|b\nc`d") == "a\\|b c'd"


def test_code_block_extends_fence():
    block = render.code_block("a ``` b", "text")
    assert block.startswith("````text")
    assert block.endswith("````")


def test_truncate():
    text = render.truncate("x" * 100, limit=50)
    assert len(text) < 100
    assert "截断" in text


def test_kv_table():
    table = render.kv_table([("a", "1"), ("b", "2")])
    assert "| a | 1 |" in table
    assert "| b | 2 |" in table
