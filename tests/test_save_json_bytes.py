"""save_json writes the same bytes on every OS (no text-mode newline translation)."""
import json
from pathlib import Path

import _harness as H

RP = H.NEW

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "docs" / "data" / "official_history.json"


def test_save_json_bytes_match_the_writer_format(tmp_path):
    obj = {"a": [1, 2], "한글": "값", "nested": {"x": 0.5}}
    p = tmp_path / "o.json"
    RP.save_json(p, obj)
    raw = p.read_bytes()
    assert raw == json.dumps(obj, ensure_ascii=False, indent=1).encode("utf-8")
    assert b"\r" not in raw


def test_save_json_reproduces_the_committed_lock_byte_for_byte(tmp_path):
    committed = LOCK.read_bytes()
    p = tmp_path / "official_history.json"
    RP.save_json(p, json.loads(committed.decode("utf-8")))
    assert p.read_bytes() == committed


def test_save_json_does_not_use_text_mode(tmp_path, monkeypatch):
    """Guards the current implementation against Path.write_text (text mode translates newlines on
    Windows). Limit: a switch to open(..., "w") would not be caught on Linux CI."""
    def boom(*a, **k):
        raise AssertionError("save_json must not use Path.write_text")
    monkeypatch.setattr(Path, "write_text", boom)
    p = tmp_path / "o.json"
    RP.save_json(p, [{"k": 1}])
    assert p.read_bytes() == b'[\n {\n  "k": 1\n }\n]'
