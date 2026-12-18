# Judicial Council form filling

A shocking fraction of litigation is
filling out Judicial Council (JC) forms. prosaic treats each form
as **data**: a YAML descriptor that records where every field lives,
how it breaks, and what to do about it. One engine
(`pleading/form_fill.py`) executes all descriptors; adding a form
means writing YAML, not Python.

```bash
sc form list                 # registered forms
sc form info subp010         # a form's agent guide + field schema
sc form fill mc030 --meta caption.yaml --data values.yaml -o out.pdf
sc form fill mc030 ... --font courier   # draw the values in Courier
sc form fill subp010 ... --ink-only -o ink.pdf   # values only, to print onto preprinted blanks
sc form fields blank.pdf     # introspect a new blank → descriptor skeleton
sc form preview mc040 -o preview.pdf   # geometry check: colored boxes over every fillable/e-sign area
sc form check                # fill + preview every registered form; exit 1 on any failure
PROSAIC_LAYERS_ROOT=/path/to/deployment sc form check   # same, against that deployment's local/ and modules/ descriptors
```

## Why "just fill the PDF" doesn't work

JC forms are fillable PDFs in theory. In practice, how a value written
into a PDF's form layer renders is a property of the viewer, not of the
file: appearance streams go stale, auto-size text vanishes, multiline
boxes clip their last line, an inherited value on a group node makes
untouched siblings render garbage, XFA-aware viewers show the blank
template, and a page-level merge into a packet drops the form
dictionary altogether. A filing that looked right on the author's
screen reaches the clerk saying something else.

So prosaic never writes a form value (ADR-0037, ADR-0046). Every field
is **drawn** as ordinary page content at its rectangle — a `map:` names
a widget on the blank only to borrow its geometry — and the output is
**flattened**: widget appearances are baked into the page, every widget
annotation and the form dictionary are removed, viewer chrome is
stripped first so it is never baked in. What is filed is ink that
renders identically everywhere. The remaining failure modes, and the
engine's countermeasures:

| Failure mode | What you see | Countermeasure |
|---|---|---|
| Text longer than the box | Silent clipping — words simply vanish | `fit:` strategies — `shrink`, `wrap`, `shrink_wrap`, and `overflow_attachment` (below); a multiline widget wraps under `shrink` |
| Text floating in its box | A phone number far from "TELEPHONE NO.:"; a name flush left above its signature line; a case number tucked in a corner | The blank's own labels, rules and cells decide: beside the label, centered on the rule, centered in the cell; blocks anchor top-left; `layout:`/`align:`/`valign:` pin exceptions |
| Field names lie | `Dismissal_Type_cb3` is actually "with prejudice" | Descriptors document the *verified* meaning; names are treated as opaque IDs |
| Caption repeats per page as separate fields | Page 3's caption silently blank | Descriptor maps every occurrence; each binds the same `auto:` value |
| No widget where the value goes | Signature-line names, hand-drawn boxes | A hand-authored `rect:` on the field |
| Two widgets share one name | A radio pair; only the first is ever found by name | A hand-authored `rect:` on the checkbox |
| Interactive chrome on filing copies | "Clear this form" buttons, privacy banners | Pushbuttons are recognized and stripped; other chrome is listed in `chrome_fields:`; `whiteouts:` paint over static junk |
| Silent form revisions by the JC | Field names change; everything above, silently | `test_descriptor_matches_blank` fails loudly; descriptors record the verified `revision` |
| Geometry that is simply wrong | The right value drawn in the wrong box | `sc form preview` — look before trusting any fill |

## Inline bold

A value may mark words to draw in the face's bold variant with
`**double asterisks**`, as in the pleading dialect: `"Hearing requested
**December 18, 2026, in place of the September 9 request.**"`. Spans
may cross words and wrapped lines; fitting, wrapping and alignment
measure the bold words in the bold face. Nothing else of Markdown is
interpreted in form values.

