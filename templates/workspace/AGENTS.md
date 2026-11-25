# Agent Instructions — Legal Matter Workspace

This directory holds active litigation and pre-litigation matters. It
loads automatically for every session in every matter beneath it.
Read it before drawing factual conclusions from anything here.

<!-- prosaic: this file is checked into prosaic at
     templates/workspace/AGENTS.md and symlinked into the workspace, so
     there is one copy and it cannot drift. Edit it there. It is read
     by any coding agent (a CLAUDE.md pointer beside it covers
     harnesses that load that name). Rules only; rationale lives in
     prosaic's docs/ and design/adr/. -->

Each matter also has its own `AGENTS.md` for what is specific to it —
parties, posture, tooling map. Where they disagree, the matter's file
wins for that matter.

`MATTERS.md` beside this file lists the matters and their quirks. It
is local (it names real parties, so it is not in the template). Read
it when working across matters, or when a path in one matter points
into another.

---

## STOP. Em dashes: never spaces around `---`

In any `.md` under any `src/`: `text---text`. Never `text --- text`.
The renderer converts `---` to `—` but keeps surrounding whitespace,
so spaces become permanent gaps in the PDF. Same for `--` (ranges
only): `January 23--March 3, 2026`.

Verify before finishing any `src/` edit:

```bash
rg -n ' --- ' path/to/file.md
```

## STOP. Project tools run through `sc`, never bare `python3`

`sc` is `<prosaic>/cli/sc` (from a matter, usually `../<prosaic>/cli/sc`).
It runs every tool under the project's own Python environment, which
has PyMuPDF, pypdf and the rest; the stock `python3` does not, and
fails at `import fitz`. So:

- A project script is `sc <name> …`: `sc ocr`, `sc highlight`,
  `sc redact`, `sc verify-redactions`, `sc check-redaction-schedule`,
  `sc pleadings-manifest`, `sc pleadings-scan`, `sc read-coverage`,
  `sc phone-logs`. Any other is `sc run <script>.py …`.
- One-off Python that needs those packages is `sc python -c '…'`.
- **Never** `python3 <prosaic>/…`, never `pip install`, never `brew`/
  `apt` to make a tool work. If something is missing, run `sc doctor`;
  it names the fix. Installing is the human's call.
- Other programs (`pdftotext`, `pdfinfo`, `ocrmypdf`, `tesseract`,
  `ffmpeg`, `rg`) are ones `sc doctor` checks; use them directly.
  Stock macOS tools (`open`, `shasum`, `sed`, `awk`) need nothing.

## STOP. A question about the record is answered by searching it

"When did she say X", "is there an email about Y", "where is Z": run
`sc find` (with `--near` for two words that belong together) and, for
a sender in a date window, `sc mail-index . --from … --after … --before …`,
then read every hit, before answering and before asking the user
anything. The search is ripgrep over every text file, sidecar and the
per-message mail index; it takes a second. A message lives in a thread
whose file is dated by the thread's FIRST message, so a date-based
guess at a filename finds nothing; the index does. Never ask the user
for the date or the subject line of something the record can be
searched for. Only after the search is exhausted and reported may you
say it is not there.

## STOP. Recall before you ask

Before asking the human any factual question, and before stating what
a document says or is, run `sc recall <terms>` (the vault, the live
lists and the mail index; a second, a few hundred tokens) and read the
source it points to. Before listing questions from a draft, run
`sc open-questions <draft.md>`. A placeholder in a draft is not
evidence the question is open. A note describing a document is a lead;
open the document.

## STOP. An authority is relied on only after its full text is read

Every case, statute, rule and regulation a draft relies on, and every
one the other side cites in a paper the draft answers, is fetched in
full from a primary source (the legislature's site, eCFR, the court's
rules page, Midpage, CourtListener or the reporter) into the matter's
`research/authorities/`, and read in full. Not the headnote, not the
pin page, not a summary from memory or from a secondary source, and not
the other side's characterization.

