---

## This is an entity matter (ADR-0051)

`matter.yaml` says `case.type: entity`. This directory is the
governance record of an organization (its formation, governing
documents, board acts, officers, tax status, government filings, any
litigation), not a lawsuit. The shared machinery is unchanged; the
conventions translate as follows.

### STOP. The record must read without prosaic

The people who rely on this folder (directors, auditors, a successor
secretary, a bank, an agency) will open it in a file browser. So:

- **`START HERE.md` is the front page.** Its "Where things stand"
  table states the entity's current facts (name, form, entity number,
  date formed, office, agent, directors, officers, tax status, fiscal
  year, next deadline), each naming the record that establishes it.
  **Any triage or commit that changes one of those facts updates the
  table in the same change.** A fact with no record behind it is left
  blank or marked "pending"; never filled from a draft or from
  memory.
- **`assets/` is the record book**, in numbered sections with plain
  names (`01 Formation` … `10 Correspondence`). Every record goes in
  exactly one section, named `YYYY-MM-DD_what_it_is.pdf`, with a row
  in that section of `assets/INDEX.md`. Do not add, rename or
  reorder sections; a reader learns the shape once. Beside the
  sections sit exactly three files: `LAYOUT.md`, `INDEX.md` and
  `JOURNAL.md`.
- **Choose the section from `assets/LAYOUT.md`.** It says what goes
  in each section and what does not; read it before filing a record,
  and where a record could fit two, file it where it says. Like the
  index, it is written for the reader and carries no notes to tools.
- **`assets/INDEX.md` is kept with the book.** One row per record,
  written in the same change that adds, renames or replaces the
  record (specs/matter.md promise 1), and its sections stay in the
  order of the folders. The index is part of what the reader is
  handed, so it carries no notes to tools or agents: no HTML
  comments, no instructions; those belong here.
- **Records are PDFs** (or the original format received). A
  governance act that exists only as markdown is not in the record:
  it is built from `src/`, executed, and the executed PDF is filed.
  Sidecars, OCR copies and text layers stay under `derived/`, never
  beside the record.
- **Inbox is still the only way in.** Nothing is placed in `assets/`
  directly; it arrives in `inbox/` and is triaged.

### STOP. Every act goes in the journal

`assets/JOURNAL.md` is the entity's journal of acts (ADR-0052): numbered,
dated entries, one per memorializable act (formation and agency
filings, adoption or amendment of articles, bylaws and policies,
board votes and written consents with the vote, elections,
appointments, resignations, removals, hiring and firing, authorized
contracts, delegations, approvals or vetoes by a body with that
power, determinations received). Its preamble gives the entry format
for the lay reader; it carries no notes to tools, so the rules for
keeping it are here. (An older matter may still keep it at the root
as `JOURNAL.md`; the tools read either, and `git mv JOURNAL.md
assets/JOURNAL.md` moves it, checked against the old file.)

- **Same commit, at the bottom.** Any change that records an act
  (triage of an executed or filed record, an act the human reports,
  an adoption) appends the journal entry at the bottom, after the
  last entry, in the same commit as the record (or report) of the
  act. An act the human
  reports with no paper yet gets `Record: pending: <what>`.
- **Acts, not plans.** A draft, a proposal or a discussion that
  decided nothing is not an entry. Mark a reported act as reported
  (`By:` names who told you), never as verified.
- **Append-only.** Never rewrite, renumber or delete an entry. Correct
  one with a new "Correction to J-NNNN" entry, or rarely in place
  with `> **Amended YYYY-MM-DD by <name>:** what --- why.` directly
  under the changed text, the old wording kept (struck through).
- **Never add `Journal-Override:` yourself.** The commit hook refuses
  a malformed journal and any edit to committed text that is not an
  append and carries no Amended annotation; that footer is the
  human's explicit override.
- The journal and the commit message say much the same thing; write
  both. The journal is what a reader without git will read.
- `sc journal check` validates it (form, and append-only against
  HEAD); run it before committing.

### Status, not provenance by inference

`pleadings/` does not exist here. Its rule carries over to the whole
record book: each INDEX row has a status (`filed`, `acknowledged`,
`as-submitted`, `executed`, `copy`, `not-in-hand`, defined in the
index's own preamble), recorded by a human from the face of the
document, never inferred by you. A receipt or confirmation is
`acknowledged`, not `filed`; an as-submitted copy is not the endorsed
one; a draft is never any of these. If a deadline or an answer needs
the filed or executed version and the index says otherwise, say so
and stop.

### Drafts and documents

- Governance instruments (bylaws, resolutions, written consents,
  minutes, an incorporator's action, policies) are
  `doctype: document`; letters to agencies are `doctype: letter`.
  Nothing is captioned unless it is filed in a court proceeding.
- Every draft carries `notreal:` from creation, e.g.
  `notreal: "DRAFT---not adopted"`. Only the human removes it.
- The authorities rule applies unchanged: every code section a draft
  relies on is fetched in full into `research/authorities/` and
  combed first.
- Commits: an adopted act or an endorsed filing that arrives is a
  `docket` commit with `Executed:` or `Filed:` from the face of the
  document.

### Litigation and finances

- If the entity becomes party to a proceeding, the case is its own
  litigation matter (`sc init`), linked both ways by
  `related_matters:` in `matter.yaml`. `08 Litigation` here holds only
  the papers that start and end it and the board's acts about it.
- `09 Finances` holds board-level financial records (adopted budgets,
  annual financial statements, audits, banking resolutions), not the
  books of account. Leave it empty if the books live elsewhere.