## Overflow: the legally correct escape hatch

When text can't fit even after shrinking, truncating it would change
the meaning of a court filing. The correct practice is the JC's own:
put **"See Attachment N."** in the field and attach an **MC-025**
(Attachment to Judicial Council Form) carrying the full text. Fields
marked `fit: overflow_attachment` do this automatically — the engine
fills MC-025(s) with the overflow and appends them to the output. You
still proofread the result like anything else you file.

## Using forms from a pleading source

Three patterns, all driven by the source file's YAML front matter:

**Cover sheet** — prepend a filled form to a rendered pleading:

```yaml
cover_sheet: mc030      # any registered form
```

**Explicit field values** — the `forms:` block overrides any
auto-derived value, using the descriptor's logical field names:

```yaml
forms:
  subp010:
    records_description: >
      The records demanded, at whatever length; overflow goes to
      Attachment 3 automatically.
    method_mail_to_officer: true
```

**Companion notices** — some forms are one-per-*person*, not
one-per-filing. A records subpoena that reaches an identifiable
individual's records is invalid unless that person is separately
served with a Notice to Consumer or Employee (SUBP-025) and a copy of
the subpoena (Code Civ. Proc. §§ 1985.3, 1985.6). List the recipients
and the build emits one filled, individually addressed SUBP-025 per
entry *beside* the document's PDF — never merged into it, because each
goes to a different person:

```yaml
cover_sheet: subp010
forms:
  subp025:                      # shared by every notice
    requesting_party: "JANE ROE, Respondent"
    production_date: "September 15, 2026"    # must match the subpoena
    witness: "Custodian of Records, Example Bank, N.A., 500 Market Street, …"
consumer_notices:
  - consumer: "JOHN SMITH"
  - consumer: "MARY MAJOR"
    slug: mary_major            # optional; default is slugified consumer
    witness: "Custodian of Records, Example Employer, Inc., …"
```

Outputs land next to the source's own PDF as
`<stem>.subp025.<slug>.pdf` — here `Subpoena to Example
Bank.subp025.john_smith.pdf` and `….subp025.mary_major.pdf`. Each
entry may override any SUBP-025 field or checkbox for that recipient.
A missing `consumer`, an unknown field name, or two recipients whose
slugs collide fails the build rather than shipping a packet with a
notice missing. The full schema is in
`pleading/pleading_markdown_spec.md`; the service clocks are in
`sc form info subp025`.

Everything else — attorney block, court block, parties, case number —
derives from the same caption front matter every pleading already has
(`filer_name`, `court_county`, `petitioner`, …) via `auto:` bindings
(see `pleading/jc_common.py`).

**For AI agents:** `sc form info <id>` prints the descriptor's
`agent_guide` — when to use the form, what each field means, which
checkbox combinations make sense, and what must stay blank (dates,
signatures, role checkboxes are *always* left for the human). Read it
before filling a form you haven't used.

## Descriptor schema