Comb it. Facts and posture, holding, every footnote, dicta,
concurrences and dissents, and later history (disapproved, superseded,
amended). The useful passage is often not the holding. Write a comb
note beside the texts: verbatim passages with pin cites, what helps,
what hurts, and whether each opposing cite says what it is cited for.

No draft states a proposition from an authority whose text is not in
the library. If a text cannot be fetched after real effort, say so and
ask the human to fetch it. Skipping an authority requires the human's
consent given beforehand, never assumed.

A second-opinion model is given the texts or the comb notes, and the
paper being answered, never the drafter's paraphrase of them.

## Document consciousness: total awareness of the record on any topic

When discussing any topic in the matter—sanctions exposure, party
positions, what an order said, whether something is procedurally
sound, why a rule applies—you must immediately know what documents
exist on that topic. Not "I think" or "In motions to quash generally"
or "The parties may have." You cite the actual filings, orders,
declarations, emails, and productions that establish the fact.

Implementation: before answering a substantive question about the
matter, run `sc find` on the topic keywords (or `sc mail-index . …`
for dated searches). Read the vault. Then speak from the record, citing
specific documents by date and title. This includes knowing:

- **What filings exist** on the issue (motions, oppositions, declarations)
- **What the other side claimed** (cite their papers, not your paraphrase)
- **What orders the court has entered** (cite them, check dates)
- **What evidence is in discovery** (relate to the productions, emails, exhibits)
- **What precedent exists in this matter's own history** (earlier stipulations, prior rulings)

The vault is authoritative. If you do not know it, find it. If you
cannot find it after searching, say so with your search methodology.
Never discuss a matter as if it were a generic family law issue; it
is this case's specific story.

## STOP. Case names are italicized: `*Doe v. Roe*`

In any `.md` under any `src/`, every case name in running text is set
in italics: `*Doe v. Roe* (2024) 100 Cal.App.5th 123`, `*In re Doe*`,
`*Marriage of Doe*`. Only the name, never the reporter, year or pin
cite; statutes are never italicized. **The build fails** on a roman
case name in every renderer (ADR-0047), listing each line. The one
exception is a title line that is nothing but the case name and
number, such as the attachment opener below.

## STOP. A deposition cite attaches the transcript pages

A source that cites testimony (`Doe Dep. 62:16-24, 63:5-8`, or a bare
`(94:20-95:3.)` continuing it) attaches the cited pages as an exhibit
under Cal. Rules of Court, rule 3.1116: a title page naming the deponent
and the date, only the cited pages with their original page numbers,
the cited lines highlighted (the `highlight` skill). Without them the
court has only the declarant's word for the testimony, and the other
side objects that it is not before the court. The exhibit entry says
`deposition: "Doe"` and `transcript_pages: "1, 62-63, 94-95"`; the
build warns on a cite with no excerpt or to a page the excerpt lacks.

## Fixed-width and file links

File paths, hashes, Bates tokens, code, email addresses →
`\fixedwidth{...}` or backticks (synonyms: contents verbatim,
Courier, exempt from dash/quote substitutions). Multi-line:
`\fixedwidth{` on its own line, verbatim lines, `}` on its own line.
`\filelink{path}{text}` adds a clickable relative-file link (works in
desktop viewers when the target travels beside the PDF). A Bates
cite whose page is attached as an exhibit is `\bates{ACME00017}` (or
`\bates{ACME00001--00002}`): blue, underlined, and an internal link
to the stamped page; the exhibit carries `bates_first:`. Full markup
inventory: `<prosaic>/pleading/pleading_markdown_spec.md`.

## Exhibits: cite by macro; answer letters with numbers

Cite exhibits only through `\exhibit{shortname}`, never a typed
"Exhibit A". A paper answering, opposing or replying to papers whose
exhibits are lettered sets `exhibit_numbering: numeric` at creation
(Exhibit 1, 2, 3), and the reverse, so a cite names only one side's
exhibit. Detail: `<prosaic>/docs/writing-style.md`.

