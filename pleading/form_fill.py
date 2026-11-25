#!/usr/bin/env python3
"""Descriptor-driven Judicial Council (and generic PDF) form filler.

The problem this solves: JC forms are fillable PDFs in theory, but in
practice how a filled field renders is a property of the viewer, not
of the file — appearance streams go stale, auto-size text vanishes,
multiline boxes clip, an inherited value on a group node makes
untouched siblings render garbage, and a page-level merge into a
packet drops the form dictionary altogether. What a clerk sees is
then a guess about the clerk's PDF reader.

The fix is to treat each form as *data* and never as a form: a YAML
descriptor in ``forms/registry/<form_id>.yaml`` records, for every
logical field, where it lives on the page, how it can fail, and what
to do about it (shrink, wrap, spill to a Judicial Council MC-025
attachment). This module is the engine that executes descriptors. See
docs/forms.md for the descriptor schema and the authoring workflow,
and each descriptor's ``agent_guide`` for form-specific usage.

The one technology (``technology: overlay``)
--------------------------------------------
Every field and checkbox is drawn directly on the page as ordinary
content — a ``map:`` names a widget on the blank only to borrow its
rectangle (and its multiline flag); a field with no widget carries a
hand-authored ``rect:`` — and the output is then FLATTENED: widget
appearances are baked into page content, every widget annotation and
the AcroForm dictionary are removed, viewer chrome (Print/Save/Clear
buttons, privacy banners) is stripped first so it is never baked in.
What is written is plain ink that renders identically everywhere and
survives packet assembly (ADR-0033, ADR-0037, ADR-0046). No field
value is ever written into the PDF's form layer, and a descriptor
declaring any other technology is refused at load.

``size_group:`` on fields keeps related boxes visually consistent:
every member renders at the smallest size any member needed to fit.

Fit strategies (``fit:``)
-------------------------
- ``none``  (default): warn if the text overflows the box.
- ``shrink``: reduce font size (down to ``min_font_size``) until the
  text fits the box width (and height, for multiline).
- ``wrap``: wrap to multiple lines within the box; combine as
  ``shrink_wrap``. A field whose widget is multiline wraps under
  ``shrink`` too.
- ``overflow_attachment``: if the text cannot fit even after
  shrink/wrap, put "See Attachment <N>." in the field and return the
  full text as an MC-025 attachment to append — the legally standard
  JC practice for overflow (Cal. Rules of Court 2.100 series).
- ``strict``: raise instead of producing an overflowing filing. A
  ``strict`` field's ``max_chars:`` and ``pattern:`` are errors too
  (elsewhere they are reported as warnings).

Fields and checkboxes marked ``sheet_only: true`` have no place on the
blank (an online form's question the reference PDF lacks): they are
validated and appear in the answer sheet, but nothing is drawn. A
descriptor with ``answer_sheet:`` writes ``<output stem>.answers.txt``
beside every fill, a plain-text Part / line / question / answer list
for transcribing into an online filing system (docs/forms.md).

CLI
---
    sc form fill <form_id> --data data.yaml -o out.pdf
    sc form info <form_id>
    sc form fields <blank.pdf>       # descriptor skeleton
    sc form list
"""

from __future__ import annotations

# Run by path under a bare python3, hop into the project environment
# before the third-party imports below fail (ADR-0050).
if __name__ == "__main__":
    import project_python
    project_python.ensure(__file__, "form")

import argparse
import hashlib
import json
import re
import os
import sys
import tempfile
from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Any, Optional

import yaml

try:
    from pypdf import PageObject, PdfReader, PdfWriter
    from pypdf.generic import ArrayObject, NameObject
except ImportError as exc:  # pragma: no cover
    raise SystemExit("form_fill requires 'pypdf' (pip install pypdf)") from exc

from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas as rl_canvas

import jc_common

PLEADING_DIR = Path(__file__).resolve().parent
REPO_ROOT = PLEADING_DIR.parent
# Local modules (ADR-0032): a gitignored local/ tree mirrors the repo
# layout and overlays it. Module repos (ADR-0034): commit-pinned
# checkouts (usually git submodules) under modules/<name>/, each
# mirroring the repo layout, scanned in alphabetical order. Discovery
# precedence, first hit wins: local/ → modules/<name>/ → built-in — so
# a deployment can patch a stock or module form without editing either
# repo.
# PROSAIC_LAYERS_ROOT points the overlay scan at another checkout's
# local/ and modules/ --- how a candidate engine is checked against a
# deployment's descriptors before it is merged (`sc form check`).
LAYERS_ROOT = Path(os.environ.get("PROSAIC_LAYERS_ROOT") or REPO_ROOT).resolve()
LOCAL_PLEADING_DIR = LAYERS_ROOT / "local" / "pleading"
MODULES_DIR = LAYERS_ROOT / "modules"


def _overlay_dirs(*sub: str) -> list[Path]:
    dirs = [LOCAL_PLEADING_DIR.joinpath(*sub)]
    if MODULES_DIR.is_dir():
        dirs += [m / "pleading" / Path(*sub) for m in sorted(MODULES_DIR.iterdir()) if m.is_dir()]
    dirs.append(PLEADING_DIR.joinpath(*sub))
    return [d for d in dirs if d.is_dir()]


def registry_dirs() -> list[Path]:
    return _overlay_dirs("forms", "registry")


def blanks_dirs() -> list[Path]:
    return _overlay_dirs("forms")


# Back-compat names (snapshot at import; internal code calls the
# functions so tests and long-lived processes see modules appear).
REGISTRY_DIRS = registry_dirs()
BLANKS_DIRS = blanks_dirs()
REGISTRY_DIR = PLEADING_DIR / "forms" / "registry"
BLANKS_DIR = PLEADING_DIR / "forms"

DEFAULT_FONT = "Helvetica"
# The fill font a deployment, matter or source may choose for overlay
# text (``form_fill_font:`` front matter, a descriptor's top-level
# ``font:``, ``sc form fill --font``). Only the PDF base-14 families:
# every viewer carries them, so nothing is embedded and the measured
# width is the rendered width. Checkbox marks stay Helvetica-Bold.
FILL_FONTS = {
    "helvetica": "Helvetica",
    "courier": "Courier",
    "times": "Times-Roman",
}
DEFAULT_FONT_SIZE = 9.0
# The floor a shrinking field stops at. It was 6 pt, and 6 pt filled
# forms kept coming back from the reader as unreadable: a long answer
# in a JC form's response box shrank to fine print nobody checks. 8 pt
# (a third larger) is the default; a descriptor's or a source's
# ``min_font_size:`` is the explicit choice to go smaller for one field.
DEFAULT_MIN_FONT_SIZE = 8.0
LEADING_RATIO = 1.15
# Courier text blocks start larger. Courier sets wide and light, so a
# box of it at 9 pt reads as fine print; a field drawn in Courier whose
# box holds BLOCK_MIN_LINES or more lines at the default size (a
# declaration body, a response box) starts at DEFAULT_FONT_SIZE +
# COURIER_BLOCK_BUMP unless the descriptor or source sets font_size.
# It still shrinks to fit like any field; one-line cells are unchanged.
COURIER_BLOCK_BUMP = 2.0
BLOCK_MIN_LINES = 3

# E-sign field taxonomy: the least common multiple of DocuSeal,
# DocuSign, and Dropbox Sign field types — every type here maps onto a
# native type on each platform (platforms lacking name/email render
# them as text). A descriptor tags a field with
# ``esign: {type: date, party: filer}``; parties are declared in
# descriptor-level ``esign_parties:`` (abstract role names — petitioner,
# attorney_for_petitioner, server — in signing order). See ADR-0033.
ESIGN_TYPES = {"signature", "initials", "date", "name", "email", "phone", "text", "checkbox"}

# Geometry-preview palette. Parties get colors by their position in
# ``esign_parties`` (party 1 red, 2 blue, 3 green, 4 orange).
PARTY_COLORS = [(0.80, 0.12, 0.12), (0.10, 0.30, 0.80), (0.10, 0.55, 0.20), (0.75, 0.45, 0.00)]
FIELD_BOX_COLOR = (0.25, 0.45, 0.85)
CHECKBOX_COLOR = (0.45, 0.30, 0.70)


# ---------------------------------------------------------------------------
# Descriptor loading
# ---------------------------------------------------------------------------


def list_forms() -> list[str]:
    return sorted({p.stem for d in registry_dirs() for p in d.glob("*.yaml")})


def _registry_path(form_id: str):
    for d in registry_dirs():
        candidate = d / f"{form_id}.yaml"
        if candidate.exists():
            return candidate
    return None


def load_descriptor(form_id: str) -> dict:
    path = _registry_path(form_id)
    if path is None:
        path = REGISTRY_DIR / f"{form_id}.yaml"
        raise FileNotFoundError(
            f"No descriptor for form '{form_id}' (expected {path}"
            f" or a local/ overlay). "
            f"Known forms: {', '.join(list_forms()) or '(none)'}"
        )
    desc = yaml.safe_load(path.read_text())
    for key in ("form", "blank", "fields"):
        if key not in desc:
            raise ValueError(f"{path}: descriptor missing required key '{key}'")
    _require_overlay(form_id, desc, path)
    return desc


def _require_overlay(form_id: str, desc: dict, path: Path) -> None:
    """Overlay is the only fill technology there is (ADR-0037, ADR-0046).

    How a form-layer fill renders is a property of the viewer, not of
    the file, so what a court receives is not knowable from here.
    Overlay draws every value as page content and flattens, which is
    why it also survives the page-level merges used to assemble a
    packet. A descriptor must say so explicitly: an absent key is
    refused too, so that no descriptor's behaviour rests on a default.
    """
    tech = str(desc.get("technology") or "").strip().lower()
    if tech == "overlay":
        return
    stated = f"technology: {tech}" if tech else "no technology key"
    raise ValueError(
        f"{path}: {stated} is not permitted for {form_id}. Judicial Council "
        "forms are filled by drawing text onto the page and flattening "
        "(technology: overlay, ADR-0037/ADR-0046); form-layer values are "
        "never written, because how they render is a property of the "
        "viewer rather than of the file. Write `technology: overlay` and "
        "check the geometry with `sc form preview`."
    )


def blank_path(desc: dict) -> Path:
    for d in blanks_dirs():
        candidate = d / desc["blank"]
        if candidate.exists():
            return candidate
    return BLANKS_DIR / desc["blank"]


# ---------------------------------------------------------------------------
# PDF introspection
# ---------------------------------------------------------------------------


def _qualified_name(annot_obj) -> str:
    """Reconstruct a widget's fully qualified field name via /Parent chain."""
    parts = []
    node = annot_obj
    seen = set()
    while node is not None and id(node) not in seen:
        seen.add(id(node))
        t = node.get("/T")
        if t:
            parts.append(str(t))
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
    return ".".join(reversed(parts))


def _inherited(obj, key, default=None):
    """Look up an (inheritable) key on a widget, walking /Parent chain."""
    node = obj
    seen: set[int] = set()
    while node is not None and id(node) not in seen:
        seen.add(id(node))
        if key in node:
            return node[key]
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
    return default


def iter_widgets(reader: PdfReader):
    """Yield (page_index, qualified_name, annot_object) for every widget."""
    for page_idx, page in enumerate(reader.pages):
        for ref in page.get("/Annots") or []:
            obj = ref.get_object()
            if obj.get("/Subtype") == "/Widget":
                yield page_idx, _qualified_name(obj), obj