```yaml
form: subp010                # id = registry filename
title: Deposition Subpoena for Production of Business Records
domain: ca/civil             # ca/general, ca/civil, …
revision: "2020-01"          # the JC revision this map was VERIFIED against
source_url: https://courts.ca.gov/documents/subp010.pdf
blank: subp010.pdf           # under pleading/forms/
technology: overlay          # required, and the only value (ADR-0046)
filed_pages: "1-2"           # optional: pages a fill emits by default, when
                             # the blank ends in instructions that are not
                             # filed (RA-010's page 3); --pages overrides
chrome_fields: [Save, Print, ResetForm]   # non-button chrome to strip
                                          # before the bake (optional)
font: helvetica              # optional fill-font default for this form:
                             # helvetica | courier | times (see "Fill font")

# Abstract signer roles, in signing order; fields reference them via
# esign: {type: ..., party: ...}
esign_parties: [filer, server]

fields:
  case_number:
    map: "SUBP-010[0].Page1[0].CaseNumber[0]"  # the blank's widget, for geometry
    page: 1
    doc: "Case number"
    auto: case_number        # caption binding (jc_common.AUTO_BINDINGS)
  facts_in_support:
    map: "..."
    doc: "Item 9 — facts supporting the requested orders"
    fit: overflow_attachment
    attachment_label: Attachment 9
    overflow_checkbox: attachment_9      # checked iff the value spilled
    inline_checkbox: facts_listed_below  # checked iff it fit on-form
  phone:
    map: "..."
    layout: labeled          # normally detected from the blank (labeled |
                             # line | box); pin it when the geometry is
                             # ambiguous. align:/valign: override outright.
  signature_line_name:
    page: 2
    rect: [72, 640, 540, 700]   # no widget: PDF points, [x0, y0, x1, y1]
    fit: shrink_wrap
    font_size: 9
    min_font_size: 6
    valign: bottom
  name_column:
    map: "..."
    align: center            # every line centered under a printed column
                             # heading (RA-020's Name / Role in Case)
    valign: top
    size_group: grid         # level with its sibling column
    # font: Helvetica-Bold   # a field may pin its own face; wins over all
  date:
    map: "..."
    doc: "LEAVE BLANK — hand-dated at signature"
    default: ""
  issuer_title:
    map: "..."
    auto: filer_role
    when: filer_bar_number   # drawn only when this front-matter key is set

checkboxes:
  method_mail_to_officer:
    map: "...Method1_cb[0]"
    on_value: "/1"           # verified widget "on" state
    doc: "Item 1a — mail copies to the deposition officer"

agent_guide: |
  Free text for humans and AI agents: when to use this form, field
  semantics, what stays blank, front-matter examples.
```

Value precedence, low → high: field `default` → `auto` binding over
the front matter → `forms.<id>.<field>` block → explicit `--data` /
API data dict. Unknown keys in data are *reported*, not ignored.

## `technology: overlay` — the only kind of fill (ADR-0033, ADR-0046)

The engine never sets a form value. Each `map:` names its widget only
to borrow the widget's **rectangle** (and its multiline flag); the
value is drawn as ordinary page content (checkboxes get a centered
bold X), and the output is flattened — no form dictionary, no widget
annotations, identical rendering everywhere. Fields with no widget
(signature lines) carry a hand-authored `rect:`. A descriptor must say
`technology: overlay`; any other value, or none, is refused at load.

Sizing balances fit against consistency: a field with no explicit
`fit:` defaults to `shrink`, and fields sharing a `size_group:` all
render at the smallest size any member needed, so a block of related
boxes never shows three different type sizes. Shrinking stops at
**8 pt** by default: text that still does not fit there is drawn at
8 pt and warned about ("overflows its box"), because fine print that
technically fits is worse on a court form than an overflow a human
sees. A descriptor's `min_font_size:`, or a source's
`form_style: {<form>: {<field>: {min_font_size: 6}}}`, is the explicit
decision to go smaller for that one field; `overflow_attachment`
fields never shrink below full size unless given one. Because the engine draws
the lines itself, the height a block needs is exact — first baseline
one em below the top, then 1.15 em per line — and nothing is left to a
viewer's layout.