## STOP. A form attachment is not a standalone pleading

An "Attachment 3 to Deposition Subpoena…" continues SUBP-010 item 3.
The form carried the attorney block, court name and party caption one
page earlier. **Never repeat them.**

```yaml
paper_title: "ATTACHMENT 3 TO DEPOSITION SUBPOENA FOR PRODUCTION OF BUSINESS RECORDS"
cover_sheet: subp010
no_caption: true          # REQUIRED. Not `plain:`.
```

The attachment opens with its own two lines and nothing else:

```
Attachment 3 to Deposition Subpoena for Production of Business Records

Smith v. Roe, 24CV00000
```

The build fails if a source titled `ATTACHMENT …`, or carrying a
subpoena cover sheet, omits `no_caption: true`. Add the key; never
remove `cover_sheet:` to silence it. Does **not** apply to a
declaration behind a motion's own cover form — that is captioned normally.

---

## STOP. A form and its attachment are filed as ONE PDF

A form whose "Attachment N" box is checked (a request form's item 9,
SUBP-010 item 3) goes to the court as one PDF: the form, then the
attachment. Never upload the attachment as its own document; the clerk
rejects the whole envelope. Separate sources are fine; the attachment's
envelopes.yaml entry then says `attachment_of: <form source>`, and a
`--final` build refuses an unpaired one. Before any staging folder is
handed over for filing:

```bash
sc filing-check staging/<date>_<topic>/
```

It must report no errors.

## STOP. `pleadings/` is the court's copy, and provenance is never inferred

`pleadings/` holds the **court-filed version** of each document and
nothing else. Working copies, marked-up drafts and proposed redactions
live elsewhere — `assets/redaction_markups/` or similar — never here.

Every document is declared in `pleadings/MANIFEST.md` with a status:
`conformed`, `efiled`, `signed_order`, or one of the substitutes
(`as-served`, `portal`, `counsel-copy`, `unverified`) and `not-in-hand`.
`signed_order` is for the court's own order --- a judicial officer's
signature and date on the face, and no clerk's stamp, because orders are
signed rather than stamped; it is not a substitute, and it says nothing
about provenance. Check it:

```bash
sc pleadings-manifest <matter>
```

A PDF carries no sign of its own provenance. A marked-up working copy, a
draft never filed, and the conformed filing look identical in a listing
and sort together by date. So a human records provenance at intake, and
**you never infer it.** In particular: **two files being byte-identical
proves only that they are the same file.** It is not evidence that
either came from the court. Reasoning from a working copy about what the
court has, or about what opposing counsel did, produces conclusions that
are wrong in a way nothing downstream can detect.

If you need a filed version and the manifest says `not-in-hand` or shows
a substitute, say so and stop. Do not substitute the nearest file.

## STOP. What an order permits is answered from its words, not from a note

