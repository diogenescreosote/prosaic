"""IRS Form 1023-EZ (``f1023ez``): the first federal descriptor, and the
generic engine features it brought in --- ``sheet_only`` fields and
checkboxes, ``max_chars`` / ``pattern`` limits, ``at_most_one``
checkbox groups, the descriptor ``notice:``, and the opt-in
``answer_sheet:`` written beside a fill.

Every value here is fictional.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

PLEADING = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLEADING))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import form_fill  # noqa: E402
import probe  # noqa: E402

from pypdf import PdfReader  # noqa: E402

FORM = "f1023ez"

SAMPLE = {
    "org_name": "Example Charitable Corp",
    "care_of_name": "Robin Careof",
    "mailing_street": "100 Example Street, Suite 200",
    "mailing_city": "Exampleville",
    "mailing_state": "CA",
    "mailing_zip": "90000-1234",
    "ein": "00-0000000",
    "tax_year_end_month": "12",
    "contact_person": "Pat Sample, Secretary",
    "contact_phone": "(555) 555-0100",
    "officer_1_first": "Alex",
    "officer_1_last": "Example",
    "officer_1_title": "President and Director",
    "officer_1_street": "100 Example Street, Suite 200",
    "officer_1_city": "Exampleville",
    "officer_1_state": "CA",
    "officer_1_zip": "90000-1234",
    "officer_2_first": "Pat",
    "officer_2_last": "Sample",
    "officer_2_title": "Secretary, Chief Financial Officer and Director",
    "officer_2_street": "100 Example Street, Suite 200",
    "officer_2_city": "Exampleville",
    "officer_2_state": "CA",
    "officer_2_zip": "90000-1234",
    "website": "https://example.org",
    "email": "info@example.org",
    "formation_date": "01152026",
    "formation_state": "California",
    "activity_description": (
        "We further educational purposes by operating a free after-school "
        "homework club for children in Exampleville."
    ),
    "ntee_code": "B90",
    "signer_name": "Alex Example",
    "signer_title": "President",
    "eligibility_attested": True,
    "gross_receipts_projected_no": True,
    "gross_receipts_past_no": True,
    "total_assets_no": True,
    "entity_corporation": True,
    "organizing_document_attested": True,
    "purpose_clause_attested": True,
    "no_nonexempt_powers_attested": True,
    "dissolution_clause_attested": True,
    "purpose_educational": True,
    "prohibitions_attested": True,
    "legislation_no": True,
    "compensation_no": True,
    "payments_to_individuals_no": True,
    "foreign_activities_no": True,
    "insider_transactions_no": True,
    "unrelated_business_income_no": True,
    "gaming_no": True,
    "disaster_relief_no": True,
    "church_school_hospital_no": True,
    "public_charity_170b1Avi": True,
}


@pytest.fixture(scope="module")
def desc():
    return form_fill.load_descriptor(FORM)


def _row_names(row: dict) -> list[str]:
    if "field" in row:
        return row["field"] if isinstance(row["field"], list) else [row["field"]]
    return list(row.get("choice") or {})


def test_descriptor_loads_as_a_federal_reference_copy(desc):
    assert desc["domain"] == "us/irs"
    assert desc["technology"] == "overlay"
    assert desc["revision"] == "2014-06"
    assert desc["instructions_revision"] == "2025-01"
    assert "Pay.gov" in desc["title"]
    assert "Pay.gov" in desc["notice"]
    assert "FILED ONLY ELECTRONICALLY ON PAY.GOV" in " ".join(desc["agent_guide"].split())
    assert form_fill.blank_path(desc).exists()


def test_every_field_has_geometry_on_the_blank_or_is_sheet_only(desc):
    pages = PdfReader(str(form_fill.blank_path(desc))).pages
    for kind in ("fields", "checkboxes"):
        for name, spec in desc[kind].items():
            if spec.get("sheet_only"):
                assert "rect" not in spec and "map" not in spec, name
                continue
            rect, page = spec.get("rect"), int(spec.get("page", 1))
            assert rect and len(rect) == 4, f"{name}: no rect"
            assert 1 <= page <= len(pages), f"{name}: page {page}"
            box = pages[page - 1].mediabox
            assert 0 <= rect[0] < rect[2] <= float(box.width), name
            assert 0 <= rect[1] < rect[3] <= float(box.height), name


def test_every_field_and_checkbox_is_on_the_answer_sheet(desc):
    rows = desc["answer_sheet"]["rows"]
    named = [n for row in rows for n in _row_names(row)]
    known = set(desc["fields"]) | set(desc["checkboxes"])
    assert set(named) <= known, sorted(set(named) - known)
    assert known <= set(named), sorted(known - set(named))
    assert len(named) == len(set(named)), "a name appears on two answer-sheet rows"


def test_activity_description_limit_is_250_strict_and_cited(desc):
    spec = desc["fields"]["activity_description"]
    assert spec["max_chars"] == 250
    assert spec["fit"] == "strict"
    assert "Part III, Line 1" in spec["max_chars_source"]
    assert "Rev. January 2025" in spec["max_chars_source"]


def test_activity_description_over_250_characters_fails_the_fill(tmp_path):
    form_fill.fill(FORM, tmp_path / "ok.pdf", data={"activity_description": "x" * 250})
    with pytest.raises(ValueError, match=r"251 characters exceeds the limit of 250"):
        form_fill.fill(FORM, tmp_path / "long.pdf", data={"activity_description": "x" * 251})


def test_sample_fill_renders_without_overflow_and_writes_the_answer_sheet(tmp_path):
    out = tmp_path / "f1023ez.pdf"
    res = form_fill.fill(FORM, out, data=dict(SAMPLE))
    assert res.warnings == [], res.warnings
    assert not res.overflows
    assert len(PdfReader(str(out)).pages) == 3
    assert probe.has_no_form_layer(out)
    text = probe.all_text(out)
    for value in (
        "Example Charitable Corp",
        "00-0000000",
        "01152026",
        "B90",
        "Secretary, Chief Financial Officer and Director",
    ):
        assert value in text, value
    # Sheet-only answers have no place on the 2014 PDF and are not drawn.
    assert "homework club" not in text
    assert "Robin Careof" not in text
    assert "Pat Sample, Secretary" in text  # contact person, line 4 --- drawn

    sheet = form_fill.answer_sheet_path(out)
    assert res.answer_sheet == sheet and sheet.name == "f1023ez.answers.txt"
    body = sheet.read_text()
    assert "PAY.GOV" in body.splitlines()[0]
    assert "Line 1a. Full name of organization\n    Example Charitable Corp" in body
    assert "Line 1b. Care of name\n    Robin Careof" in body
    assert SAMPLE["activity_description"] in body
    assert (
        "Line 5. Attempting to influence legislation. Do you or will you attempt to influence legislation?\n    No"
        in body
    )
    assert "Line 3. Exempt purposes (check all that apply)\n    Educational" in body
    assert (
        "Line 2a. Public charity: meets the section 170(b)(1)(A)(vi) public support test (509(a)(1))\n    Checked"
        in body
    )
    assert "Penalties-of-perjury declaration\n    Not checked" in body
    assert "Part IV. Foundation Classification" in body
    # Pay.gov numbering, not the 2014 PDF's: line 1 of Part III is the
    # activity description, the NTEE code is line 2.
    assert "Line 1. Briefly describe your mission" in body
    assert "Line 2. National Taxonomy of Exempt Entities (NTEE) code\n    B90" in body


def test_format_limits_are_reported(tmp_path):
    res = form_fill.fill(
        FORM,
        tmp_path / "x.pdf",
        data={
            "ein": "000000000",
            "tax_year_end_month": "13",
            "formation_date": "2026-01-15",
            "ntee_code": "b9",
        },
    )
    joined = "\n".join(res.warnings)
    for name in ("ein", "tax_year_end_month", "formation_date", "ntee_code"):
        assert f"field '{name}'" in joined, name


def test_yes_and_no_together_fail(tmp_path):
    with pytest.raises(ValueError, match="exactly one"):
        form_fill.fill(
            FORM, tmp_path / "x.pdf", data={"legislation_yes": True, "legislation_no": True}
        )


def test_part_v_allows_none_or_one_but_not_both(tmp_path):
    form_fill.fill(
        FORM,
        tmp_path / "none.pdf",
        data={"reinstatement_section4": False, "reinstatement_section7": False},
    )
    form_fill.fill(FORM, tmp_path / "one.pdf", data={"reinstatement_section7": True})
    with pytest.raises(ValueError, match="at most one"):
        form_fill.fill(
            FORM,
            tmp_path / "both.pdf",
            data={"reinstatement_section4": True, "reinstatement_section7": True},
        )


def test_info_shows_the_pay_gov_notice(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["form_fill.py", "info", FORM])
    assert form_fill.main() == 0
    out = capsys.readouterr().out
    assert "NOTICE: Form 1023-EZ can only be filed electronically on Pay.gov" in out
    assert "answers.txt" in out and "GOVERNS" in out
    assert "activity_description:" in out and "max 250 characters" in out
    assert "answer sheet only" in out


def test_a_descriptor_without_answer_sheet_writes_none(tmp_path):
    out = tmp_path / "mc025.pdf"
    res = form_fill.fill("mc025", out, data={})
    assert res.answer_sheet is None
    assert not form_fill.answer_sheet_path(out).exists()


def test_answer_sheet_rejects_a_row_naming_an_unknown_field(desc):
    broken = {
        **desc,
        "answer_sheet": {"rows": [{"part": "I", "line": "1a", "question": "q", "field": "nope"}]},
    }
    with pytest.raises(ValueError, match="unknown field 'nope'"):
        form_fill.render_answer_sheet(broken, {}, {})
