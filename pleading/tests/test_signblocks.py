"""Signature blocks are one macro with styles (ADR-0027).

The regression that motivated the taxonomy: a testamentary execution
clause recites its date ("...on this ___ day of ___, 20__...") and
the old \\signblock then printed a second "Dated:" line under it. The
whereof style owns the clause and the signature area as one block, so
the date appears exactly once. Also pinned here: the legacy macros
still build (deprecation warning, never a failure), and every signing
area carries DocuSeal field tags with roles numbered in document
order — the same order `sc docuseal send --to` assigns.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PLEADING_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLEADING_DIR))

pdftotext = shutil.which("pdftotext")
pytestmark = pytest.mark.skipif(pdftotext is None, reason="pdftotext not installed")

FRONT = """---
doctype: document
heading_numbers: false
paper_title: "Signature Test"
---

# Article I. Body

The signature areas follow.

{body}
"""


def build(tmp_path: Path, body: str,
          extra_meta: str = "") -> subprocess.CompletedProcess[str]:
    src = tmp_path / "doc.md"
    front = FRONT.format(body=body)
    if extra_meta:
        front = front.replace("---\n", f"---\n{extra_meta}\n", 1)
    src.write_text(front)
    return subprocess.run(
        [sys.executable, str(PLEADING_DIR / "md_pleading.py"),
         str(src), str(tmp_path / "doc.pdf")],
        capture_output=True, text=True, cwd=tmp_path,
    )


def text_of(tmp_path: Path) -> str:
    return subprocess.run(
        ["pdftotext", "-layout", str(tmp_path / "doc.pdf"), "-"],
        check=True, capture_output=True, text=True,
    ).stdout


def test_whereof_recites_the_date_exactly_once(tmp_path):
    proc = build(tmp_path,
                 "\\signblock{whereof}{ANDREW PETER CONE}{Testator}{Will}")
    assert proc.returncode == 0, proc.stderr
    text = text_of(tmp_path)
    flat = " ".join(text.split())
    assert ("IN WITNESS WHEREOF, I, ANDREW PETER CONE, sign this Will on "
            "this _____ day of") in flat
    assert ", at _________________________." in flat, "location stays blank"
    assert "Dated:" not in text, "the duplicate-date regression"
    assert "ANDREW PETER CONE" in text
    assert "Testator" in text


def test_whereof_defaults_the_instrument_word(tmp_path):
    build(tmp_path, "\\signblock{whereof}{JANE ROE}")
    assert "sign this instrument on" in " ".join(text_of(tmp_path).split())


def test_styles_map_to_their_blocks(tmp_path):
    proc = build(tmp_path, "\n\n".join([
        "\\signblock{dated}{JANE ROE}{Petitioner}",
        "\\signblock{decl}{JOHN SMITH}{Springfield, California}",
        "\\signblock{judge}{JUDGE OF THE SUPERIOR COURT}",
        "\\signblock{letter}{Jane Roe\\\\Roe & Associates}",
    ]))
    assert proc.returncode == 0, proc.stderr
    text = text_of(tmp_path)
    assert "Dated:" in text                                  # dated
    assert "Executed this" in text                           # decl
    assert "JUDGE OF THE SUPERIOR COURT" in text             # judge
    assert "Sincerely," in text                              # letter
    assert "deprecat" not in proc.stderr, "styled forms must not warn"


def test_legacy_macros_still_build_with_a_warning(tmp_path):
    proc = build(tmp_path, "\n\n".join([
        "\\signblock{JANE ROE}{Petitioner}",
        "\\declsignblock{JOHN SMITH}{Springfield, California}",
        "\\judgesignblock{JUDGE OF THE SUPERIOR COURT}",
    ]))
    assert proc.returncode == 0, "legacy forms must never fail a build"
    assert proc.stderr.count("WARNING") >= 3
    assert "\\signblock{decl}" in proc.stderr, "warning teaches the new form"
    text = text_of(tmp_path)
    assert "Dated:" in text and "Executed this" in text


def test_esign_tags_number_signers_in_document_order(tmp_path):
    """A will's shape: testator (whereof) then two witnesses. Roles
    must come out Signer 1..3 so `sc docuseal send --to` order maps."""
    proc = build(tmp_path,
                 "\\signblock{whereof}{JANE ROE}{Testator}{Will}\n\n"
                 "## Witness Attestation\n\nWe attest.\n\n"
                 "\\witnessattestation{First Witness\\\\Second Witness}",
                 extra_meta="esign: tags")
    assert proc.returncode == 0, proc.stderr
    # Raw (reading-order) extraction keeps each drawn tag string whole;
    # -layout would scatter column-positioned fragments.
    raw = subprocess.run(
        ["pdftotext", str(tmp_path / "doc.pdf"), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    flat = " ".join(raw.split())
    assert "{{Signature 1;role=Signer 1;type=signature;width=" in flat
    assert "{{Signature 2;role=Signer 2;type=signature;width=" in flat
    assert "{{Signature 3;role=Signer 3;type=signature;width=" in flat
    assert "{{Location 1;role=Signer 1;type=text;width=" in flat
    assert "{{Date 2;role=Signer 2;type=date;width=" in flat
    assert "{{Residence 3;role=Signer 3;type=text;width=" in flat


def test_tags_do_not_disturb_printed_lines(tmp_path):
    """The tags live in the text layer but the printed lines extract
    whole — the tag is its own extraction line, never interleaved."""
    build(tmp_path, "\\signblock{decl}{JANE ROE}{Springfield, California}")
    text = text_of(tmp_path)
    import datetime
    year = datetime.date.today().year
    assert (f"Executed this _____ day of _________________, {year}, "
            f"at Springfield, California.") in text


@pytest.mark.parametrize("pad", range(18, 30))
def test_headings_are_never_stranded_at_a_page_bottom(tmp_path, pad):
    """The 'Witness Attestation' incident: a heading whose content
    begins on the next page reads as a mistake. Sweep filler lengths
    so the heading lands near every page-bottom position; wherever it
    renders, at least some of its content shares the page."""
    filler = "\n\n".join(
        f"#. Paragraph {i} pads the page so the heading lands near the "
        f"bottom and keep-with-next has to act."
        for i in range(1, pad)
    )
    body = (filler + "\n\n## Witness Attestation\n\n"
            "On the date written above, the witnesses attest as follows, "
            "being present at the same time and signing below.\n\n"
            "\\witnessattestation{First Witness\\\\Second Witness}")
    proc = build(tmp_path, body)
    assert proc.returncode == 0, proc.stderr
    pages = [p for p in text_of(tmp_path).split("\f") if p.strip()]
    holding = [p for p in pages if "Witness Attestation" in p]
    assert holding, "heading missing entirely"
    page = holding[-1]
    after = page.split("Witness Attestation", 1)[1]
    assert "On the date written above" in after, (
        f"pad={pad}: heading stranded without its content"
    )


def test_dated_blank_is_a_date_field_with_no_preprinted_year(tmp_path):
    """The dated style takes the WHOLE date in one blank: the field is
    type=date (a real date entry, not freeform text) and no ", <year>"
    is pre-printed — a December build signed in January would lie."""
    proc = build(tmp_path, "\\signblock{dated}{Jane Roe}", extra_meta="esign: tags")
    assert proc.returncode == 0, proc.stderr
    raw = subprocess.run(
        ["pdftotext", str(tmp_path / "doc.pdf"), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    flat = " ".join(raw.split())
    assert "{{Date 1;role=Signer 1;type=date;width=" in flat
    dated = next(ln for ln in raw.splitlines() if ln.strip().startswith("Dated:"))
    assert ", 20" not in dated



def test_esign_false_suppresses_every_field_tag(tmp_path):
    """A wet-ink instrument (esign: false) carries no DocuSeal tags:
    UETA excludes Article 3, so a negotiable note is never e-signed."""
    proc = build(tmp_path, "\\sigrow{Jane Roe, Borrower}{Date}",
                 extra_meta="esign: false")
    assert proc.returncode == 0, proc.stderr
    raw = subprocess.run(
        ["pdftotext", str(tmp_path / "doc.pdf"), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert "{{" not in raw


def test_default_mode_writes_sidecar_and_keeps_text_layer_clean(tmp_path):
    """Without an esign: key, field geometry goes to <pdf>.fields.json
    and NOTHING enters the PDF text layer — embedded tags were
    invisible on paper but rode along on every copy-paste."""
    import json
    proc = build(tmp_path, "\\signblock{dated}{Jane Roe}")
    assert proc.returncode == 0, proc.stderr
    raw = subprocess.run(
        ["pdftotext", str(tmp_path / "doc.pdf"), "-"],
        check=True, capture_output=True, text=True,
    ).stdout
    assert "{{" not in raw
    sidecar = json.loads((tmp_path / "doc.pdf.fields.json").read_text())
    fields = {f["name"]: f for f in sidecar["fields"]}
    assert fields["Signature 1"]["type"] == "signature"
    assert fields["Signature 1"]["role"] == "Signer 1"
    assert fields["Date 1"]["type"] == "date"
    for f in sidecar["fields"]:
        assert 0 < f["x"] < sidecar["page_width"]
        assert 0 < f["y_top"] < sidecar["page_height"]
        assert f["w"] > 0 and f["h"] > 0 and f["page"] >= 1



def _build_final(tmp_path, body, extra_meta=""):
    """Like build() but with --final, for sign_date baking."""
    src = tmp_path / "doc.md"
    front = FRONT.format(body=body)
    if extra_meta:
        front = front.replace("---\n", f"---\n{extra_meta}\n", 1)
    src.write_text(front)
    return subprocess.run(
        [sys.executable, str(PLEADING_DIR / "md_pleading.py"),
         "--final", str(src), str(tmp_path / "doc.pdf")],
        capture_output=True, text=True, cwd=tmp_path,
    )


def test_sign_date_bakes_execution_date_on_final_only(tmp_path):
    """sign_date front matter bakes the signer's date as page content on
    --final (the Preview/eFile path: a typed date annotation is dropped by
    portal flattening, baked content is not). A draft build must stay
    blank so an unexecuted draft never looks signed."""
    body = "\\signblock{decl}{ANDREW CONE}{Berkeley, California}"
    meta = "sign_date: '2026-09-03'"

    draft = build(tmp_path, body, meta)
    assert draft.returncode == 0, draft.stderr
    assert "day of _________________" in text_of(tmp_path), "draft baked a date"

    final = _build_final(tmp_path, body, meta)
    assert final.returncode == 0, final.stderr
    baked = " ".join(text_of(tmp_path).split())
    assert "Executed this 3rd day of September, 2026, at Berkeley, California." in baked
    # the signature RULE stays blank -- only the date is baked
    assert "_______________" in text_of(tmp_path)


def test_sign_date_today_resolves(tmp_path):
    import datetime
    body = "\\signblock{dated}{ANDREW CONE}{Respondent}"
    final = _build_final(tmp_path, body, "sign_date: today")
    assert final.returncode == 0, final.stderr
    y = datetime.date.today().year
    assert f", {y}" in text_of(tmp_path)
    assert "Dated:" in text_of(tmp_path)


def test_sign_date_never_touches_judge_block(tmp_path):
    """The court dates its own signature; sign_date must not fill a judge
    block even on --final."""
    final = _build_final(tmp_path, "\\signblock{judge}{HON. MEGAN AMARAL}",
                         "sign_date: today")
    assert final.returncode == 0, final.stderr
    assert "Dated: _________________" in text_of(tmp_path)


def test_letter_signblock_carries_a_signature_field(tmp_path):
    """A \\signblock{letter} rule is a signing area: it lands in the
    sidecar like every other style, so a letter can go to DocuSeal."""
    import json
    proc = build(tmp_path, "\\signblock{letter}{Jane Roe}")
    assert proc.returncode == 0, proc.stderr
    sidecar = json.loads((tmp_path / "doc.pdf.fields.json").read_text())
    fields = {f["name"]: f for f in sidecar["fields"]}
    assert fields["Signature 1"]["type"] == "signature"
    assert fields["Signature 1"]["role"] == "Signer 1"


@pytest.mark.parametrize("filler", range(17, 27))
def test_judge_title_never_separates_from_the_name(tmp_path, filler):
    """The optional third argument prints under the judge's name and is
    part of the block: wherever the block falls on the grid, name and
    title share a page."""
    body = "\n\n".join([f"Filler paragraph {i}." for i in range(filler)]
                       + ["IT IS SO ORDERED.",
                          "\\signblock{judge}{HON. JANE ROE}"
                          "{Commissioner of the Superior Court}"])
    proc = build(tmp_path, body)
    assert proc.returncode == 0, proc.stderr
    pages = [p for p in text_of(tmp_path).split("\f") if "HON. JANE ROE" in p]
    assert len(pages) == 1
    assert "Commissioner of the Superior Court" in pages[0]
    assert "Dated: _________________" in pages[0]
