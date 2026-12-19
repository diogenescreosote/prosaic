"""A schedule pinned to one file refuses any other.

A region redaction is a mask over particular bytes. ``source_sha256``
binds the schedule to the copy it was written for, so the same boxes are
never applied to a re-scan or a stamped copy. Synthetic text only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz  # pymupdf

PLEADING_DIR = Path(__file__).resolve().parent.parent
if str(PLEADING_DIR) not in sys.path:
    sys.path.insert(0, str(PLEADING_DIR))

import redact_pdf  # noqa: E402


def _pdf(path: Path, text: str) -> None:
    doc = fitz.open()
    doc.new_page().insert_text((72, 100), text)
    doc.save(str(path))


def _cfg(tmp_path: Path) -> Path:
    cfg = tmp_path / "cfg.json"
    cfg.write_text(json.dumps({
        "source_pdf": "in.pdf",
        "output_pdf": "out.pdf",
        "redactions": [{"type": "redact_region", "page": 1,
                        "rect": [0.05, 0.1, 0.6, 0.15], "label": "[X]"}],
    }))
    return cfg


def test_pin_then_build_then_refuse_other_bytes(tmp_path):
    _pdf(tmp_path / "in.pdf", "alpha bravo charlie")
    cfg = _cfg(tmp_path)

    assert redact_pdf.pin(cfg) == 0
    pinned = json.loads(cfg.read_text())
    assert pinned["source_sha256"] == redact_pdf.file_sha256(tmp_path / "in.pdf")
    assert pinned["source_name"] == "in.pdf"
    assert list(pinned)[:3] == ["source_pdf", "source_sha256", "source_name"]

    assert redact_pdf.run(cfg, force=True) == 0
    assert (tmp_path / "out.pdf").exists()

    (tmp_path / "out.pdf").unlink()
    _pdf(tmp_path / "in.pdf", "delta echo foxtrot golf")
    assert redact_pdf.run(cfg, force=True) == 1
    assert not (tmp_path / "out.pdf").exists()