Placement: the engine reads what the blank prints around each field
and places a single-line value accordingly — beside its label
(`labeled`: left, vertically centered), centered on its signature rule
(`line`; in a table, only the stretch of the row rule between the
column's vertical rules), or centered in the free area of its bordered cell (`box`,
under a "CASE NUMBER:"-style label); with none of those it centers in
the widget's rectangle. A block of lines (an address, a wrapped answer)
anchors at the top left. `layout: labeled | line | box`, `align: left |
center | right` and `valign: top | middle | bottom` on a field pin the
exceptions; `sc form fill <id> ... --verbose` prints every decision and
the geometry behind it, so decide overrides by looking at a fill.
`align:` applies to every line of a block, so a multiline column under
a printed heading takes `align: center` and each entry centers under
the heading; the sibling column shares a `size_group` and `valign: top`
so entries stay on one baseline row across columns.
The court box's address lines (fields bound to `auto:
court_street_address`, `court_mailing_address`, `court_city_zip` or
`court_branch`) default to `align: left`, so a value sits right after
its printed label even where the widget starts well past a short label
("BRANCH NAME:"); a descriptor's own `align:` still wins. The
`court_mailing_address` binding fills blank when the mailing address
only repeats the street address (compared ignoring case, punctuation
and spacing), so the box carries the address once.

**Fill font.** Values draw in Helvetica, the face the forms print in,
unless something chooses otherwise: the front-matter key
`form_fill_font: helvetica | courier | times` (set it under
`front_matter_defaults:` in `matter.yaml` for a whole matter, or in
`local/config.yaml` for a deployment), a descriptor's top-level
`font:`, or `sc form fill --font`. Precedence, low to high: descriptor
`font:` → `form_fill_font` → `--font`; a field's own `font:` wins for
that field. These are PDF base-14 faces, so nothing is embedded.
Overflow MC-025 attachments follow the same font, and checkbox marks
stay a bold Helvetica X. Fitting measures the chosen face, and Courier
is wider: after switching, look at every form again for values that now
shrink, wrap, or spill to an attachment.

Fields may carry an e-sign tag — `esign: {type: date, party: filer}` —
marking areas reserved for signing rather than machine fill. The type
taxonomy (`signature`, `initials`, `date`, `name`, `email`, `phone`,
`text`, `checkbox`) is the least common multiple of DocuSeal, DocuSign,
and Dropbox Sign field types, so a descriptor's e-sign map can drive
`sc docuseal` (or any platform) without translation loss. Parties are
abstract roles declared in `esign_parties:`, in signing order. An area
that only some filers sign takes `when: <front-matter key>`
(`esign: {type: signature, party: attorney, when: filer_bar_number}`)
and is left out of the sidecar when that key is empty. The converse,
`unless: <key>`, drops the area when the key is set, either in front matter
or among the form's own values: MC-040's mail proof-of-service declarant
fields carry `unless: pos_service_note`, so a notice served electronically
never asks anyone to sign the mail declaration.

## Forms filed online: the answer sheet

Some forms are not filed as paper at all. IRS Form 1023-EZ is filed
only on Pay.gov; the PDF the IRS publishes is a June 2014 reference
copy, while the online form follows the January 2025 instructions and
numbers its lines differently. A descriptor for such a form declares
what the online system asks and opts into an **answer sheet**:

```bash
sc form fill f1023ez --data answers.yaml -o out/f1023ez.pdf
# writes out/f1023ez.pdf (reference copy) and out/f1023ez.answers.txt
```

The answer sheet is plain text, one block per question --- Part, line,
question, answer --- in the online form's order and numbering, with
the full values (never "See Attachment N."). It is what a human
transcribes, and it governs: the PDF draws a value only where the
reference page asks the same question. Any descriptor can opt in;
these keys are generic:

```yaml
notice: >                     # printed by `sc form info` and after every fill
  Filed only on Pay.gov; this PDF is a reference copy.
fields:
  activity_description:
    sheet_only: true          # no place on the blank: validated, on the
                              # answer sheet, never drawn (checkboxes too)
    fit: strict               # with strict, the limits below are errors
    max_chars: 250            # a hard limit of the filing system...
    max_chars_source: "Instructions ..., Part III, Line 1"   # ...and its cite
  ein:
    pattern: '\d{2}-\d{7}'    # whole value must match; a warning unless strict
    pattern_doc: "NN-NNNNNNN"
checkbox_groups:
  - boxes: [reinstatement_section4, reinstatement_section7]
    require: at_most_one      # beside exactly_one: none or one
