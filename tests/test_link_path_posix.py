"""The download link checked by `lock_manifest --verify-link` must use URL slashes on every OS.

On Windows `str(Path("docs/data/official_history.json"))` is `docs\\data\\official_history.json`,
so the link failed the raw-link format check (`bad_url`) before any request was made
(owner PC, 2026-12-10).  Linux Actions output was never affected."""
from __future__ import annotations

import sys
from pathlib import Path, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _harness as H  # noqa: E402

sys.path.insert(0, str(H.ROOT / "tools"))
import lock_manifest as LM  # noqa: E402

COMMIT = "c0ffee" + "0" * 34
REPO = "owner/pds-lite-quant"


def test_verify_link_url_uses_forward_slashes_even_with_a_windows_path(tmp_path, monkeypatch, capsys):
    lock = tmp_path / "l.json"
    lock.write_bytes(b'[{"signal_month": "2026-11"}]')
    monkeypatch.setattr(LM, "LOCK", PureWindowsPath("docs/data/official_history.json"))
    monkeypatch.setenv("DATA_COMMIT", COMMIT)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.delenv("PDS_RAW_BASE", raising=False)
    seen, real_verify = [], LM.verify_link

    def fake_verify(url, expected, **kw):
        seen.append(url)
        return real_verify(url, expected, getter=lambda u, t: lock.read_bytes())
    monkeypatch.setattr(LM, "verify_link", fake_verify)
    assert LM.main(["--lock", str(lock), "--summary", "--due", "true", "--verify-link"]) == 0
    assert seen == [f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/docs/data/official_history.json"]
    assert "✅ 내려받기 링크 확인: match" in capsys.readouterr().out