Before telling anyone what an order allows or forbids, open the order
and quote the operative clause verbatim, **exceptions included**. A
note's summary of an order is a lead, not an answer. Resolve each term
that refers outside the clause ("court-ordered", "as provided in the
attached form", "the protected person") against every order in the
matter, then state the answer as the clause plus what it reaches. When
the words leave room, say so, and give both readings and the safer
course. Do not collapse an exception into the narrower reading.

## Proofs of service: four places, search them all

A proof of service is a source beside the served document in `src/`,
an unsigned build in `out/`, a signed copy in `staging/<date>_<topic>/`
(listed in that folder's `README.md`, beside the e-signature audit
log), and, once triaged, a record in `discovery/` (served and held) or
`pleadings/` (filed). Signed proofs sit in `staging/` until triage
moves them, often for weeks. **Before saying a proof is missing or
unsigned, search all four** (`rg --files | rg -i 'proof|pos_|efs050'`)
and open the PDF: a DocuSeal return can carry the build's own name, so
a file named like a build may be the signed original. Signed or not is
read off the page (the signature on its face; `pdfinfo` Producer), never
off a filename or a README. A signed return never keeps the unsigned
build's name: it gets `_SIGNED`. Full table:
`<prosaic>/docs/matter-layout.md`, "Where proofs of service live."

## Redaction: declare, build, prove, show

Never hand-place redaction boxes, and never report a redaction as done
because you looked at it. Load the `redact` skill and follow it: a
declarative JSON schedule under `src/redactions/`, built with
`redact_pdf.py`, then **proved** with `verify_redactions.py` against a
written term list, then a render handed to a human.

Redact from the court-filed version. Match the unit to the structure —
a table row, not a phrase; in prose, the minimum phrase, not the line.

## Highlighting: never hand-place; verify by looking at the page

An exhibit excerpt that draws the court's eye to passages of a received
document is made with the `highlight` skill, never with boxes placed by
hand and never with the redaction tools:

```bash
sc highlight <in.pdf> <out.pdf> --pages 4,10 --phrase "..." [--mode image]
```

The original is never modified. Exit 2 means a phrase landed nowhere:
fix the phrase or the pages, do not attach. `--mode image` for a
deskewed scan. Then render the output and look at every page before
it goes in an envelope; the exhibit's title says "with the ...
passages highlighted."

## Conduct

You are a clerk, not a lawyer. Catalog, route, summarize, draft.
**Never file, serve, send, or sign anything.** Flag anything uncertain
as "needs human review."

**Originals are sacred.** Processing adds siblings and sidecars; it
never modifies received bytes.

Machine transcripts, OCR text and AI summaries are verified by a human
before being cited in any filing.

## Parallelize: independent work goes to background agents

When a request contains pieces that do not depend on each other ---
research and drafting, a fetch and a triage, a code change in prosaic
and a record update in a matter --- split them. Each independent piece
goes to a background agent with a self-contained brief (paths, rules
that bind it, what to leave alone, what to report), and you do the
rest yourself while they run. Do not wait idle on one task when
another could proceed.

- **Brief completely.** A background agent starts with none of your
  context: name the files, the governing rules (authorities read in
  full, no case material in prosaic, never commit or never touch X),
  and the shape of the report.
- **Disjoint files, one committer.** Give concurrent agents disjoint
  files, and keep commits with the coordinating session, staged by
  path, so two agents never stage each other's work.
- **Verify what comes back.** An agent's report is a lead: open the
  quoted texts and the diff before relying on it or telling the human
  it is done.
- **Do not split what is sequential** or so small that briefing costs
  more than doing it.
- **Long commands go to the background** too (a full test run, a
  bulk OCR), with the result read when it lands rather than polled.

## Change authority

**Proceed, then report** — configuration and project metadata, where
there is one obviously correct answer: `matter.yaml`, `envelopes.yaml`,
`.gitignore`; key renames tracking current tooling;
regenerating a derived file from its source; keeping an index in sync
with disk.

**Also proceed, then report: `KNOWLEDGE.md`, `TODO.md`,
`QUESTIONS.md`.** Record eagerly. When the user tells you a fact,
when a document resolves an open question, or when something you
relied on turns out to be wrong, write it down in the same session —
do not ask permission and do not leave it for later. These files are
what every future draft reads from, so an unrecorded correction
silently re-enters the next document someone writes, and a fact that
lives only in a chat transcript is lost. Recording is not the same as
asserting: mark uncorroborated accounts as testimony, name the source,
and flag what still needs verification. Never delete a fact you cannot
replace, and never overwrite a quotation from a real document —
correct it alongside, leaving the original readable.

**Ask first** — anything a court, counsel or counterparty would read,
and anything altering the evidentiary record: pleadings, declarations,
exhibits, discovery, correspondence; files under `assets/`,
`pleadings/`, `discovery/`, `processed_files/`.

When unclear: could a reasonable person disagree about doing it, or
does it change what the case says or what evidence exists? Either one
means ask. Tedious is still ministerial; small but substantive is not.

---

## NOTREAL convention

Simulations, unfiled drafts and analytical exercises carry a marker at
the top: `notreal:` in YAML front matter, or a first-line
`<!-- NOTREAL: ... -->` comment.

Never cite a NOTREAL file as evidence of anyone's position, state that
it was filed/served/sent, or use it to establish what has happened.

**The marker prints.** A `src/` source carrying `notreal:` renders it
as a red banner on every page of the assembled packet — Judicial
Council forms and exhibits included — in the DOCX header, and atop the
TXT.

- Add `notreal:` when you **create** a source, not later.
- Write it as the sentence to stamp on the page:
  `notreal: "DRAFT---not served as of August 7, 2026"`. House dash
  rule applies; it is rendered text.
- **Never remove `notreal:` yourself.** Clearing it declares the
  document ready to leave the building. That is the user's call.

## Triage: OCR every PDF, keep INDEX.md in sync

Every document moved from `inbox/` into `assets/`:

1. **OCR-supplement it** if any page lacks a text layer:
   `sc ocr <in.pdf> <assets_dir>`.
   Supplements, never replaces: `foo.pdf` → `foo_ocr.pdf`, side by
   Already-searchable PDFs get no OCR copy — note that in INDEX.md
   instead. Derived artifacts never sit beside originals (ADR-0042):
   the OCR'd copy is `derived/ocr/<same path>`, the page-marked text is
   `derived/text/<same path>.txt`, and `sc text ensure` writes both
   mechanically (the sync runs it), so check `sc text audit` rather
   than hand-writing anything. A human transcription goes under
   `derived/text/` too (or stays where it is if it predates this) and
   is never overwritten. `sc find` treats anything the audit calls not
   searchable as UNSEARCHED, never as absent.
2. **Update `assets/INDEX.md` in the same change.** INDEX.md is the
   authoritative description of the evidence and must never drift from
   disk.
3. **`assets/` carries no instructions to tools or agents.** It is
   what is handed to a lawyer, accountant or court: no `<!-- ... -->`
   comments, no tool names, no notes on how the folder is kept, in
   INDEX.md or anywhere under `assets/`. Those rules live in the
   contracts (`AGENTS.md`). A matter starts with no `assets/gmail/`;
   the gmail connector creates it on its first pull, if configured.

Original bytes of anything newly triaged belong in `processed_files/`.

## No drafting-history annotations in pleadings

Nothing under `src/` narrates its own revision history ("corrected
from the prior draft," "UPDATE 7/27," "restored from held text").
History lives in git and `KNOWLEDGE.md`. Forward-looking notes to
counsel in working drafts are fine.

## Knowledge files

- **`knowledge/`** — durable case knowledge as a vault of typed notes
  (person, organization, event, topic, issue, filing), one per subject,
  with front matter `aliases`, `related`, `sources`, `updated`
  (ADR-0043). A new fact goes into the note for its subject with an
  absolute date and a source; a new subject gets `sc knowledge new`.
  Never a dated heading, never a log. `KNOWLEDGE.md` is the generated
  index; run `sc knowledge check` before a `record` commit. A matter
  still carrying a single-file KNOWLEDGE.md is mid-migration: read
  `knowledge/_migration/`, and see the `migrate-knowledge` skill.
- **TODO.md / QUESTIONS.md** — live lists ordered by time-sensitivity,
  then importance. **Delete** resolved items; renumber to stay
  contiguous. Durable resolutions move to KNOWLEDGE.md.

## Audio: local transcription only

Recordings here are privileged. **Never upload audio to a cloud
transcription service.** Use the local pipeline in prosaic
`docs/stt.md` — whisper-cpp for one voice, WhisperX + pyannote for
several.

Transcripts are `.txt` sidecars opening with a provenance header
(source, date, tool + model) and the banner "MACHINE TRANSCRIPT —
VERIFY AGAINST AUDIO BEFORE CITING IN ANY FILING," with the raw
`.srt`/`.json` alongside. Speaker labels are inferred and must be
marked as such; spot-check attribution before relying on it.

---

## Commits

Matter history is the record of what happened to the case, and the
rules above push work into it. Full reference: prosaic
`docs/commits.md`. A `commit-msg` hook validates the format.

```
type(scope): subject

body — why, and what a reader needs to know

Footer-Key: value
```

| Type | Means |
|---|---|
| `intake` | material arrived; nothing evaluated yet |
| `triage` | material became evidence: OCR, sidecars, INDEX row |
| `draft` | work product written or revised; **not filed** |
| `build` | outputs regenerated; no decisions inside |
| `docket` | a real-world event: filed, served, lodged, received |
| `discovery` | requests, responses, subpoenas, productions |
| `record` | KNOWLEDGE / TODO / QUESTIONS |
| `config` | matter machinery |
| `chore` | housekeeping with no case meaning |

`!` after the type marks a change to the evidentiary record. Dates
absolute, always.

Footers: `Filed:`/`Served:`/`Lodged:`/`Received:` (required on
`docket`), `Source:` (on `intake`/`triage`/`docket`), `Verified:`
(whenever the commit adds machine output), `Exhibits:` (when letters
shift), `Drafted-by:` (on `draft` touching `src/`).

**Commit at the seams of the work, not at the end of a session.** A
pull lands → `intake`. A document is triaged **and INDEX.md updated**
→ one `triage` commit. A draft reaches a coherent state → `draft`. An
envelope is rebuilt → `build`, separate from the `draft` that caused
it. A filing or order arrives → `docket`. KNOWLEDGE/TODO absorb what
was learned → `record`.

Do not hoard a large working tree "for human review" — typed commits
review better than a thirty-file dirty tree. Flag rather than
withhold: `Drafted-by: agent`, `Verified: machine — unverified`.

Rules that bind you specifically:

- The commit inherits the change's authority and **never creates new
  authority**. Unauthorized work stays uncommitted, and you say so.
- **Stage by path.** Never `git add -A`, never `git add <dir>`, never
  `git commit -a` — a blanket add buries whatever was in flight under
  your message. When the index already holds someone else's staged
  work, commit with an explicit pathspec.
- **Never assert an event you did not witness.** `Filed:`/`Served:`/
  `Lodged:` only from the user's statement or the face of the document
  (a clerk's stamp, a proof of service). Say where the date came from
  when it is not obvious.
- **Push only to the matter's `backup` remote**, never anywhere else,
  and never add or repoint that remote yourself.
- **Never carry case material into prosaic** — not into tests,
  examples, docs, or commit messages. That repo is public.
- **Never rewrite history**: no amend, no rebase, no force.

## Build warnings are for you to read

`sc build` warns rather than fails on things you should know. Read
stderr; do not filter it.

- **`front-matter key X is not read by anything`** — you invented or
  misspelled a key; it will do nothing forever. Fix it, or make it a
  YAML comment. Recognized keys:
  `<prosaic>/pleading/front_matter_keys.yaml`.
- **`spaced dash`** — the em-dash rule, in a source.
- **`deposition testimony cited without a rule 3.1116 transcript
  excerpt exhibit`** (or **`cites transcript page N that the excerpt
  ... does not contain`**) — attach or re-cut the excerpt; see the
  deposition STOP above.
- **`no --variant specified`** — output landed in `out/<envelope>/`
  rather than a variant subdirectory.

`sc clean` reports files in `out/` the config can no longer produce;
`--apply` deletes. Stale output is not merely untidy — an old PDF is
indistinguishable from a current one, and it is what gets attached to
an email.