answer_sheet:
  title: "..."
  header: "..."               # printed at the top
  parts: {I: Identification of Applicant, ...}   # section headings
  rows:                       # in the online form's order
    - {part: I, line: 1a, question: "Full name of organization", field: org_name}
    - {part: I, line: 1c, question: "...", field: [street, city], join: ", "}
    - {part: III, line: 5, question: "...", choice: {lobby_yes: "Yes", lobby_no: "No"}}
    - {part: II, line: 2, question: "...", choice: {attested: "Checked"}, none: "Not checked"}
```

A row naming a field or checkbox the descriptor lacks fails the fill.



Some offices want the values typed onto the clerk's own printed
stock --- an issued subpoena with the seal already on it, say --- rather
than a full page printed from the PDF. `sc form fill <id> ... --ink-only
-o ink.pdf` writes exactly what the ordinary fill draws (values and
checkbox X's) and nothing else, at the same coordinates, on empty pages
the size of the blank's. There is one page per blank page, in the
blank's order, so a stack of blanks in the tray lines up page for page;
`--pages` and `filed_pages` subset it just as they subset a normal fill.

- **Print at actual size.** 100%, never "fit to page" or "shrink
  oversized pages": scaling moves every value.
- **Calibrate once per printer.** Print the ink-only page on plain
  paper, lay it over a blank and hold both to a light. If the text sits
  off its boxes by a constant amount, measure it and refill with
  `--offset DX,DY` (points; 72 pt = 1 inch; positive is right and up,
  negative left and down; write `--offset=-3,2` when DX is negative, or
  the shell argument reads as a flag). The offset moves the values only.
- **Two-sided stock.** A blank whose page 2 is printed on the back of
  page 1 needs the ink-only output printed duplex the same way, or
  fed through twice. Check with a plain-paper test which side and edge
  the printer flips.
- **What changes.** No e-sign sidecar is written (preprinted stock is
  signed in ink), and text that overflows to MC-025 goes to a separate
  `<name>.attachments.pdf`: those attachment pages are whole forms for
  plain paper, and putting them in the same file would feed them onto
  blanks.

## Two signing paths, and the date trap

A signed pleading takes one of two routes, and they want opposite
things from the build:

- **DocuSeal (remote, audit-trailed).** Build `--final` with no
  `sign_date`. The signature-block macros emit e-sign field tags into
  the `<pdf>.fields.json` sidecar (or embedded tags in `esign: tags`
  mode); `sc docuseal send` places DocuSeal's own signature *and date*
  fields there, and DocuSeal fills both when the signer acts. The date
  is a placed field the platform owns — never bake it. The sidecar is
  the build's to write, never a person's: `md_pleading` writes it for
  every `\signblock`, and `sc form fill` writes it for any form whose
  descriptor carries `esign:` fields (SUBP-025, FW-001, MC-030, MC-040,
  EFS-050, RA-010 do), each stamped `"source": "build"`. `sc docuseal send`
  refuses a sidecar without that stamp unless `--allow-hand-fields` is
  passed, and refuses any sidecar — stamped or not — whose box covers
  printed text or straddles the rule it should rest on. A source that
  types `Date: ____ / Signature: ____` as prose gets no geometry at all;
  use `\signblock{dated}{NAME}{ROLE}` and the boxes land above the rules
  with the name printed beneath them.

- **Preview / wet ink (local).** Build `--final` with `sign_date:`
  (`today` or an ISO date) in the source. The macros then draw the
  signer's execution date as **page content** ("Executed this 3rd day
  of September, 2026, at …"), leaving only the signature rule blank for
  an ink mark. This exists because e-filing portals (Odyssey/eFileCA)
  re-flatten every upload and **drop typed FreeText annotations while
  keeping ink signatures** — a date hand-typed onto a blank rule in
  Preview vanishes at the clerk while the signature survives, yielding
  an undated declaration. Baking the date as content makes it
  unlosable. `sign_date` fires only on `--final` (a draft must never
  look executed) and never touches a judge block (the court dates its
  own signature). If you must annotate a date in Preview anyway,
  flatten before upload (`File → Print → Save as PDF`) so it becomes
  content.

**Geometry preview** — the visual sanity check that must precede
trusting any new adapter: `sc form preview <id> -o preview.pdf` renders
the blank with a translucent labeled box over every place the
descriptor can put ink — text fields blue, checkboxes purple, e-sign
areas color-coded by party and labeled by TYPE — plus a color legend.
Open it, look, fix the rects, look again.

## Authoring a new form (the workflow that keeps this honest)

1. **Get the blank** from courts.ca.gov into `pleading/forms/` and
   record the revision date printed on the form face.
2. **Introspect**: `sc form fields pleading/forms/<id>.pdf` dumps every
   widget (name, page, rect, tooltip, checkbox states, multiline flag)
   as a descriptor skeleton.
3. **Look at the form**: rasterize (`pdftoppm -png`) and match widgets
   to what the form actually says. Tooltips help; they also lie.
4. **Check the geometry**: `sc form preview <id> -o /tmp/p.pdf` and
   open it — every box should sit on the line it fills, and e-sign
   areas should cover the signature/date/name lines for the right
   party. AI-authored adapters get geometry wrong in ways only eyes
   catch; this view exists to catch them before a fill ever runs.
5. **Verify empirically** — the non-negotiable step: fill every text
   field with its own logical name, rasterize, and *look*. Wrong
   guesses are obvious ("attorney_for" rendered in the fax box).
   Iterate until every label lands in its box, then do the same for
   each checkbox's `on_value`.
6. **Write the `agent_guide`** while the form's semantics are fresh:
   the guide is what makes the descriptor usable by someone (or
   something) that has never seen the form.
7. **Run the tests** (`uv run pytest pleading/tests -q`). The suite
   checks every descriptor against its blank (names, checkbox states),
   smoke-fills every form, and exercises fit/overflow behavior.
8. **Proofread a real fill** before first courtroom use. Tests catch
   drift and plumbing errors; only eyes catch "this answer belongs in
   Item 3b, not 3a."

## Coverage and roadmap

Current registry: `mc030` (declaration), `mc025` (attachment),
`mc050` (substitution of attorney—civil, without court order),
`civ110` (request for dismissal), `efs020` (e-filing cover),
`subp010` (deposition subpoena for production of business records),
`subp015` (deposition subpoena for personal appearance),
`subp025` (notice to consumer or employee and objection),
`ra010` (notice of remote appearance; instructions page dropped by
`filed_pages`), `ra020` (order regarding remote appearance),
`fw020` (request for court reporter by party with fee waiver),
`mc040` (notice of change of address — the `technology: overlay`
pilot). Appellate (domain `ca/appellate`): `app002` (notice of appeal,
unlimited civil), `app003` (appellant's notice designating record),
`app004` (civil case information statement), `app006` (application for
extension of time to file brief), `app008` (certificate of interested
entities or persons), `app009` and `app009e` (proof of service and proof
of electronic service, Court of Appeal), `app014` (appellant's proposed
settled statement), `fw016` (APP-016/FW-016, order on court fee waiver,
Court of Appeal or Supreme Court; the request itself is `fw001`).
County-local (domain `ca/<county>`, id prefixed with the county):
`sonoma_rp003` (Sonoma County RP-003, transcript request to a court
reporter; domain `ca/sonoma`). Federal: `f1023ez` (IRS Form 1023-EZ, domain `us/irs`; filed
only on Pay.gov, so a fill is a reference copy plus the answer sheet
above; the blank is the June 2014 PDF, the descriptor follows the
January 2025 instructions).

The near-term goal is broad general-civil coverage; the descriptor
format is deliberately
jurisdiction-agnostic (nothing in the engine knows about California),
so federal and other-state form families are a matter of registry
growth, not engine work. Contributions: one descriptor + verification
evidence per PR (see CONTRIBUTING.md).