def dump_fields(pdf_path: Path) -> list[dict]:
    """Introspect a blank form: one row per widget, for descriptor authoring."""
    reader = PdfReader(str(pdf_path))
    rows = []
    for page_idx, name, obj in iter_widgets(reader):
        rect = [round(float(v), 1) for v in (obj.get("/Rect") or [0, 0, 0, 0])]
        ftype = str(_inherited(obj, "/FT", "") or "")
        states: list[str] = []
        ap = obj.get("/AP")
        if ap and "/N" in ap.get_object():
            n = ap.get_object()["/N"]
            if hasattr(n, "keys"):
                states = [str(k) for k in n.keys()]
        flags = int(_inherited(obj, "/Ff", 0) or 0)
        rows.append(
            {
                "name": name,
                "page": page_idx + 1,
                "type": ftype,
                "rect": rect,
                "tooltip": str(obj.get("/TU") or ""),
                "states": states,
                "multiline": bool(flags & (1 << 12)),
            }
        )
    return rows


def skeleton_yaml(pdf_path: Path) -> str:
    """Emit a starter descriptor for a blank form (author then verifies)."""
    rows = dump_fields(pdf_path)
    lines = [
        f"form: {pdf_path.stem}",
        f'title: ""',
        "domain: ca/",
        'revision: ""',
        'source_url: ""',
        f"blank: {pdf_path.name}",
        "technology: overlay",
        "chrome_fields: []   # non-button chrome widgets to strip before the bake",
        "fields:",
    ]
    for r in rows:
        if r["type"] == "/Btn":
            continue
        safe = r["name"].split(".")[-1] or "field"
        lines += [
            f"  {safe}:",
            f'    map: "{r["name"]}"',
            f"    page: {r['page']}",
            f'    doc: "{r["tooltip"]}"' if r["tooltip"] else '    doc: ""',
        ]
        if r["multiline"]:
            lines.append("    fit: shrink_wrap")
    lines.append("checkboxes:")
    for r in rows:
        if r["type"] != "/Btn":
            continue
        on = [s for s in r["states"] if s != "/Off"]
        safe = r["name"].split(".")[-1] or "cb"
        lines += [
            f"  {safe}:",
            f'    map: "{r["name"]}"',
            f'    on_value: "{on[0] if on else "/1"}"',
            f'    doc: "{r["tooltip"]}"' if r["tooltip"] else '    doc: ""',
        ]
    lines.append('agent_guide: ""')
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Text fitting
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Inline bold: **...** in a value draws those words in the face's bold
# variant. Spans are normalized to per-word markers so wrapping, fitting
# and alignment can measure each word on its own.
# ---------------------------------------------------------------------------

BOLD_MARK = "**"
_BOLD_FACES = {
    "Helvetica": "Helvetica-Bold",
    "Courier": "Courier-Bold",
    "Times-Roman": "Times-Bold",
}


def _bold_of(font: str) -> str:
    return _BOLD_FACES.get(font, font)


def _normalize_bold(text: str) -> str:
    """Rewrite **bold spans** as per-word markers ("**a** **b**")."""
    if BOLD_MARK not in text:
        return text
    out_lines = []
    bold = False
    for line in text.split("\n"):
        words = []
        for word in line.split(" "):
            parts = word.split(BOLD_MARK)
            chunks = []
            for k, part in enumerate(parts):
                if k:
                    bold = not bold
                if part:
                    chunks.append((part, bold))
            if not chunks:
                continue
            # A word that mixes faces keeps its first chunk's face.
            body = "".join(c for c, _ in chunks)
            words.append(f"{BOLD_MARK}{body}{BOLD_MARK}" if chunks[0][1] else body)
        out_lines.append(" ".join(words))
    return "\n".join(out_lines)


def _is_bold_word(word: str) -> bool:
    return len(word) > 2 * len(BOLD_MARK) and word.startswith(BOLD_MARK) and word.endswith(BOLD_MARK)


def _text_width(text: str, font: str, size: float) -> float:
    if BOLD_MARK not in text:
        return stringWidth(text, font, size)
    words = text.split(" ")
    total = stringWidth(" ", font, size) * (len(words) - 1)
    for w in words:
        if _is_bold_word(w):
            total += stringWidth(w[len(BOLD_MARK) : -len(BOLD_MARK)], _bold_of(font), size)
        else:
            total += stringWidth(w, font, size)
    return total


def _draw_line(c, x: float, y: float, line: str, font: str, size: float) -> None:
    if BOLD_MARK not in line:
        c.drawString(x, y, line)
        return
    space = stringWidth(" ", font, size)
    for w in line.split(" "):
        if _is_bold_word(w):
            w = w[len(BOLD_MARK) : -len(BOLD_MARK)]
            face = _bold_of(font)
        else:
            face = font
        c.setFont(face, size)
        c.drawString(x, y, w)
        x += stringWidth(w, face, size) + space
    c.setFont(font, size)


def _wrap_to_width(text: str, font: str, size: float, width: float) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        words = para.split()
        if not words:
            lines.append("")
            continue
        cur = words[0]
        for w in words[1:]:
            if _text_width(f"{cur} {w}", font, size) <= width:
                cur = f"{cur} {w}"
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


ALIGNMENTS = ("left", "center", "right")
VALIGNMENTS = ("top", "middle", "bottom")
LAYOUTS = ("labeled", "line", "box")
TEXT_INSET = 2.0  # horizontal breathing room from a box edge, in points
LABEL_GAP = 10.5  # a label ends within this many points of the field's left edge
RULE_GAP = 5.0  # a signature rule lies within this many points below the field
RULE_LIFT = 2.0  # baseline sits this far above the rule

# The court box's address lines (STREET ADDRESS:, MAILING ADDRESS:, CITY
# AND ZIP CODE:, BRANCH NAME:) are typed values beside printed labels.
# Some blanks place the widget well right of a short label ("BRANCH
# NAME:" on a widget that starts under the longer labels above), past
# LABEL_GAP, so the classifier finds no label and a single line would
# center in a wide rect, far from its label. Fields bound to these
# auto values default to left; a descriptor's own ``align:`` wins.
AUTO_ALIGN = {
    "court_street_address": "left",
    "court_mailing_address": "left",
    "court_city_zip": "left",
    "court_branch": "left",
}


def field_align(spec: dict) -> Optional[str]:
    """The horizontal alignment a field draws with: its descriptor's
    ``align:``, else the default for its ``auto:`` binding, else None
    (placement by layout)."""
    if spec.get("align"):
        return str(spec["align"])
    return AUTO_ALIGN.get(str(spec.get("auto") or ""))


# ---------------------------------------------------------------------------
# Blank geometry: what the page prints around each field
# ---------------------------------------------------------------------------


@dataclass
class PageGeometry:
    """Printed text spans, horizontal rules and bordered cells of one page
    of a blank, in PDF user space (origin bottom-left)."""

    spans: list[tuple[float, float, float, float, str]]
    rules: list[tuple[float, float, float]]  # (x0, y, x1) horizontal
    vrules: list[tuple[float, float, float]]  # (x, y0, y1) vertical
    cells: list[tuple[float, float, float, float]]  # bordered rectangles


_GEOMETRY_CACHE: dict[tuple[str, int], PageGeometry] = {}


def page_geometry(blank: Path, page_idx: int) -> PageGeometry:
    key = (str(blank.resolve()), page_idx)
    if key in _GEOMETRY_CACHE:
        return _GEOMETRY_CACHE[key]
    import fitz  # pymupdf

    doc = fitz.open(str(blank))
    try:
        page = doc[page_idx]
        h = page.rect.height
        spans = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for s in line["spans"]:
                    if s["text"].strip():
                        bx0, by0, bx1, by1 = s["bbox"]
                        spans.append((bx0, h - by1, bx1, h - by0, s["text"]))
        rules: list[tuple[float, float, float]] = []
        vrules: list[tuple[float, float, float]] = []
        cells: list[tuple[float, float, float, float]] = []
        for d in page.get_drawings():
            for item in d["items"]:
                if item[0] == "l":
                    a, b = item[1], item[2]
                    if abs(a.y - b.y) < 0.6 and abs(a.x - b.x) > 20:
                        rules.append((min(a.x, b.x), h - a.y, max(a.x, b.x)))
                    elif abs(a.x - b.x) < 0.6 and abs(a.y - b.y) > 8:
                        vrules.append((a.x, h - max(a.y, b.y), h - min(a.y, b.y)))
                elif item[0] == "re":
                    r = item[1]
                    if r.height < 0.9 and r.width > 20:
                        rules.append((r.x0, h - (r.y0 + r.y1) / 2.0, r.x1))
                    elif r.width < 0.9 and r.height > 8:
                        vrules.append(((r.x0 + r.x1) / 2.0, h - r.y1, h - r.y0))
                    elif r.width > 20 and r.height > 8:
                        cells.append((r.x0, h - r.y1, r.x1, h - r.y0))
                        vrules.append((r.x0, h - r.y1, h - r.y0))
                        vrules.append((r.x1, h - r.y1, h - r.y0))
    finally:
        doc.close()
    geom = PageGeometry(spans=spans, rules=rules, vrules=vrules, cells=cells)
    _GEOMETRY_CACHE[key] = geom
    return geom


@dataclass
class Layout:
    kind: str  # labeled | line | box
    why: str
    rule: Optional[tuple[float, float, float]] = None  # for line
    area: Optional[tuple[float, float, float, float]] = None  # for box


def classify_layout(rect: list[float], geom: Optional[PageGeometry]) -> Optional[Layout]:
    """Decide, from what the blank prints around ``rect``, how a
    single-line value should sit in it.

    LABELED: a printed label ends on the same row just left of the
    field ("TELEPHONE NO.:", "TO (name):"). The value belongs beside its
    label — left, vertically centered. Checked first, because a
    labeled field may also sit on a rule.
    LINE: a horizontal rule spans the field just below it and no label
    precedes it — a signature or printed-name line. The value centers
    on the rule's span, its baseline just above the rule.
    BOX: the field lies inside a bordered cell whose only printed text
    is a label above it ("CASE NUMBER:") or nothing. The value centers
    in the cell's free area below the label.
    Anything else returns None and the caller centers in the rect.
    """
    if geom is None:
        return None
    x0, x1 = min(rect[0], rect[2]), max(rect[0], rect[2])
    y0, y1 = min(rect[1], rect[3]), max(rect[1], rect[3])
    mid = (y0 + y1) / 2.0
    labels = [
        s
        for s in geom.spans
        if s[1] < y1
        and s[3] > y0
        and s[2] <= x0 + 2.0
        and x0 - s[2] < LABEL_GAP
        and not any(s[2] - 0.5 < v[0] < x0 + 0.5 and v[1] <= mid <= v[2] for v in geom.vrules)
    ]
    if labels:
        label = max(labels, key=lambda s: s[2])
        return Layout("labeled", f"label {label[4].strip()!r} ends {x0 - label[2]:.1f}pt left")
    # A bordered cell is checked before a rule: a cell's bottom border
    # is also a horizontal rule under the widget, and a case number in
    # its box is not a name on a signature line.
    cells = [
        c
        for c in geom.cells
        if c[0] <= x0 + 1.0 and c[1] <= y0 + 1.0 and c[2] >= x1 - 1.0 and c[3] >= y1 - 1.0
    ]
    if cells:
        cell = min(cells, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
        inside = [
            s
            for s in geom.spans
            if s[0] >= cell[0] - 1
            and s[2] <= cell[2] + 1
            and s[1] >= cell[1] - 1
            and s[3] <= cell[3] + 1
        ]
        # A label whose bottom touches the widget's top is above it, not
        # beside it; only real vertical overlap disqualifies the cell.
        beside = [s for s in inside if min(s[3], y1) - max(s[1], y0) > 1.0]
        if not beside:
            above = [s for s in inside if s[1] >= y1 - 1.0]
            top = min((s[1] for s in above), default=cell[3])
            # A cell may carry more rows under the widget (a caption box
            # with hearing date/time/dept beneath the case number); the
            # free area stops where that text starts.
            below = [s for s in inside if s[3] <= y0 + 1.0]
            bottom = max((s[3] for s in below), default=cell[1])
            area = (cell[0], bottom, cell[2], top)
            why = f"cell {cell[0]:.0f},{cell[1]:.0f}-{cell[2]:.0f},{cell[3]:.0f}"
            why += f", label {above[0][4].strip()!r} above" if above else ", no label"
            return Layout("box", why, area=area)
    rules = [
        r
        for r in geom.rules
        if r[1] <= y0 + 1.0
        and y0 - r[1] < RULE_GAP
        and min(r[2], x1) - max(r[0], x0) > 0.6 * (x1 - x0)
    ]
    if rules:
        rule = max(rules, key=lambda r: r[2] - r[0])
        # A table draws one rule under a whole row and splits it into
        # columns with vertical rules; the field's line is only its own
        # column's stretch of that rule. A signature line has no
        # vertical rules crossing it, so it keeps its full length.
        left = [v[0] for v in geom.vrules if rule[0] < v[0] <= x0 + 2.0 and v[1] <= mid <= v[2]]
        right = [v[0] for v in geom.vrules if x1 - 2.0 <= v[0] < rule[2] and v[1] <= mid <= v[2]]
        if left or right:
            rule = (max(left, default=rule[0]), rule[1], min(right, default=rule[2]))
        # A parenthesized caption right under the rule — "(TYPE OR PRINT
        # NAME)", "(SIGNATURE OF DECLARANT)" — is the signature-line
        # convention, whatever is printed above. Otherwise a label
        # touching the field's top ("CASE NUMBER:") makes this a box
        # whose border is drawn with lines: center between label and rule.
        caption = [
            s
            for s in geom.spans
            if s[3] <= y0 + 1.0
            and y0 - s[3] < 3.5
            and s[4].strip().startswith("(")
            and min(s[2], x1) - max(s[0], x0) > 0
        ]
        above = [
            s
            for s in geom.spans
            if s[1] >= y1 - 1.0 and s[1] - y1 < 2.5 and min(s[2], x1) - max(s[0], x0) > 0
        ]
        if above and not caption:
            top = min(s[1] for s in above)
            area = (rule[0], rule[1], rule[2], top)
            return Layout(
                "box",
                f"rule {rule[0]:.0f}-{rule[2]:.0f} at y={rule[1]:.1f}, "
                f"label {above[0][4].strip()!r} above",
                area=area,
            )
        return Layout("line", f"rule {rule[0]:.0f}-{rule[2]:.0f} at y={rule[1]:.1f}", rule=rule)
    return None


def text_origins(
    lines: list[str],
    rect: list[float],
    size: float,
    font: str,
    align: Optional[str] = None,
    valign: Optional[str] = None,
    layout: Optional[Layout] = None,
    leading_ratio: Optional[float] = None,
) -> list[tuple[float, float]]:
    """Baseline origin (x, y) for each line of text drawn into ``rect``.

    A block of several lines (an address block, a wrapped answer)
    anchors at the top left, the way a typed block reads. A single line
    goes where the blank's geometry says (``layout``, from
    :func:`classify_layout`): beside its label, centered on its rule, or
    centered in its cell; with no geometry it centers in the rect.
    ``align`` (left, center, right) and ``valign`` (top, middle, bottom)
    pin exceptions per field and override the layout's placement.
    ``leading_ratio`` overrides the module default line spacing.
    """
    leading_ratio = leading_ratio if leading_ratio is not None else LEADING_RATIO
    x0, x1 = min(rect[0], rect[2]), max(rect[0], rect[2])
    y0, y1 = min(rect[1], rect[3]), max(rect[1], rect[3])
    multi = len(lines) > 1
    if not multi and layout is not None and not align and not valign:
        [line] = lines
        w = _text_width(line, font, size)
        if layout.kind == "labeled":
            return [(x0 + TEXT_INSET, (y0 + y1) / 2.0 - size * 0.36)]
        if layout.kind == "line" and layout.rule:
            rx0, ry, rx1 = layout.rule
            return [((rx0 + rx1) / 2.0 - w / 2.0, ry + RULE_LIFT)]
        if layout.kind == "box" and layout.area:
            ax0, ay0, ax1, ay1 = layout.area
            return [((ax0 + ax1) / 2.0 - w / 2.0, (ay0 + ay1) / 2.0 - size * 0.36)]
    align = (align or ("left" if multi else "center")).lower()
    valign = (valign or ("top" if multi else "middle")).lower()
    if align not in ALIGNMENTS:
        raise ValueError(f"align must be one of {ALIGNMENTS}, not {align!r}")
    if valign not in VALIGNMENTS:
        raise ValueError(f"valign must be one of {VALIGNMENTS}, not {valign!r}")

    # Baselines step down by one leading per line; ``first`` is the
    # first line's baseline. Cap height is taken as 0.72 em, so a line
    # is visually centered when its baseline sits 0.36 em below the
    # midline — the same convention a viewer uses for a widget's text.
    spread = (len(lines) - 1) * size * leading_ratio
    if valign == "top":
        first = y1 - size
    elif valign == "bottom":
        first = y0 + TEXT_INSET + spread
    else:
        first = (y0 + y1) / 2.0 - size * 0.36 + spread / 2.0

    origins = []
    for j, line in enumerate(lines):
        w = _text_width(line, font, size)
        if align == "left":
            x = x0 + TEXT_INSET
        elif align == "right":
            x = x1 - TEXT_INSET - w
        else:
            x = (x0 + x1) / 2.0 - w / 2.0
        origins.append((x, first - j * size * leading_ratio))
    return origins


def resolve_layout(rect: list[float], spec: dict, geom: Optional[PageGeometry]) -> Optional[Layout]:
    """The layout a field renders with: the descriptor's ``layout:``
    override, else the classifier's reading of the blank."""
    forced = spec.get("layout")
    detected = classify_layout(rect, geom)
    if not forced:
        return detected
    forced = str(forced).lower()
    if forced not in LAYOUTS:
        raise ValueError(f"layout must be one of {LAYOUTS}, not {forced!r}")
    if detected is not None and detected.kind == forced:
        return detected
    # Forced to a kind the geometry did not find: use what geometry can
    # supply for that kind, else the kind's placement against the rect.
    if forced == "line":
        x0, x1 = min(rect[0], rect[2]), max(rect[0], rect[2])
        return Layout("line", "forced by descriptor", rule=(x0, min(rect[1], rect[3]), x1))
    if forced == "box":
        return Layout("box", "forced by descriptor", area=tuple(rect))  # type: ignore[arg-type]
    return Layout("labeled", "forced by descriptor")


def resolve_fill_font(name: Optional[str]) -> str:
    """The PDF font name for a fill-font choice: a :data:`FILL_FONTS`
    key (any case) or one of their PDF names. ``None`` or empty gives
    :data:`DEFAULT_FONT`. Anything else raises --- a misspelled font
    must not quietly fall back and fit a filing to the wrong widths."""
    if not name:
        return DEFAULT_FONT
    key = str(name).strip()
    if key.lower() in FILL_FONTS:
        return FILL_FONTS[key.lower()]
    if key in FILL_FONTS.values():
        return key
    raise ValueError(f"fill font must be one of {sorted(FILL_FONTS)}, not {name!r}")


@dataclass
class FitResult:
    text: str
    font_size: float
    lines: list[str]
    fits: bool


def block_capacity(rect: list[float], size: float, leading_ratio: float = LEADING_RATIO) -> int:
    """How many lines of ``size`` the box holds, measured as fit_text does."""
    height = abs(rect[3] - rect[1]) - 2.0
    if height < size:
        return 0
    return 1 + int((height - size) // (size * leading_ratio))


def default_font_size(rect: list[float], spec: dict) -> float:
    """The starting size for a field with no explicit ``font_size``.

    DEFAULT_FONT_SIZE, except a Courier text block (a wrapping field
    whose box holds BLOCK_MIN_LINES or more lines at that size), which
    starts COURIER_BLOCK_BUMP larger.
    """
    strategy = str(spec.get("fit") or "none")
    wraps = "wrap" in strategy or strategy == "overflow_attachment" or spec.get("multiline")
    font = str(spec.get("font") or DEFAULT_FONT)
    leading = float(spec.get("leading_ratio") or LEADING_RATIO)
    if (font == "Courier" and wraps
            and block_capacity(rect, DEFAULT_FONT_SIZE, leading) >= BLOCK_MIN_LINES):
        return DEFAULT_FONT_SIZE + COURIER_BLOCK_BUMP
    return DEFAULT_FONT_SIZE


def fit_text(text: str, rect: list[float], spec: dict) -> FitResult:
    """Apply the field's fit strategy; report whether the text fits."""
    text = _normalize_bold(text)
    pad = 4.0
    width = abs(rect[2] - rect[0]) - pad
    height = abs(rect[3] - rect[1]) - 2.0
    strategy = str(spec.get("fit") or "none")
    font = str(spec.get("font") or DEFAULT_FONT)
    can_shrink = "shrink" in strategy or strategy == "overflow_attachment"
    can_wrap = "wrap" in strategy or strategy == "overflow_attachment" or spec.get("multiline")
    leading_ratio = float(spec.get("leading_ratio") or LEADING_RATIO)
    size = float(spec.get("font_size") or default_font_size(rect, spec))
    # overflow_attachment fields do NOT shrink below full size by
    # default: microscopic-but-technically-fitting text is worse for a
    # court filing than a clean "See Attachment N." + MC-025. Authors
    # can opt into shrinking with an explicit min_font_size.
    default_min = DEFAULT_FONT_SIZE if strategy == "overflow_attachment" else DEFAULT_MIN_FONT_SIZE
    min_size = float(spec.get("min_font_size") or default_min)
    # A box shorter than the floor (JC forms draw some one-line cells 7 pt
    # tall) is the form's own statement of how big its text can be; the
    # floor never forces text taller than the cell that holds it.
    if "min_font_size" not in spec:
        min_size = max(1.0, min(min_size, abs(rect[3] - rect[1])))

    while True:
        lines = _wrap_to_width(text, font, size, width) if can_wrap else text.split("\n")
        widest = max((_text_width(l, font, size) for l in lines), default=0.0)
        if len(lines) > 1:
            # We draw the lines ourselves (first baseline one size below
            # the top, then leading_ratio per line), so the extent is
            # exactly what the renderer will use; no viewer is involved.
            fits_h = size * (1 + (len(lines) - 1) * leading_ratio) <= height
        else:
            # Single line: viewers vertically center the text in the
            # widget, and JC forms routinely give one-line fields a rect
            # exactly one font-size tall (some forms' are 9 pt). Requiring
            # leading + padding there falsely flags every caption fill;
            # the text fits whenever the font fits the raw rect height.
            fits_h = size <= abs(rect[3] - rect[1])
        fits = widest <= width and fits_h
        if fits or not can_shrink or size <= min_size:
            return FitResult(text=text, font_size=size, lines=lines, fits=fits)
        size -= 0.5


# ---------------------------------------------------------------------------
# The fill engine
# ---------------------------------------------------------------------------


@dataclass
class FillResult:
    output_path: Path
    warnings: list[str] = dc_field(default_factory=list)
    overflows: list[dict] = dc_field(default_factory=list)  # {label, text, field}
    answer_sheet: Optional[Path] = None  # <stem>.answers.txt, when the descriptor has one


def resolve_values(
    desc: dict, meta: Optional[dict] = None, data: Optional[dict] = None
) -> tuple[dict, dict, list[str]]:
    """Compute logical-field → value from auto bindings, meta, and data.

    Precedence (low → high): field ``default`` → ``auto`` binding over
    ``meta`` → per-form block in meta (``forms: {<form_id>: {...}}``)
    → explicit ``data`` dict.
    """
    meta = meta or {}
    data = dict(data or {})
    form_block = (meta.get("forms") or {}).get(desc["form"]) or {}
    problems: list[str] = []

    texts: dict[str, str] = {}
    for name, spec in (desc.get("fields") or {}).items():
        val = spec.get("default", "")
        auto = spec.get("auto")
        if auto:
            fn = jc_common.AUTO_BINDINGS.get(auto)
            if fn is None:
                problems.append(f"field {name}: unknown auto binding '{auto}'")
            else:
                val = fn(meta) or val
        if name in form_block:
            val = form_block[name]
        explicit = name in form_block or name in data
        if name in data:
            val = data.pop(name)
        val = "" if val is None else str(val)
        # ``when: <meta key>``: the field exists only for filers who have
        # that key (a subpoena's issuer lines need a bar number; for a
        # self-represented party the clerk issues and they stay blank).
        # A value supplied anyway is dropped, never drawn.
        when = spec.get("when")
        if when and not str(meta.get(when) or "").strip():
            if explicit and val.strip():
                problems.append(f"field {name}: left blank because '{when}' is not set")
            val = ""
        if spec.get("required") and not val.strip():
            problems.append(f"required field '{name}' is empty")
        for problem in _value_problems(name, spec, val):
            if str(spec.get("fit") or "") == "strict":
                raise ValueError(f"{desc['form']}: {problem}")
            problems.append(problem)
        texts[name] = val

    checks: dict[str, bool] = {}
    explicit_checks: set[str] = set()
    for name, spec in (desc.get("checkboxes") or {}).items():
        val = spec.get("default", False)
        if name in form_block:
            val = form_block[name]
            explicit_checks.add(name)
        if name in data:
            val = data.pop(name)
            explicit_checks.add(name)
        checks[name] = bool(val)

    for leftover in data:
        problems.append(f"unknown field '{leftover}' (not in {desc['form']} descriptor)")

    # The `forms:` block is read by name lookup above, never consumed, so a
    # key that matches nothing in the descriptor was silently ignored --- it
    # filled no field and checked no box, and the build said nothing. Two
    # such typos rode into a signed filing before a human noticed a blank
    # box on the rendered page. A misspelled key is indistinguishable from
    # an unset one in the output, so it has to be caught here.
    known = set(desc.get("fields") or {}) | set(desc.get("checkboxes") or {})
    for leftover in form_block:
        if leftover not in known:
            problems.append(
                f"unknown key '{leftover}' in forms.{desc['form']} block "
                f"(not in {desc['form']} descriptor) --- it was IGNORED"
            )
    # A descriptor may declare `checkbox_groups:` to enforce a role-style
    # checkbox constraint (MC-030's Attorney/Plaintiff/Petitioner/
    # Defendant/Respondent/Other row is the motivating case). The
    # constraint only fires once a caller has actually started setting
    # boxes in the group --- an mc030 left entirely blank for the human
    # to hand-check at signing is the long-documented default and stays
    # valid; a source that sets ONE box in a group but not correctly
    # (zero, or more than one, or "Other" without its specify text) is
    # a real defect the build should catch before it becomes a signed
    # page with a wrong or missing box.
    for group in desc.get("checkbox_groups") or []:
        boxes = group.get("boxes") or []
        if group.get("require") == "exactly_one" and any(b in explicit_checks for b in boxes):
            checked = [b for b in boxes if checks.get(b)]
            if len(checked) != 1:
                raise ValueError(
                    f"{desc['form']}: checkbox group {boxes} requires "
                    f"exactly one checked box, got {len(checked)} "
                    f"({checked or 'none'})"
                )
        if group.get("require") == "at_most_one":
            checked = [b for b in boxes if checks.get(b)]
            if len(checked) > 1:
                raise ValueError(
                    f"{desc['form']}: checkbox group {boxes} allows at most "
                    f"one checked box, got {len(checked)} ({checked})"
                )
        for box, field in (group.get("text_required_when") or {}).items():
            if checks.get(box) and not texts.get(field, "").strip():
                raise ValueError(
                    f"{desc['form']}: checkbox '{box}' is checked but "
                    f"required field '{field}' is blank"
                )

    return texts, checks, explicit_checks, problems


def _value_problems(name: str, spec: dict, val: str) -> list[str]:
    """What is wrong with a non-empty value under the field's own
    limits: ``max_chars:`` (a hard limit of the system the form is filed
    in, cited by ``max_chars_source:``) and ``pattern:`` (a regular
    expression the whole value must match, explained by
    ``pattern_doc:``). The caller decides whether a problem is fatal."""
    out: list[str] = []
    if not val:
        return out
    limit = spec.get("max_chars")
    if limit is not None and len(val) > int(limit):
        src = spec.get("max_chars_source")
        out.append(
            f"field '{name}': {len(val)} characters exceeds the limit of "
            f"{int(limit)}" + (f" ({src})" if src else "")
        )
    pattern = spec.get("pattern")
    if pattern and not re.fullmatch(str(pattern), val):
        why = spec.get("pattern_doc") or f"must match {pattern}"
        out.append(f"field '{name}': {val!r} --- {why}")
    return out


def answer_sheet_path(output_path: Path) -> Path:
    """Where a fill's answer sheet goes: beside the PDF, same stem."""
    return output_path.with_name(output_path.stem + ".answers.txt")


def render_answer_sheet(desc: dict, texts: dict, checks: dict) -> str:
    """The plain-text answer sheet a descriptor's ``answer_sheet:``
    declares: one block per row, Part / line / question / answer, in
    the order of the system the form is really filed in.

    Each row names its answer by ``field:`` (a field, or a list of
    fields joined by ``join:``, default a space) or ``choice:`` (a map
    of checkbox -> label; the labels of the checked boxes, or ``none:``
    when none is). ``note:`` adds a line under the answer. A row naming
    a field or checkbox the descriptor lacks is a descriptor error."""
    sheet = desc.get("answer_sheet") or {}
    fields = desc.get("fields") or {}
    boxes = desc.get("checkboxes") or {}
    parts = sheet.get("parts") or {}
    lines: list[str] = []
    title = sheet.get("title") or f"{desc['form']} --- {desc.get('title', '')}"
    lines += [str(title), "=" * len(str(title))]
    if sheet.get("header"):
        lines += ["", str(sheet["header"]).strip()]
    lines += ["", f"Descriptor: {desc['form']} (form revision {desc.get('revision', '?')})"]
    current_part = object()
    for row in sheet.get("rows") or []:
        part = row.get("part")
        if part != current_part:
            current_part = part
            if part is not None:
                head = f"Part {part}" + (f". {parts[part]}" if part in parts else "")
            else:
                head = str(sheet.get("preamble_title") or "Before Part I")
            lines += ["", head, "-" * len(head)]
        if "field" in row:
            names = row["field"] if isinstance(row["field"], list) else [row["field"]]
            for n in names:
                if n not in fields:
                    raise ValueError(f"{desc['form']}: answer_sheet row names unknown field '{n}'")
            joined = str(row.get("join", " ")).join(
                texts.get(n, "").strip() for n in names if texts.get(n, "").strip()
            )
            answer = joined or str(row.get("blank", "(blank)"))
        elif "choice" in row:
            for n in row["choice"]:
                if n not in boxes:
                    raise ValueError(
                        f"{desc['form']}: answer_sheet row names unknown checkbox '{n}'"
                    )
            picked = [str(lbl) for n, lbl in row["choice"].items() if checks.get(n)]
            answer = ", ".join(picked) or str(row.get("none", "(not answered)"))
        else:
            raise ValueError(f"{desc['form']}: answer_sheet row {row!r} has no field or choice")
        question = str(row.get("question", "")).strip()
        if row.get("line") is not None:
            question = f"Line {row['line']}. {question}"
        lines.append(question)
        for ans_line in answer.splitlines() or [""]:
            lines.append(f"    {ans_line}")
        if row.get("note"):
            lines.append(f"    [{row['note']}]")
    if sheet.get("footer"):
        lines += ["", str(sheet["footer"]).strip()]
    return "\n".join(lines) + "\n"


def _strip_named_widgets(writer: PdfWriter, names: set[str]) -> None:
    """Remove chrome widgets (buttons, privacy banners) from all pages."""
    if not names:
        return
    for page in writer.pages:
        if "/Annots" in page:
            kept = ArrayObject()
            for annot in page["/Annots"]:
                obj = annot.get_object()
                if (
                    _qualified_name(obj).split(".")[-1] in names
                    or str(obj.get("/T") or "") in names
                ):
                    continue
                kept.append(annot)
            page[NameObject("/Annots")] = kept
    catalog = writer._root_object  # type: ignore[attr-defined]
    if "/AcroForm" in catalog:
        af = catalog["/AcroForm"].get_object()
        if "/Fields" in af:
            kept_fields = ArrayObject()
            for f in af["/Fields"]:
                obj = f.get_object()
                if str(obj.get("/T") or "") in names:
                    continue
                kept_fields.append(f)
            af[NameObject("/Fields")] = kept_fields


PUSHBUTTON_FLAG = 1 << 16  # PDF 32000-1 12.7.4.2.1: /Ff bit 17
MULTILINE_FLAG = 1 << 12  # PDF 32000-1 12.7.4.3: /Ff bit 13


# Chrome pushbuttons by name: the Judicial Council names its
# viewer-convenience buttons Print/Save/Reset (and the Warning privacy
# banner) across the corpus (MC-040, SUBP-010, ...). Everything
# else with the pushbutton flag is page FURNITURE dressed as a button:
# one request-for-order form draws its blue "Attachment 9." and sibling-form
# cross-reference labels as pushbutton widgets, and stripping those
# leaves sentences pointing at blank gaps ("as attached on form ____").
_CHROME_BUTTON_NAME = re.compile(r"^(print|save|reset|clear|submit|warning)\d*(\[\d+\])?$", re.I)
# Appearance fallback for oddly named chrome: the button's own /AP
# draws the tell-tale text.
_CHROME_BUTTON_AP = re.compile(
    rb"(Print|Save|Clear|Reset)\s*this\s*form|protection\s*and\s*privacy", re.I
)


def _is_chrome_pushbutton(obj) -> bool:
    name = str(_inherited(obj, "/T") or "")
    if _CHROME_BUTTON_NAME.match(name):
        return True
    try:
        ap = obj["/AP"]["/N"]
        data = ap.get_object().get_data()
        if _CHROME_BUTTON_AP.search(data):
            return True
    except Exception:
        pass
    return False


def _strip_pushbutton_widgets(writer: PdfWriter) -> None:
    """Remove CHROME pushbutton widgets (Print/Save/Clear/Warning) from
    all pages; keep every other pushbutton so the bake inks it into the
    page.

    Judicial Council blanks ship with viewer-convenience buttons whose
    /AP streams the overlay bake would otherwise ink permanently into a
    filing ("Print this form" / "Save this form" / "Clear this form"
    and the privacy banner) --- those are stripped, identified by the
    corpus-wide Print/Save/Reset/Warning naming with an appearance-text
    fallback. But NOT every pushbutton is chrome: one request-for-order form implements
    its blue "Attachment 9." and sibling-form cross-reference labels
    as pushbutton widgets, and an earlier strip-everything rule deleted
    them, leaving sentences that point at blank gaps. Label buttons are
    kept so the bake converts their appearance into ordinary page
    content (the interactivity dies in the bake either way).
    ``chrome_fields`` remains for non-button chrome.
    """
    doomed_names: set[str] = set()
    for page in writer.pages:
        if "/Annots" not in page:
            continue
        kept = ArrayObject()
        for annot in page["/Annots"]:
            obj = annot.get_object()
            ft = _inherited(obj, "/FT")
            ff = _inherited(obj, "/Ff")
            if str(ft) == "/Btn" and int(ff or 0) & PUSHBUTTON_FLAG and _is_chrome_pushbutton(obj):
                name = str(obj.get("/T") or "")
                if name:
                    doomed_names.add(name)
                continue
            kept.append(annot)
        page[NameObject("/Annots")] = kept
    if doomed_names:
        catalog = writer._root_object  # type: ignore[attr-defined]
        if "/AcroForm" in catalog:
            af = catalog["/AcroForm"].get_object()
            if "/Fields" in af:
                kept_fields = ArrayObject()
                for f in af["/Fields"]:
                    obj = f.get_object()
                    if str(obj.get("/T") or "") in doomed_names:
                        continue
                    kept_fields.append(f)
                af[NameObject("/Fields")] = kept_fields


def _bake_widgets(writer: PdfWriter) -> PdfWriter:
    """BAKE widget appearance streams into page content, then return a
    writer over the result. Must run before any widget is dropped.

    Judicial Council blanks carry ReadOnly widgets that draw *static
    label text* — an item's "Attachment 7." marker, and the blue form
    numbers printed inside a sentence that cross-references another
    form. Those are annotations, not page content, so deleting widgets
    deletes the labels. One request-for-order page alone has 62 widgets
    of which 4 are ReadOnly
    labels; an early version of overlay support dropped them and produced
    a form reading "Attachment ___" with an empty blue gap where the form
    number belongs. Baking first turns every appearance into ordinary
    content, so the labels survive and nothing interactive is left.
    """
    import io
    import fitz  # pymupdf, already a hard dependency

    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    doc = fitz.open(stream=buf.read(), filetype="pdf")
    doc.bake()  # widgets + annotations -> page content
    baked = io.BytesIO(doc.tobytes())
    doc.close()
    baked.seek(0)
    return PdfWriter(clone_from=PdfReader(baked))


def _strip_all_form_machinery(writer: PdfWriter) -> None:
    """Belt and braces after :func:`_bake_widgets`: drop any widget
    annotation and the AcroForm dictionary that survived the bake.
    Nothing interactive remains, so every viewer renders the same page
    content — the whole point of ``technology: overlay``."""
    for page in writer.pages:
        if "/Annots" in page:
            kept = ArrayObject()
            for annot in page["/Annots"]:
                if annot.get_object().get("/Subtype") == "/Widget":
                    continue
                kept.append(annot)
            page[NameObject("/Annots")] = kept
    catalog = writer._root_object  # type: ignore[attr-defined]
    if "/AcroForm" in catalog:
        del catalog[NameObject("/AcroForm")]


def parse_page_spec(spec: str, n_pages: int) -> list[int]:
    """``"2"``, ``"2-3"``, ``"1,3"`` -> zero-based page indices, in the
    order given, deduplicated. Raises on a page outside the form."""
    out: list[int] = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            a, _, b = part.partition("-")
            lo, hi = int(a), int(b)
        else:
            lo = hi = int(part)
        if lo < 1 or hi > n_pages or lo > hi:
            raise ValueError(f"--pages {spec!r}: page {lo}-{hi} outside a {n_pages}-page form")
        out.extend(range(lo - 1, hi))
    seen: set[int] = set()
    return [p for p in out if not (p in seen or seen.add(p))]


def fill(
    form_id: str,
    output_path: Path,
    meta: Optional[dict] = None,
    data: Optional[dict] = None,
    strict: bool = False,
    verbose: bool = False,
    pages: Optional[str] = None,
    font: Optional[str] = None,
    ink_only: bool = False,
    offset: tuple[float, float] = (0.0, 0.0),
) -> FillResult:
    """Fill a form per its descriptor. See module docstring. ``verbose``
    prints each single-line field's layout decision to stderr.

    ``ink_only`` writes only what the fill draws, on empty pages the
    size of the blank's and one per blank page, for printing onto
    preprinted stock; ``offset`` (points, right and up) shifts it to
    match a printer's feed. No e-sign sidecar is written, and MC-025
    overflow pages go to ``<name>.attachments.pdf`` for plain paper
    (specs/pleading/forms/README.md, promise 10).

    ``font`` chooses the overlay text font (:data:`FILL_FONTS`);
    without it the meta's ``form_fill_font``, then the descriptor's
    top-level ``font:``, then :data:`DEFAULT_FONT` decide. A field's own
    ``font:`` still wins for that field. Fitting measures with the font
    that will be drawn, so a wider face shrinks, wraps or overflows
    where the default would not.

    ``pages`` keeps only a subset of the filled form ("2", "2-3",
    "1,3"), renumbering the e-sign sidecar to match so the output still
    goes straight to ``sc docuseal send``. The case it exists for is a
    proof of service: page 2 of a subpoena is its own document once
    service has happened, and shipping the blank page 1 beside it would
    put an unissued-looking subpoena into circulation.

    With no ``pages``, a descriptor's ``filed_pages`` (same syntax)
    decides: a blank whose trailing pages are its own instructions
    ("this page need not be filed") emits only the pages that are
    filed, on every path --- standalone fill and cover sheet alike."""
    if any(offset) and not ink_only:
        raise ValueError("offset applies only to an ink-only fill")
    desc = load_descriptor(form_id)
    if pages is None:
        pages = desc.get("filed_pages")
    blank = blank_path(desc)
    if not blank.exists():
        raise FileNotFoundError(f"Blank form missing: {blank}")

    # Box-level front-matter defaults reach direct fills too; a meta
    # that came through md_pleading already carries them (idempotent).
    meta = {**jc_common.front_matter_defaults(), **(meta or {})}
    fill_font = resolve_fill_font(font or meta.get("form_fill_font") or desc.get("font"))
    texts, checks, explicit_checks, problems = resolve_values(desc, meta, data)
    result = FillResult(output_path=output_path, warnings=problems)
    if problems and strict:
        raise ValueError(f"{form_id}: " + "; ".join(problems))

    reader = PdfReader(str(blank))
    writer = PdfWriter(clone_from=reader)

    # Index the blank's widgets by qualified name (and bare leaf name as
    # a fallback), keeping only what a fill borrows from them: the
    # rectangle and the multiline flag. The widgets themselves are never
    # written to; they are baked and removed below.
    widget_geom: dict[str, tuple[int, list[float], bool]] = {}
    for page_idx, name, obj in iter_widgets(reader):
        rect = [float(v) for v in (obj.get("/Rect") or [0, 0, 0, 0])]
        multiline = bool(int(_inherited(obj, "/Ff", 0) or 0) & MULTILINE_FLAG)
        widget_geom.setdefault(name, (page_idx, rect, multiline))
        widget_geom.setdefault(name.split(".")[-1], (page_idx, rect, multiline))

    overlay_ops: dict[int, list[dict]] = {}
    pending_overlay: list[dict] = []

    fields = desc.get("fields") or {}
    style_overrides = (meta.get("form_style") or {}).get(form_id) or {}
    if style_overrides:
        merged = dict(fields)
        for fname, overrides in style_overrides.items():
            if fname not in merged:
                continue
            keep = {
                k: v
                for k, v in overrides.items()
                if k in ("font_size", "min_font_size", "leading_ratio")
            }
            merged[fname] = {**merged[fname], **keep}
        fields = merged
    if fill_font != DEFAULT_FONT:
        fields = {n: s if s.get("font") else {**s, "font": fill_font} for n, s in fields.items()}
    for name, spec in fields.items():
        value = texts.get(name, "")
        if not value or spec.get("sheet_only"):
            continue
        rect = spec.get("rect")
        page_no = int(spec.get("page", 1)) - 1
        if not rect and spec.get("map"):
            hit = widget_geom.get(spec["map"])
            if hit is not None:
                page_no, rect, multiline = hit
                if "multiline" not in spec:
                    # A multiline widget is a box meant to hold lines;
                    # fit_text wraps into it rather than shrinking a
                    # long value to the minimum size on one line.
                    spec = {**spec, "multiline": multiline}
        if not rect:
            result.warnings.append(
                f"{name}: overlay field needs a rect, or a map naming a "
                f"widget in {blank.name} — form revision drift?"
            )
            continue
        # Fitting is the point — a field with no explicit fit strategy
        # shrinks rather than warns.
        if not spec.get("fit"):
            spec = {**spec, "fit": "shrink"}
        layout = resolve_layout(rect, spec, page_geometry(blank, page_no))
        if verbose:
            print(
                f"  layout {name}: {layout.kind} ({layout.why})"
                if layout
                else f"  layout {name}: centered in rect (no label, rule or cell found)",
                file=sys.stderr,
            )
        pending_overlay.append(
            {
                "name": name,
                "value": value,
                "rect": rect,
                "page": page_no,
                "spec": spec,
                "layout": layout,
            }
        )

    # Fit the pending overlay text, then enforce size-group consistency:
    # every member of a ``size_group`` renders at the smallest size any
    # member needed, so a block of related boxes doesn't end up at three
    # different sizes (the consistency/fit compromise of ADR-0033).
    for op in pending_overlay:
        fitted = fit_text(op["value"], op["rect"], op["spec"])
        if not fitted.fits:
            op["value"], fitted = _handle_overflow(
                op["name"], op["spec"], op["value"], op["rect"], result
            )
        op["fit"] = fitted
    group_min: dict[str, float] = {}
    for op in pending_overlay:
        g = op["spec"].get("size_group")
        if g:
            group_min[g] = min(group_min.get(g, 1e9), op["fit"].font_size)
    for op in pending_overlay:
        g = op["spec"].get("size_group")
        if g and op["fit"].font_size > group_min[g]:
            locked = {**op["spec"], "font_size": group_min[g], "min_font_size": group_min[g]}
            op["fit"] = fit_text(op["value"], op["rect"], locked)
    for op in pending_overlay:
        overlay_ops.setdefault(op["page"], []).append(
            {"rect": op["rect"], "fit": op["fit"], "spec": op["spec"], "layout": op.get("layout")}
        )

    # Overflow-linked checkboxes: a field spec may declare
    # ``overflow_checkbox`` (checked iff the value spilled to an
    # attachment) and/or ``inline_checkbox`` (checked iff the value fit
    # on the form). Applied only when the field has a value and the
    # checkbox wasn't explicitly set by the caller.
    overflowed = {ov["field"] for ov in result.overflows}
    for fname, fspec in fields.items():
        if not texts.get(fname, ""):
            continue
        ocb = fspec.get("overflow_checkbox")
        icb = fspec.get("inline_checkbox")
        if ocb and ocb not in explicit_checks:
            checks[ocb] = fname in overflowed
        if icb and icb not in explicit_checks:
            checks[icb] = fname not in overflowed

    for name, spec in (desc.get("checkboxes") or {}).items():
        if not checks.get(name) or spec.get("sheet_only"):
            continue
        # Like text fields, a checkbox may carry a hand-authored
        # ``rect:`` — required when two widgets share one qualified name
        # (e.g. a radio pair), since a name lookup can only ever reach
        # the first.
        rect = spec.get("rect")
        page_idx = int(spec.get("page", 1)) - 1
        if not rect and spec.get("map"):
            hit = widget_geom.get(spec["map"])
            if hit is not None:
                page_idx, rect, _multiline = hit
        if not rect:
            result.warnings.append(
                f"checkbox {name}: needs a rect, or a map naming a "
                f"widget in {blank.name} — form revision drift?"
            )
            continue
        overlay_ops.setdefault(page_idx, []).append({"rect": rect, "mark": True})

    # Chrome widgets must go BEFORE the bake: LiveCycle-era buttons
    # carry no /AP stream and bake to nothing, but AEM-era blanks
    # (2020+) give Print/Save/Clear buttons and privacy banners real
    # appearance streams, which the bake would ink permanently into
    # the filing.
    _strip_named_widgets(writer, set(desc.get("chrome_fields") or []))
    _strip_pushbutton_widgets(writer)
    writer = _bake_widgets(writer)
    _strip_all_form_machinery(writer)

    # Merge overlays. ``whiteouts:`` (descriptor-level) paints white
    # rectangles first — the tool for static page junk that survives
    # widget removal, like the gray under-rectangles of stripped
    # privacy banners.
    # Ink-only output reproduces nothing of the printed form, so the
    # whiteouts that tidy the blank have nothing to cover.
    whiteouts: dict[int, list] = {}
    for w in [] if ink_only else desc.get("whiteouts") or []:
        whiteouts.setdefault(int(w.get("page", 1)) - 1, []).append(w["rect"])
    overlay_reader: Optional[PdfReader] = None
    if overlay_ops or whiteouts:
        import io

        buf = io.BytesIO()
        c = rl_canvas.Canvas(buf, pagesize=letter)
        max_page = max([*overlay_ops, *whiteouts])
        for i in range(max_page + 1):
            c.saveState()
            c.translate(*offset)
            for rect in whiteouts.get(i, []):
                c.setFillColorRGB(1, 1, 1)
                c.rect(
                    min(rect[0], rect[2]),
                    min(rect[1], rect[3]),
                    abs(rect[2] - rect[0]),
                    abs(rect[3] - rect[1]),
                    fill=1,
                    stroke=0,
                )
            c.setFillColorRGB(0, 0, 0)
            for op in overlay_ops.get(i, []):
                rect = op["rect"]
                if op.get("mark"):
                    # Checkbox: a bold X visually centered in the box.
                    w = abs(rect[2] - rect[0])
                    h = abs(rect[3] - rect[1])
                    size = max(6.0, min(w, h) * 0.85)
                    c.setFont("Helvetica-Bold", size)
                    cx = (rect[0] + rect[2]) / 2.0
                    cy = (rect[1] + rect[3]) / 2.0
                    c.drawCentredString(cx, cy - size * 0.36, "X")
                    continue
                fitted, spec = op["fit"], op["spec"]
                font = str(spec.get("font") or DEFAULT_FONT)
                c.setFont(font, fitted.font_size)
                color = spec.get("color")
                c.setFillColorRGB(*color) if color else c.setFillColorRGB(0, 0, 0)
                for line, (x, y) in zip(
                    fitted.lines,
                    text_origins(
                        fitted.lines,
                        rect,
                        fitted.font_size,
                        font,
                        field_align(spec),
                        spec.get("valign"),
                        op.get("layout"),
                        spec.get("leading_ratio"),
                    ),
                ):
                    _draw_line(c, x, y, line, font, fitted.font_size)
            c.restoreState()
            c.showPage()
        c.save()
        buf.seek(0)
        overlay_reader = PdfReader(buf)

    if ink_only:
        # One empty page per blank page, same boxes and rotation, so the
        # drawn values land where they would on the blank itself and a
        # stack of blanks in the tray lines up page for page.
        ink = PdfWriter()
        for i, src in enumerate(writer.pages):
            page = PageObject.create_blank_page(
                width=float(src.mediabox.width), height=float(src.mediabox.height)
            )
            page.mediabox = src.mediabox
            page.cropbox = src.cropbox
            if overlay_reader is not None and i in overlay_ops and i < len(overlay_reader.pages):
                page.merge_page(overlay_reader.pages[i])
            if src.rotation:
                page.rotate(src.rotation)
            ink.add_page(page)
        writer = ink
    elif overlay_reader is not None:
        for i, page in enumerate(writer.pages):
            if (i in overlay_ops or i in whiteouts) and i < len(overlay_reader.pages):
                page.merge_page(overlay_reader.pages[i])

    keep: Optional[list[int]] = None
    if pages:
        keep = parse_page_spec(pages, len(writer.pages))
        subset = PdfWriter()
        for idx in keep:
            subset.add_page(writer.pages[idx])
        writer = subset

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as fh:
        writer.write(fh)

    if ink_only:
        # Attachments are whole forms for plain paper; kept out of the
        # stack meant for blanks. The stock is wet-signed: no sidecar.
        attachments = output_path.with_name(output_path.stem + ".attachments.pdf")
        if result.overflows:
            _append_mc025_attachments(attachments, meta or {}, result, fill_font, standalone=True)
            result.warnings.append(
                f"overflow attachments written to {attachments.name} --- print on plain paper"
            )
        elif attachments.exists():
            attachments.unlink()
        stale = output_path.with_name(output_path.name + ".fields.json")
        if stale.exists():
            stale.unlink()
        return result

    # A descriptor that opts in gets a transcription sheet beside the PDF
    # (the full values, never "See Attachment N.").
    sheet = answer_sheet_path(output_path)
    if desc.get("answer_sheet"):
        sheet.write_text(render_answer_sheet(desc, texts, checks))
        result.answer_sheet = sheet

    # Materialize overflow attachments (MC-025), appended in order.
    if result.overflows:
        _append_mc025_attachments(output_path, meta or {}, result, fill_font)

    # E-sign geometry sidecar (<pdf>.fields.json), the same shape the
    # pleading build writes, so a standalone fill can go straight to
    # `sc docuseal send` with its signature and date fields placed by
    # the descriptor --- never by hand from text positions.
    write_esign_sidecar(form_id, output_path, meta, keep_pages=keep)
    return result


def write_esign_sidecar(
    form_id: str, output_path: Path, meta: dict | None = None, keep_pages: list[int] | None = None
) -> Path | None:
    """Write ``<pdf>.fields.json`` beside a filled form when its descriptor
    declares ``esign:`` fields; remove a stale one when it declares none.
    Returns the sidecar path when written.

    ``keep_pages`` (zero-based, in output order) mirrors a ``--pages``
    subset: fields on a dropped page go with it, and the survivors are
    renumbered to their new position, so the geometry still describes
    the PDF actually written."""
    fields = esign_fields(form_id, meta)
    if keep_pages is not None:
        renumber = {old: new + 1 for new, old in enumerate(keep_pages)}
        fields = [
            {**f, "page": renumber[f["page"] - 1]} for f in fields if (f["page"] - 1) in renumber
        ]
    path = output_path.with_name(output_path.name + ".fields.json")
    if not fields:
        if path.exists():
            path.unlink()
        return None
    path.write_text(
        json.dumps(
            {
                "page_width": letter[0],
                "page_height": letter[1],
                "origin": "top-left",
                "units": "pt",
                "source": "build",
                "form": form_id,
                "fields": fields,
            },
            indent=2,
        )
        + "\n"
    )
    return path


def _handle_overflow(
    name: str, spec: dict, value: str, rect: list[float], result: FillResult
) -> tuple[str, FitResult]:
    """Apply the overflow policy for text that cannot fit its box."""
    strategy = str(spec.get("fit") or "none")
    if strategy == "overflow_attachment":
        label = spec.get("attachment_label") or f"Attachment ({name})"
        result.overflows.append({"label": label, "text": value, "field": name})
        short = f"See {label}."
        return short, fit_text(short, rect, {**spec, "fit": "shrink"})
    if strategy == "strict":
        raise ValueError(f"field '{name}': text does not fit and fit=strict")
    result.warnings.append(
        f"field '{name}': text overflows its box "
        f"(fit={strategy or 'none'}) — verify rendering before filing"
    )
    return value, fit_text(value, rect, spec)


def _mc025_body_capacity(desc: dict) -> tuple[list[float], dict]:
    """Return (body widget rect, body field spec) from the MC-025 blank."""
    spec = (desc.get("fields") or {})["body"]
    target = spec.get("map", "")
    for _page, name, obj in iter_widgets(PdfReader(str(blank_path(desc)))):
        if name == target or name.split(".")[-1] == target:
            return [float(v) for v in obj["/Rect"]], spec
    raise ValueError("mc025 descriptor's body field not found in blank")


def _chunk_for_mc025(text: str, rect: list[float], spec: dict) -> list[str]:
    """Split overflow text into page-sized chunks that each FIT the
    MC-025 body box (measured, not guessed) — the form's own "Add pages
    as required" mechanism. Never lets text be silently clipped."""
    # Chunk at the size the field will actually RENDER (not the shrink
    # floor): pre-broken lines measured at a smaller size than the
    # render size re-wrap in the viewer into orphan fragments.
    size = float(spec.get("font_size") or default_font_size(rect, spec))
    font = str(spec.get("font") or DEFAULT_FONT)
    leading_ratio = float(spec.get("leading_ratio") or LEADING_RATIO)
    pad = 4.0
    width = abs(rect[2] - rect[0]) - pad
    height = abs(rect[3] - rect[1]) - 2.0
    per_page = max(1, int(height // (size * leading_ratio)))
    lines = _wrap_to_width(text, font, size, width)
    return ["\n".join(lines[i : i + per_page]) for i in range(0, len(lines), per_page)]


def _append_mc025_attachments(
    main_pdf: Path,
    meta: dict,
    result: FillResult,
    font: str = DEFAULT_FONT,
    standalone: bool = False,
) -> None:
    """Append filled MC-025 page(s) per overflow to the output PDF.

    Text longer than one attachment page spans several MC-025s with
    "page N of M" filled — never silent truncation (spec:
    specs/pleading/forms/mc025.md). The attachments use the parent
    fill's ``font``, and are chunked by measuring with it.
    ``standalone`` writes the attachments alone to ``main_pdf``."""
    import tempfile

    readers = [] if standalone else [PdfReader(str(main_pdf))]
    with tempfile.TemporaryDirectory() as td:
        for i, ov in enumerate(result.overflows):
            try:
                desc025 = load_descriptor("mc025")
                rect, body_spec = _mc025_body_capacity(desc025)
            except (FileNotFoundError, ValueError) as exc:
                result.warnings.append(
                    f"overflow '{ov['label']}': mc025 unavailable ({exc}); attachment NOT generated"
                )
                continue
            if not body_spec.get("font"):
                body_spec = {**body_spec, "font": font}
            chunks = _chunk_for_mc025(ov["text"], rect, body_spec)
            number = ov["label"].replace("Attachment", "").strip(" ()")
            for pageno, chunk in enumerate(chunks, 1):
                att = Path(td) / f"att{i}_{pageno}.pdf"
                data = {"attachment_number": number, "body": chunk}
                if len(chunks) > 1:
                    data["page_number"] = str(pageno)
                    data["page_total"] = str(len(chunks))
                fill("mc025", att, meta=meta, data=data, font=font)
                readers.append(PdfReader(str(att)))
        writer = PdfWriter()
        if not standalone:
            writer.clone_document_from_reader(readers.pop(0))
        for r in readers:
            for page in r.pages:
                writer.add_page(page)
        with open(main_pdf, "wb") as fh:
            writer.write(fh)


# ---------------------------------------------------------------------------
# E-sign field geometry (for the build's <pdf>.fields.json sidecar)
# ---------------------------------------------------------------------------


def esign_fields(form_id: str, meta: Optional[dict] = None) -> list[dict]:
    """Every ``esign:`` field on a form, as sidecar records the build can
    merge into ``<pdf>.fields.json`` and ``sc docuseal`` can place.

    Same rect resolution as a fill (explicit ``rect`` or ``map`` naming a
    widget), converted to the sidecar's top-left-origin points. The role
    is ``Signer <n>`` numbered by the field's party position in
    ``esign_parties`` -- the same "Signer N" vocabulary the pleading
    signblocks emit and the roster (``--to`` order) is read in, so a
    form's signature fields attach to the right submitter with no
    per-form wiring. A field whose party is not declared falls to
    ``Signer 1``. Page-relative coordinates: the caller offsets pages
    when the form is prepended as a cover sheet.
    """
    from reportlab.lib.pagesizes import letter as _letter

    page_h = _letter[1]
    desc = load_descriptor(form_id)
    blank = blank_path(desc)
    if not blank.exists():
        raise FileNotFoundError(f"Blank form missing: {blank}")
    reader = PdfReader(str(blank))
    widget_rects: dict[str, tuple[int, list[float]]] = {}
    for page_idx, name, obj in iter_widgets(reader):
        rect = [float(v) for v in (obj.get("/Rect") or [0, 0, 0, 0])]
        widget_rects.setdefault(name, (page_idx, rect))
        widget_rects.setdefault(name.split(".")[-1], (page_idx, rect))

    parties = [str(p) for p in (desc.get("esign_parties") or [])]
    out: list[dict] = []
    for name, spec in (desc.get("fields") or {}).items():
        es = spec.get("esign") or {}
        if not es:
            continue
        rect = spec.get("rect")
        page_no = int(spec.get("page", 1)) - 1
        if not rect and spec.get("map"):
            hit = widget_rects.get(spec["map"])
            if hit is not None:
                page_no, rect = hit
        if not rect:
            continue
        x0, y0, x1, y1 = rect
        x, w = min(x0, x1), abs(x1 - x0)
        top, h = max(y0, y1), abs(y1 - y0)
        # `when: <front-matter key>` makes the area conditional: an
        # attorney's confirmation line is emitted only when the filer
        # is counsel, so a self-represented filer is never asked to
        # sign where the form wants a lawyer.
        when = es.get("when")
        if when and not (meta or {}).get(str(when)):
            continue
        # `unless: <key>` is the converse: the area is dropped when the
        # key is set, in front matter or among this form's own values.
        # A mail proof-of-service declarant is never asked to sign when
        # the filer has said service was made some other way.
        unless = es.get("unless")
        if unless:
            form_vals = ((meta or {}).get("forms") or {}).get(form_id) or {}
            if (meta or {}).get(str(unless)) or form_vals.get(str(unless)):
                continue
        party = str(es.get("party") or "")
        role_n = parties.index(party) + 1 if party in parties else 1
        out.append(
            {
                "name": f"{name}",
                "role": f"Signer {role_n}",
                "type": str(es.get("type") or "text"),
                "page": page_no + 1,
                "x": round(x, 2),
                "y_top": round(page_h - top, 2),
                "w": round(w, 2),
                "h": round(h, 2),
            }
        )
    return out


# ---------------------------------------------------------------------------
# Geometry preview
# ---------------------------------------------------------------------------


def geometry_preview(form_id: str, output_path: Path) -> FillResult:
    """Render the blank with a translucent box over every place the
    descriptor can put ink — the visual sanity check that a form
    adapter's geometry is right, made BEFORE trusting a fill.

    Text fields draw in blue, checkboxes in purple, each labeled with
    its logical name. Fields carrying an ``esign:`` tag draw in their
    party's color (position in ``esign_parties`` → PARTY_COLORS) with
    the e-sign TYPE as the label, so name/date/signature areas reserved
    for each signer are distinguishable at a glance. A legend at the
    foot of page 1 keys the colors. The output is a review artifact,
    never a filing.
    """
    desc = load_descriptor(form_id)
    blank = blank_path(desc)
    if not blank.exists():
        raise FileNotFoundError(f"Blank form missing: {blank}")
    reader = PdfReader(str(blank))
    writer = PdfWriter(clone_from=reader)
    result = FillResult(output_path=output_path)

    widget_rects: dict[str, tuple[int, list[float]]] = {}
    for page_idx, name, obj in iter_widgets(reader):
        rect = [float(v) for v in (obj.get("/Rect") or [0, 0, 0, 0])]
        widget_rects.setdefault(name, (page_idx, rect))
        widget_rects.setdefault(name.split(".")[-1], (page_idx, rect))

    parties = [str(p) for p in (desc.get("esign_parties") or [])]

    boxes: dict[int, list[dict]] = {}

    def add(name: str, spec: dict, is_checkbox: bool) -> None:
        if spec.get("sheet_only"):
            return  # no place on the blank; answer sheet only
        rect = spec.get("rect")
        page_no = int(spec.get("page", 1)) - 1
        if not rect and spec.get("map"):
            hit = widget_rects.get(spec["map"])
            if hit is not None:
                page_no, rect = hit
        if not rect:
            result.warnings.append(f"{name}: no rect and no matching widget; not drawn")
            return
        es = spec.get("esign") or {}
        color = CHECKBOX_COLOR if is_checkbox else FIELD_BOX_COLOR
        # A descriptor key like `yes:` or `no:` parses as a YAML bool;
        # fill() coerces it, so the preview must too.
        label = str(name)
        if es:
            etype = str(es.get("type") or "text")
            if etype not in ESIGN_TYPES:
                result.warnings.append(
                    f"{name}: esign type '{etype}' outside taxonomy {sorted(ESIGN_TYPES)}"
                )
            party = str(es.get("party") or "")
            if party and party not in parties:
                result.warnings.append(
                    f"{name}: esign party '{party}' not declared in esign_parties {parties}"
                )
            if party in parties:
                color = PARTY_COLORS[parties.index(party) % len(PARTY_COLORS)]
            else:
                color = (0.4, 0.4, 0.4)
            label = etype.upper() + (f" · {party}" if party else "")
            if es.get("when"):
                label += f" · when {es['when']}"
            if es.get("unless"):
                label += f" · unless {es['unless']}"
        boxes.setdefault(page_no, []).append(
            {"rect": rect, "color": color, "label": label, "esign": bool(es)}
        )

    for name, spec in (desc.get("fields") or {}).items():
        add(name, spec, False)
    for name, spec in (desc.get("checkboxes") or {}).items():
        add(name, spec, True)

    import io

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=letter)
    for i in range(len(reader.pages)):
        for b in boxes.get(i, []):
            r, col = b["rect"], b["color"]
            x, y = min(r[0], r[2]), min(r[1], r[3])
            w, h = abs(r[2] - r[0]), abs(r[3] - r[1])
            c.saveState()
            c.setFillColorRGB(*col)
            c.setStrokeColorRGB(*col)
            c.setFillAlpha(0.18)
            c.setStrokeAlpha(0.9)
            c.setLineWidth(1.2 if b["esign"] else 0.5)
            c.rect(x, y, w, h, fill=1, stroke=1)
            c.setFillAlpha(1.0)
            c.setFont("Helvetica", 4.5)
            c.drawString(x + 1, y + h + 0.8, b["label"][:70])
            c.restoreState()
        if i == 0:
            c.saveState()
            c.setFillColorRGB(0, 0, 0)
            c.setFont("Helvetica-Bold", 7)
            c.drawString(
                36, 18, f"GEOMETRY PREVIEW — {desc['form']} — review artifact, not a filing"
            )
            c.setFont("Helvetica", 7)
            x0 = 36
            entries = [("text field", FIELD_BOX_COLOR), ("checkbox", CHECKBOX_COLOR)]
            entries += [
                (f"e-sign: {p}", PARTY_COLORS[j % len(PARTY_COLORS)]) for j, p in enumerate(parties)
            ]
            for lbl, col in entries:
                c.setFillColorRGB(*col)
                c.rect(x0, 8, 8, 6, fill=1, stroke=0)
                c.setFillColorRGB(0, 0, 0)
                c.drawString(x0 + 10, 8, lbl)
                x0 += 12 + stringWidth(lbl, "Helvetica", 7) + 10
            c.restoreState()
        c.showPage()
    c.save()
    buf.seek(0)
    over = PdfReader(buf)
    for i, page in enumerate(writer.pages):
        if i < len(over.pages):
            page.merge_page(over.pages[i])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "wb") as fh:
        writer.write(fh)
    return result


# ---------------------------------------------------------------------------
# Cover-sheet cache + prepend (generic versions of the per-form helpers)
# ---------------------------------------------------------------------------


def find_case_dir(input_md: Path) -> Path:
    for ancestor in input_md.parents:
        if ancestor.name == "src":
            return ancestor.parent
    return input_md.parent.parent


def _src_relative_dir(input_md: Path) -> Optional[Path]:
    """``input_md``'s directory, relative to its ancestor named ``src``.

    Returns ``Path(".")`` for a source sitting directly in ``src/``,
    and ``None`` when ``input_md`` has no ``src`` ancestor at all (a
    source outside the case's ``src/`` tree, e.g. a scratch file).
    """
    for ancestor in input_md.parents:
        if ancestor.name == "src":
            return input_md.parent.relative_to(ancestor)
    return None


def cover_sheet_cache_path(form_id: str, input_md: Path) -> Path:
    """Where ``ensure_cached`` reads/writes the filled cover sheet for
    ``input_md``.

    Keyed by the source's path relative to ``src/``, mirrored under
    ``assets/decl_cover_sheets/``, so two sources with the same bare
    filename in different subfolders of ``src/`` (e.g.
    ``src/packet_a/proposed_order.md`` and
    ``src/packet_b/proposed_order.md``) get distinct cache files
    instead of silently overwriting one another. A source directly in
    ``src/`` caches at the top of ``decl_cover_sheets/``; a source with
    no ``src`` ancestor falls back to the bare stem, as before.
    """
    case_dir = find_case_dir(input_md)
    base = case_dir / "assets" / "decl_cover_sheets"
    rel_dir = _src_relative_dir(input_md)
    cache_dir = base if rel_dir is None or rel_dir == Path(".") else base / rel_dir
    return cache_dir / f"{input_md.stem}.{form_id}.pdf"


def ensure_cached(form_id: str, meta: dict, input_md: Path) -> Path:
    """Return a cached filled form for a pleading source, refreshing if stale."""
    desc = load_descriptor(form_id)
    cache = cover_sheet_cache_path(form_id, input_md)
    blank = blank_path(desc)
    descriptor_file = _registry_path(form_id) or (REGISTRY_DIR / f"{form_id}.yaml")
    # Front-matter defaults (ADR-0035) feed the fill as surely as the
    # source does --- a matter-wide form_fill_font or filer address ---
    # so a newer matter.yaml or deployment config makes the cache stale.
    defaults_files = [
        p
        for p in (REPO_ROOT / "local" / "config.yaml", find_case_dir(input_md) / "matter.yaml")
        if p.exists()
    ]
    # The fill's own inputs are part of the key: one source builds a
    # public and a sealed variant whose form text differs (\redact in a
    # form field), and both share this cache path. Mtimes alone would
    # hand the second variant the first one's fill --- sealed text into
    # a public packet.
    key_file = cache.with_name(cache.name + ".fillkey")
    fill_key = hashlib.sha256(
        json.dumps({"form": form_id, "meta": meta}, sort_keys=True,
                   default=str).encode("utf-8")
    ).hexdigest()
    fresh = (
        cache.exists()
        and key_file.exists()
        and key_file.read_text(encoding="utf-8").strip() == fill_key
        and cache.stat().st_mtime >= input_md.stat().st_mtime
        and cache.stat().st_mtime >= blank.stat().st_mtime
        and cache.stat().st_mtime >= descriptor_file.stat().st_mtime
        # A placement fix in the engine changes what a fill draws, so an
        # older engine's cache is stale too.
        and cache.stat().st_mtime >= Path(__file__).stat().st_mtime
        and all(cache.stat().st_mtime >= p.stat().st_mtime for p in defaults_files)
    )
    if not fresh:
        res = fill(form_id, cache, meta=meta)
        for w in res.warnings:
            print(f"  [form {form_id}] {w}", file=sys.stderr)
        key_file.write_text(fill_key + "\n", encoding="utf-8")
    return cache


def prepend(main_pdf: Path, cover_pdf: Path) -> None:
    """Prepend ``cover_pdf`` to ``main_pdf`` in place (fields stay live)."""
    cover_reader = PdfReader(str(cover_pdf))
    main_reader = PdfReader(str(main_pdf))
    writer = PdfWriter()
    writer.clone_document_from_reader(cover_reader)
    for page in main_reader.pages:
        writer.add_page(page)
    with open(main_pdf, "wb") as fh:
        writer.write(fh)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Descriptor check: does every registered form still fill under this engine?
# ---------------------------------------------------------------------------


@dataclass
class CheckRow:
    form_id: str
    layer: str
    technology: str
    pages: int = 0
    warnings_empty: int = 0
    warnings_full: int = 0
    error: str = ""
    notes: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def _layer_of(path: Optional[Path]) -> str:
    if path is None:
        return "?"
    try:
        rel = path.resolve().relative_to(LAYERS_ROOT)
    except ValueError:
        return "built-in"
    parts = rel.parts
    if parts[:1] == ("local",):
        return "local"
    if parts[:1] == ("modules",) and len(parts) > 1:
        return f"modules/{parts[1]}"
    return "built-in"


def _sample_data(desc: dict) -> dict:
    """One value per logical field and every checkbox set: the fill that
    exercises every rect a descriptor names."""
    data: dict = {}
    for name, spec in (desc.get("fields") or {}).items():
        data[name] = str(spec.get("example") or spec.get("default") or f"{name} sample")
    # A checkbox_groups member can't just be set True indiscriminately
    # like an ordinary checkbox --- exactly one member of the group may
    # be checked at once, or the fill itself raises. Check the first
    # (still exercises its rect) and explicitly clear the rest.
    grouped: set[str] = set()
    for group in desc.get("checkbox_groups") or []:
        boxes = group.get("boxes") or []
        grouped.update(boxes)
        for i, box in enumerate(boxes):
            data[box] = i == 0
    for name in desc.get("checkboxes") or {}:
        if name not in grouped:
            data[name] = True
    return data


def check_forms(
    form_ids: Optional[list[str]] = None, keep_dir: Optional[Path] = None
) -> list[CheckRow]:
    """Fill every registered descriptor twice (auto bindings only, then
    every field populated), render its geometry preview, and report one
    row per form. An exception is a failure; descriptor warnings are
    counted, not fatal. This is the merge gate that keeps a deployment's
    module descriptors working across engine changes.
    """
    ids = form_ids or list_forms()
    out_dir = keep_dir or Path(tempfile.mkdtemp(prefix="form-check-"))
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[CheckRow] = []
    for fid in ids:
        path = _registry_path(fid)
        row = CheckRow(form_id=fid, layer=_layer_of(path), technology="?")
        try:
            desc = load_descriptor(fid)
            row.technology = str(desc.get("technology") or "?")
            odd = [
                k
                for sect in ("fields", "checkboxes")
                for k in (desc.get(sect) or {})
                if not isinstance(k, str)
            ]
            if odd:
                row.notes = (
                    f"{len(odd)} non-string key(s) {odd} --- quote them in "
                    "the descriptor (YAML reads yes/no/on/off as booleans)"
                )
            empty = fill(fid, out_dir / f"{fid}.empty.pdf", meta={}, data={})
            row.warnings_empty = len(empty.warnings)
            full = fill(fid, out_dir / f"{fid}.full.pdf", meta={}, data=_sample_data(desc))
            row.warnings_full = len(full.warnings)
            geometry_preview(fid, out_dir / f"{fid}.preview.pdf")
            row.pages = len(PdfReader(str(full.output_path)).pages)
        except Exception as exc:  # every failure is a row, never an abort
            row.error = f"{type(exc).__name__}: {exc}"
        rows.append(row)
    return rows


def format_check(rows: list[CheckRow]) -> str:
    head = f"{'form':<10} {'layer':<28} {'tech':<9} {'pages':>5} {'warn':>9}  status"
    lines = [head, "-" * len(head)]
    for r in rows:
        warn = f"{r.warnings_empty}/{r.warnings_full}"
        status = "ok" if r.ok else f"FAIL {r.error}"
        if r.ok and r.notes:
            status += f" ({r.notes})"
        lines.append(
            f"{r.form_id:<10} {r.layer:<28} {r.technology:<9} {r.pages:>5} {warn:>9}  {status}"
        )
    bad = [r for r in rows if not r.ok]
    lines.append(
        f"{len(rows)} forms, {len(rows) - len(bad)} ok, {len(bad)} failed"
        f" (warn = empty-fill/full-fill descriptor warnings; layers from {LAYERS_ROOT})"
    )
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("fill", help="fill a form from a YAML data file")
    sp.add_argument("form_id")
    sp.add_argument(
        "--verbose",
        action="store_true",
        help="print each field's layout decision (labeled / line / box) and why",
    )
    sp.add_argument("--data", help="YAML file of logical field values")
    sp.add_argument("--meta", help="YAML file of pleading front matter (caption autos)")
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument(
        "--pages",
        metavar="SPEC",
        help="keep only these pages of the filled form "
        '("2", "2-3", "1,3"); the e-sign sidecar is '
        "renumbered to match",
    )
    sp.add_argument(
        "--font",
        choices=sorted(FILL_FONTS),
        help="overlay text font (default: the meta's form_fill_font, else "
        "the descriptor's font, else helvetica)",
    )
    sp.add_argument(
        "--ink-only",
        action="store_true",
        help="write only the values, on empty pages sized like the blank's, "
        "for printing onto preprinted blank forms (print at 100%%, no "
        "fit-to-page); overflow attachments go to <name>.attachments.pdf",
    )
    sp.add_argument(
        "--offset",
        metavar="DX,DY",
        help="with --ink-only: shift every value DX points right and DY up "
        "(negative for left/down) to match a printer's feed; 72 pt = 1 inch; "
        "write --offset=-3,2 when DX is negative",
    )

    sp = sub.add_parser("info",help="show a form's agent guide + field schema")
    sp.add_argument("form_id")

    sp = sub.add_parser("fields", help="introspect a blank PDF; emit descriptor skeleton")
    sp.add_argument("pdf")

    sp = sub.add_parser(
        "preview",
        help="render the blank with colored boxes over every fillable/"
        "e-sign area — visual geometry check for a descriptor",
    )
    sp.add_argument("form_id")
    sp.add_argument("-o", "--output", required=True)

    sub.add_parser("list", help="list registered forms")

    sp = sub.add_parser(
        "check",
        help="fill every registered form (autos only, then every field), "
        "render its geometry preview, and report; exit 1 on any failure. "
        "PROSAIC_LAYERS_ROOT=<checkout> checks that checkout's local/ "
        "and modules/ descriptors under this engine",
    )
    sp.add_argument("form_ids", nargs="*", help="default: every registered form")
    sp.add_argument("--keep", metavar="DIR", help="keep the rendered PDFs here")
    sp.add_argument("--strict", action="store_true", help="also fail on descriptor warnings")

    args = p.parse_args()
    if args.cmd == "check":
        rows = check_forms(args.form_ids or None, Path(args.keep) if args.keep else None)
        print(format_check(rows))
        failed = [r for r in rows if not r.ok]
        if args.strict:
            failed += [r for r in rows if r.ok and (r.warnings_empty or r.warnings_full)]
        return 1 if failed else 0
    if args.cmd == "list":
        for f in list_forms():
            d = load_descriptor(f)
            print(
                f"{f:<10} {d.get('title', '')}  [{d.get('domain', '')} rev {d.get('revision', '?')}]"
            )
        return 0
    if args.cmd == "fields":
        print(skeleton_yaml(Path(args.pdf)))
        return 0
    if args.cmd == "preview":
        res = geometry_preview(args.form_id, Path(args.output))
        for w in res.warnings:
            print(f"warning: {w}", file=sys.stderr)
        print(f"wrote {res.output_path}")
        return 0
    if args.cmd == "info":
        d = load_descriptor(args.form_id)
        print(f"# {d['form']} — {d.get('title', '')}")
        print(f"# domain: {d.get('domain')}  revision: {d.get('revision')}  blank: {d['blank']}")
        if d.get("notice"):
            print()
            print("NOTICE: " + " ".join(str(d["notice"]).split()))
        if d.get("answer_sheet"):
            print("# a fill also writes <output stem>.answers.txt (Part / line / question / answer)")
        print()
        print(d.get("agent_guide", "").strip())
        print("\n## fields")
        for name, spec in (d.get("fields") or {}).items():
            bits = [spec.get("doc", "")]
            if spec.get("auto"):
                bits.append(f"auto={spec['auto']}")
            if spec.get("fit"):
                bits.append(f"fit={spec['fit']}")
            if spec.get("required"):
                bits.append("REQUIRED")
            if spec.get("max_chars") is not None:
                bits.append(f"max {spec['max_chars']} characters")
            if spec.get("pattern"):
                bits.append(f"pattern {spec['pattern']}")
            if spec.get("sheet_only"):
                bits.append("answer sheet only (not on the PDF)")
            print(f"  {name}: {'; '.join(b for b in bits if b)}")
        if d.get("checkboxes"):
            print("\n## checkboxes")
            for name, spec in d["checkboxes"].items():
                extra = "  [answer sheet only]" if spec.get("sheet_only") else ""
                print(f"  {name}: {spec.get('doc', '')}{extra}")
        return 0
    if args.cmd == "fill":
        data = yaml.safe_load(Path(args.data).read_text()) if args.data else {}
        meta = yaml.safe_load(Path(args.meta).read_text()) if args.meta else {}
        offset = (0.0, 0.0)
        if args.offset:
            if not args.ink_only:
                p.error("--offset applies only with --ink-only")
            try:
                dx, dy = (float(v) for v in args.offset.split(","))
            except ValueError:
                p.error(f"--offset wants DX,DY in points, got {args.offset!r}")
            offset = (dx, dy)
        res = fill(
            args.form_id,
            Path(args.output),
            meta=meta,
            data=data,
            verbose=bool(getattr(args, "verbose", False)),
            pages=getattr(args, "pages", None),
            font=getattr(args, "font", None),
            ink_only=args.ink_only,
            offset=offset,
        )
        for w in res.warnings:
            print(f"warning: {w}", file=sys.stderr)
        notice = load_descriptor(args.form_id).get("notice")
        if notice:
            print("note: " + " ".join(str(notice).split()), file=sys.stderr)
        print(f"wrote {res.output_path}")
        if res.answer_sheet:
            print(f"wrote {res.answer_sheet}")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
