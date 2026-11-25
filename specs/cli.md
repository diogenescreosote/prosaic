# Spec: the `sc` command surface

## Purpose

One entry point for everything prosaic does, discoverable from
`--help` alone: a user (or agent) who knows only that `sc` exists
should be able to scaffold a matter, pull evidence, build a filing,
and fill a form without reading the repo. `sc` is a thin dispatcher
over the components — it adds no behavior of its own, so each
subcommand's real promises live in that component's spec.

## Promises

- **`sc init <dir>`** scaffolds a matter to the layout in
  [matter.md](matter.md). It is rerunnable: existing files are left
  alone unless `--force`, so `init` on a live matter refreshes what
  is missing without clobbering what has been written. `--git`
  initializes the repository with the standard ignores. *(untested)*
  `--type entity` scaffolds an organization's record book instead
  (ADR-0051): no litigation-only directories, ten numbered sections
  under `assets/`, `START HERE.md`, and the entity addendum appended
  to `AGENTS.md`. *(tested: tests/test_entity_matter.py)*
- **`sc sync <dir>`** runs configured connectors plus AI triage
  *now*, bypassing the scheduler's interval guard — a manual sync
  means now (see [sync.md](sync.md)). *(untested)*
- **`sc build <envelope>` / `sc list`** build and enumerate filing
  envelopes from a matter directory, honoring the generator's
  manifest-backed staleness, variant, signing, and sent-envelope
  semantics (see [pleading/generator.md](pleading/generator.md)). Every
  build is DRAFT-bannered unless `--final` is passed — suppression is a
  per-invocation act, never a property of the source. `sc build --all`
  builds every envelope not marked sent; `--check-stale` builds nothing
  and fails when any output in scope is missing or stale. `sc` is the
  only build interface — there is no Makefile (ADR-0039). *(tested:
  pleading/tests/test_draft_banner.py; --all, --check-stale and the
  sent-envelope guard in tests/scenarios/pleading_exhibits)*
- **`sc build-doc <source.md>`** builds exactly one envelope-owned
  Markdown source: its PDF and, when the envelope entry declares
  `docx: true`, its DOCX. The output location and available options come
  from `envelopes.yaml`; a source owned by zero or multiple envelopes is
  an error. Freshness is mode-aware: a draft output is stale for
  `--final`, and signer, date, or variant changes also rebuild
  (ADR-0039). *(tested:
  tests/scenarios/pleading_exhibits/test_single_document_build.py)*
- **`sc ocr <pdf> [outdir] [--force]`** OCR-supplements one PDF under
  the originals-are-sacred rules (adds text only to pages lacking it,
  never modifies the input, skips already-searchable files). It is one
  of the script pass-throughs below. *(untested)*
- **Every Python tool runs under the project environment**
  (ADR-0050). `sc` re-executes itself under the interpreter
  `pleading/project_python.py` chooses (`$PROSAIC_PYTHON`, else
  `<checkout>/.venv/bin/python`, else the running one) before parsing
  arguments, so every subcommand below runs with PyMuPDF, pypdf and
  the rest, whichever `python3` launched it. *(tested:
  tests/test_tool_routing.py)*
- **Script pass-throughs**: **`sc highlight`**, **`sc redact`**,
  **`sc verify-redactions`**, **`sc check-redaction-schedule`**,
  **`sc pleadings-manifest`**, **`sc pleadings-scan`**,
  **`sc filing-check`**,
  **`sc read-coverage`**, **`sc phone-logs`** (and `sc ocr`) run
  `pleading/highlight_pdf.py`, `redact_pdf.py`, `verify_redactions.py`,
  `check_redaction_schedule.py`, `pleadings_manifest.py`,
  `pleadings_scan.py`, `filing_check.py`, `triage/read_coverage.py` and
  `triage/phone_logs.py` under the project interpreter. Arguments,
  `--help` included, pass through verbatim; the exit status is the
  script's. The table is `SCRIPT_COMMANDS` in `cli/sc`. *(tested:
  tests/test_tool_routing.py)*
- **`sc run <script> [args]`** runs any other prosaic Python script
  under the project interpreter: a path relative to the checkout, or a
  bare file name searched in `pleading/`, `triage/`, `crypto/`,
  `signing/`, `flows/`, `connectors/gmail/` and the tools directories.
  An unknown script exits 2. *(tested: tests/test_tool_routing.py)*
- **`sc python [args]`** is the project interpreter itself, for
  one-off work that needs the project's packages (`sc python -c
  'import fitz'`), in place of a bare `python3` that lacks them.
  *(tested: tests/test_tool_routing.py)*
- **`sc doctor [-v]`** checks the project environment (interpreter and
  the packages the tools import), every program in
  `system-dependencies.yaml` that applies to the host, the stock
  programs that file assumes, and the connectors' `node_modules`. Each
  gap is printed with the exact command that fixes it for the host's
  package manager (Homebrew on macOS, apt on Debian/Ubuntu), followed
  by one combined install line. It exits 1 when the environment, a
  package, a required program or a stock program is missing.
  *(tested: tests/test_tool_routing.py)*
- **`sc setup [--no-dev] [--node]`** creates or updates the project
  environment: `uv sync --locked` when uv is installed, otherwise a
  `python3 -m venv .venv` plus `pip install -r
  pleading/requirements.txt` (saying how to get uv, and on Debian
  that `python3-venv` is needed if the venv cannot be made). `--node`
  also runs `npm ci` in `connectors/`. It finishes by running
  `sc doctor` inside the new environment and returns its status.
  *(untested: it installs packages)*
- **`sc form …`** exposes the JC form engine: list registered forms,
  fill one, dump its fields — and `sc form info <id>` prints enough
  (the descriptor's fields, checkboxes, and agent guide) for an
  agent that has never seen the form to fill it correctly without
  reading the registry source. *(untested)* `sc form fill <id>
  --ink-only [--offset DX,DY]` emits only the drawn values, for
  printing onto blank preprinted forms
  ([forms promise 10](pleading/forms/README.md)). *(tested:
  pleading/tests/test_forms.py ink-only tests)* `sc form preview <id> -o
  out.pdf` renders the blank with a translucent labeled box over every
  fillable and e-sign area (party-colored, type-labeled, with a
  legend) — the geometry sanity check that precedes trusting a new
  descriptor (ADR-0033). *(tested:
  pleading/tests/test_overlay_forms.test_geometry_preview_draws_clean,
  via the engine function the subcommand wraps)* `sc form check [ids…]`
  fills every registered descriptor twice (auto bindings only, then
  every field and checkbox populated), renders its geometry preview,
  and prints one row per form with its layer (built-in, `modules/<name>`,
  `local`), technology, page count and warning counts; any exception is
  a failure and the exit status is 1. `PROSAIC_LAYERS_ROOT=<checkout>`
  scans that checkout's `local/` and `modules/` instead of this one's,
  which is how a candidate engine is checked against a deployment's
  descriptors before a merge. *(tested: pleading/tests/test_form_check)*
- **`sc attest ...`** passes through to the attestation engine
  (`crypto/attest.py`): dual hashes, detached signatures, pinned-key
  verification, the signed manifest, timestamps. The real promises
  live in [attest.md](attest.md). *(tested: tests/test_attest.py)*
- **`sc flow ...`** passes through to the flow runner
  (`flows/run.py`): judgment work as a files-first graph with agent,
  command, judge, and gate steps. The real promises live in
  [flows.md](flows.md). *(tested: tests/test_flows.py)*
- **`sc sign ...`** passes through to the local signing engine
  (`signing/sign.py`): list the signature blanks a built document
  offers, list available signature marks, apply a mark and attest the
  resulting bytes, and re-verify a recorded signing event. Signing is a
  separate step from building, and the artifact it produces is what the
  attestation covers (ADR-0036). The real promises live in
  [signing.md](signing.md). *(tested: signing/tests/test_signing.py)*
- **`sc docuseal ...`** passes through to the e-signature client
  (`docuseal-client/client.py`): send for signature, poll, fetch the signed
  originals and audit log. The real promises live in
  [docuseal.md](docuseal.md). *(tested: tests/test_docuseal.py)*
- **`sc proof ...`** passes through to the remote-online-notarization
  client (`proof-client/client.py`). The real promises live in
  [proof.md](proof.md). *(tested: tests/test_proof.py)*
- **`sc phone ingest|search|stats [dir]`** passes through to the phone
  message store (`triage/phone_store.py`): incremental ingest of the
  backups named in matter.yaml `phone:`, indexed search by text,
  number, date and kind into a bannered report (`--format md|json`),
  and a summary of what the store holds and which backups it read. The
  real promises live in [phone-store.md](phone-store.md). *(tested:
  tests/test_phone_store.py)*
- **`sc connectors`** lists available connectors with their
  descriptions and auth requirements. *(untested)*
- **`sc schedule <dir> [times]`** installs the 12-hourly background
  sync (macOS), defaulting to 08:00/20:00. *(untested)*
- **`sc clean [dir]`** reports files under `out/` that the current
  envelope config can no longer produce. It **only reports** unless
  `--apply`, and it says of each whether git is tracking it, because
  the expected-output set is computed from config and a bug there
  would otherwise destroy work that nothing can regenerate (see
  [pleading/generator.md](pleading/generator.md)). *(untested)*
- **`sc deps [--format check|apt|brew]`** reports which of the system
  binaries in `system-dependencies.yaml` are present, with the install
  command for the host, and exits non-zero if a required one is
  missing. `--format apt|brew` emits a package list instead — the
  Dockerfile installs from `--format apt`, so the image cannot drift
  from the manifest ([docs/install.md](../docs/install.md)).
  *(untested)*
- **`sc paths <kind>`** prints one application directory (`log-dir`,
  `data-dir`, `cache-dir`). This is the *only* implementation of
  directory policy in the repo: the shell helpers and the Node
  connectors call it rather than reimplementing it
  ([ADR 0011](../design/adr/0011-directory-policy-single-owner.md)).
  *(tested: tests/test_platform_seams.py)*
- **`sc backup init|push|status [dir]`** manages a matter's backup
  upstream — a local bare repository by default, or a private GitHub
  repository. The GitHub backend asks the API whether the repo is
  private before **every** push and refuses otherwise
  ([docs/backup.md](../docs/backup.md)). *(untested)*
- **`sc hooks <dir>`** installs the matter-side git hooks
  (`commit-msg`, `post-commit`) and points `core.hooksPath` at them.
  `sc init` does this for new matters. *(untested)*
- **`sc commit-check [file]`** validates a matter commit message
  against the docket-shaped convention in
  [docs/commits.md](../docs/commits.md), reading the message from a
  file or stdin. `--list-types` prints the types and what they mean.
  Unknown or missing types are errors; missing footers warn.
  *(untested)* When the commit stages a change to
  `assets/JOURNAL.md` (or an older matter's root `JOURNAL.md`), it
  also runs the journal check below on the staged text: a form error fails the commit, and so does a change that is
  not an append and carries no `> **Amended ...**` annotation, unless
  the message has a `Journal-Override: <reason>` footer (the human's
  override; the failures then print as warnings) (ADR-0052). A
  staged move of the root file to `assets/JOURNAL.md` is compared
  with HEAD's root text, and the root file's removal is not reported
  as deleting the journal. *(tested: tests/test_entity_journal.py)*
- **`sc journal check [dir] [--staged]`** validates an entity's
  journal of acts (ADR-0052), `assets/JOURNAL.md`, or the root
  `JOURNAL.md` of an older matter that has not moved it (warning if
  both exist): entry headings
  `## J-0001 · YYYY-MM-DD · title`, numbering contiguous from J-0001,
  real ISO dates, the six bullets (`Act`, `By`, `Vote`, `Authority`,
  `Record`, `Entered`) present and non-empty, no act dated after its
  entry, well-formed amendment annotations; and, in a git repository,
  that the working-tree (or with `--staged`, the index's) journal only
  appends to HEAD's (HEAD's at the same path, else at the other path,
  so a move is checked against the text it moved from), any in-place change being covered by a newly added
  annotation in the same entry and no committed text removed. An absent
  journal passes. Exit 1 on any failure, each named by line.
  *(tested: tests/test_entity_journal.py)*

## The agent seam: `cli/agent-run`

Not an `sc` subcommand — a sibling script that is the ONLY place an
agent CLI is named (ADR-0020). Its promises:

- **`agent-run --check`** prints the provider it would use (`claude`,
  `codex`, `gemini`, or `custom`) and exits 0, or exits 1 when no
  agent CLI is available. Callers gate optional AI behavior on this
  probe and degrade gracefully. *(tested: tests/test_agent_run.py)*
- **`agent-run [--dir DIR]... [--yolo]`** reads a prompt on stdin,
  runs it through the selected provider noninteractively, and writes
  the agent's output to stdout. `--dir` grants read access to a
  directory outside the working directory on harnesses that sandbox
  reads; `--yolo` skips permission prompts and is only for callers
  whose risk is bounded per ADR-0005. An empty prompt is an error,
  not an empty run. *(tested: tests/test_agent_run.py)*
- **Selection order**: `PROSAIC_AGENT_CMD` (custom command, prompt on
  stdin, `AGENT_RUN_DIRS`/`AGENT_RUN_YOLO` exported), else
  `PROSAIC_AGENT_CLI` (forced provider; not on PATH is an error),
  else the first of claude, codex, gemini on PATH.
  *(tested: tests/test_agent_run.py)*

## Non-obvious constraints

- **Matter-scoped commands take the matter as an argument or the
  working directory** (`build`/`list` run from the matter, like
  make); the CLI must keep which-is-which obvious in each
  subcommand's help, because agents script against it.
- **`sc brief [matter]`** prints a one-page orientation from matter.yaml,
  envelopes.yaml, the calendar headings of KNOWLEDGE.md, the top of
  TODO.md, recent `docket` commits, sync and inbox state, and the routine
  commands --- the SessionStart hook installed by the harness bundle runs
  it, so a session begins from the brief rather than the knowledge file
  (ADR-0040). *(tested: tests/test_harness_bundle)* Above all of that,
  a failing connector is the first line (`!! CONNECTOR FAILURE: …`),
  and directly under the case line the brief announces what the mail
  connector did since the last brief (floor: one day, because the hook
  also fires on resume and compact): threads exported, inbound first,
  and correspondents the owner has written to whom
  `connectors.gmail.addresses` does not cover. Each section appears
  only when it has something to say. Drafts are not mail (ADR-0049):
  the brief never reports one, and a message `sc mail-audit-drafts`
  recorded as a draft is never shown as a thread's latest.
  *(tested: tests/test_mail_guard.py)*
- **`sc open <envelope|path…> [--variant V] [--print-only]`** opens an
  envelope's built PDFs in the system viewer (newest variant plus the
  envelope root when variants exist) and prints the paths; a missing
  build is a clear error, not an empty viewer. *(tested)*
- **`sc find <term…> [-F] [--per-file N] [--ensure]`** greps every text
  file and sidecar in the matter (never out/, .state/, .git/) for each
  term and prints hits grouped by file. Every document the coverage
  audit calls not searchable is listed as UNSEARCHED with its reason,
  the coverage line is printed, a hit under `derived/text/` is shown as
  the original document and page, and the exit status is 2 whenever such a
  document exists (hits or not); a term hitting more than 40 files is
  reported as a summary (files with counts, capped by `--max-files`,
  `--full` for snippets) so a broad name costs the reading model about
  2k tokens rather than 60k, and, above ten hit files, writes a per-file checklist under
  `derived/find/` that `--verify` accepts only when every file is marked
  read or skipped with a reason (exit 3 otherwise); `related_matters:` in
  matter.yaml are searched too; 1 means searched everything and found
  nothing; 0 means hits and full coverage. `--ensure` runs
  `sc text ensure` first. A document that was not searched is reported,
  never silently skipped (ADR-0041). `--near` turns the terms into one
  proximity search: a line where every term is within `--within` words
  (default 6) of the others, in any order, so "family" near "therapist"
  finds "from Heather's therapist to family therapist" whether or not
  the phrase was ever written; the per-message mail index under
  `derived/mail/` is among what is searched, so a hit carries the
  message's own date. *(tested)*
- **`sc recall <term…> [--matter DIR] [--max N] [--any] [--window N] [-F] [--transcripts [SOURCE]]`**
  is the cheap search of what the humans already said: ripgrep over the
  matter's knowledge surfaces only (every `.md` under `knowledge/`,
  `KNOWLEDGE.md`, `QUESTIONS.md`, `TODO.md`, `derived/mail/messages.tsv`),
  so it costs a second and a few hundred tokens and can be run before
  every question to the human. Terms are case-insensitive regexes; with
  several, a line is a hit when every term appears within `--window`
  lines of it (default 3), and `--any` makes them alternatives instead.
  Output is grouped by file, one line per hit (`path:line: …snippet…`,
  trimmed to about 160 characters around the match), knowledge notes
  first, identical snippets shown once, capped at `--max` (default 40;
  0 is no cap) with the count of what was cut and the exact `rg`
  command that shows it. `--transcripts` adds a pluggable transcript
  source, off by default; the one shipped, `claude-code`, reads the
  JSONL session files under `$CLAUDE_CONFIG_DIR/projects/<slug>/`
  (default `~/.claude`; the slug is the matter's absolute path with
  every non-alphanumeric character turned into `-`) and searches only
  text the human typed: tool results, task notifications, meta and
  compact-summary entries, subagent turns and harness tags are skipped,
  and a multi-term hit there needs every term in one message. Exit 0
  with hits, 1 with none. *(tested: tests/test_recall.py)*
- **`sc open-questions <draft.md> [--matter DIR] [--pattern RE] [--top N] [--terms N] [--transcripts [SOURCE]]`**
  lists the placeholders in a draft (`[XX: …]` initials notes,
  `[Confirm …]`, `[Verify …]`, `[TODO …]`, `[TBD …]`, `[Check …]`,
  `[Ask …]`; `--pattern` replaces the regex) and, under each, the top
  `--top` (default 3) `sc recall` hits for keywords drawn from the
  placeholder and the 200 characters before it: quoted phrases, dates
  (searched in both their written and ISO forms), runs of capitalized
  words, numbers of three or more digits, then long content words,
  stopwords and month names dropped, at most `--terms` (default 4).
  Hits are ranked by how many of the keywords the line carries. It
  reads; it never edits the draft. Exit 0 when the draft has
  placeholders, 1 when it has none. *(tested: tests/test_recall.py)*
- **`sc mail-index [matter] [--from S] [--after D] [--before D] [--grep RE] [--rebuild]`**
  writes `derived/mail/messages.tsv` and `messages.md`, one row per
  message in every stored mbox (its own date and time, from, to, cc,
  subject, thread stem, position in the thread, attachment count, and
  a snippet of the message's own words with quoted chains, forwards
  and signature boilerplate cut). A thread's PDF is named for its
  first message, so without this index a message is findable only by a
  date that may be weeks earlier than its own. Pure function of the
  mbox files; rebuilt after every sync; with any of `--from`,
  `--after`, `--before`, `--grep` it queries instead (building first
  if absent), printing matching rows with their thread pointers. It
  also writes `derived/mail/threads/<stem>.txt`, one decoded full-text
  file per thread **including the quoted reply chains the rendered PDF
  collapses to "[Quoted text hidden]"** --- an email that exists in
  the record only as text quoted inside a later message is otherwise
  invisible to every search, since the rendered text hides it and the
  stored mbox is MIME-encoded so grep finds nothing there either;
  `--grep` is matched against each candidate message's FULL body read
  from the mbox, not the snippet, so a phrase deep in a long message
  is found.
  *(tested: tests/test_mail_index.py)*
- **`sc text audit|ensure|migrate [matter] [--json] [--include-inbox] [--dry-run] [--redo-ocr] [--jobs N] [--include-legacy-ocr]`**
  writes under `derived/text/` and `derived/ocr/` (ADR-0042), reads legacy
  siblings, and `migrate` moves the tool's own siblings into the tree;
  classifies every PDF, image, DOCX and audio file as searchable,
  unverified-sidecar, needs-sidecar, stale-sidecar, needs-ocr,
  transcript-needed, unsupported, unreadable or untriaged; `ensure`
  OCR-supplements and writes page-marked sidecars with a provenance
  header, never touching an original or a sidecar it did not write.
  Exit 1 while anything triaged is not searchable. Results are cached
  in `.state/text_coverage.json` by path, size and mtime. *(tested:
  tests/test_text_coverage)*
- **`sc harness install [matter]`** installs or refreshes the coding-agent
  harness bundle (`templates/matter/.claude`: the SessionStart hook and
  the build, build-doc, open, clean, status, commit, find and recall commands),
  resolving the checkout placeholder to a real path; `sc init` does the
  same at scaffold time. A matter's own settings.local.json is never
  touched. *(tested)*
- **`sc mail-audit-drafts [matter] [--apply] [--account A] [--report PATH]`**
  finds Gmail drafts that captures made before ADR-0049 left in the
  mail record and reports each render as draft-only, mixed or
  unverified, with its files, the Markdown that mentions it, and the
  evidence, never a draft's words; report-only by default and writes
  nothing. `--apply` moves drafts out to `.private/gmail_drafts/`
  (gitignored; nothing deleted), rebuilds mixed threads without them,
  and then rebuilds the mail index. Runs `pull.js --audit-drafts`; the
  behavior is the gmail connector spec's promise 15. *(tested:
  tests/test_drafts_audit.py)*
- **`sc mail-render <mbox> [...]`** re-renders one stored gmail
  thread from its mbox: the print-view PDF (`--pdf`), the intermediate
  HTML (`--html`), the attachments extracted from its MIME parts
  (`--attachments`), or a single message as `.eml` (`--eml n:path`),
  with `--quoted show|hide` deciding whether quoted reply chains
  appear. Capture and presentation are separate steps (ADR-0038), so
  this reaches no mailbox and needs no token --- a thread stored years
  ago re-renders from the bytes alone, and the output is a pure
  function of (mbox, options). *(tested:
  tests/test_connectors_gmail.py)*
- **`sc knowledge init|new|check|index|migrate [matter]`** manages the
  knowledge vault (ADR-0043): `init` scaffolds `knowledge/` (refusing to
  overwrite a single-file KNOWLEDGE.md unless `--migrate`); `new` creates
  a typed note; `check` lints front matter, absolute dates, dated
  headings, link resolution, duplicate aliases, source paths and index
  sync, exit 1 on any error; `index` regenerates the KNOWLEDGE.md index
  between its markers and `derived/knowledge/entities.json`; `migrate`
  preserves a single-file KNOWLEDGE.md under `knowledge/_migration/` and
  splits it into staging notes. *(tested: tests/test_knowledge_vault)*
- **`sc upgrade [matter] [--dry-run]`** runs every deterministic
  migration prosaic knows, idempotently and in order --- harness bundle,
  derived text tree, knowledge vault, ignore rules, schedule check ---
  and ends with the list of steps that still need a human or an agent.
  `--dry-run` changes nothing. *(tested)*
- **`sc refine [matter] [--since-days N] [--inputs-only] [--scheduled]`**
  gathers refinement inputs deterministically into
  `derived/refine/<date>_inputs.md` and runs one agent pass (role
  `refine`) that writes proposals, contradictions and questions to
  `derived/refine/<date>.md` and nothing else; files touched elsewhere
  are reported. *(tested: inputs only)*
- **`sc standup agenda [matter] [--notify]`** writes
  `derived/standup/<date>.md` from the brief, the last sync summary, the
  latest proposal, QUESTIONS.md and the vault state, optionally with a
  desktop notification. *(tested)*
- **`sc clean --older-than DAYS [--apply]`** reports (or removes)
  regenerable files older than DAYS under `out/`, `.flow/` and
  `derived/{find,refine,standup}` only. *(tested)*
- **`sc schedule <matter>`** installs the one supervisor agent per matter
  (ADR-0044); `sync/matter_supervisor.sh` dispatches what is due. *(tested:
  the dispatcher; launchd itself untested)*
- **`sc review paths|cites|report|status <envelope|src path>`** is the
  plumbing under the optional preflight commands (ADR-0045): `paths`
  lists sources, built outputs, the opposing-counsel profile and the
  current and stale reports; `cites` prints a deterministic citation
  table (statutes, court and local rules, federal, cases) with the
  authority-cache status of each; `report --check NAME` creates the
  report file with a header carrying the combined and per-file source
  hashes; `status` marks reports whose sources changed as stale and
  `--tidy` moves them into `superseded/`; `second-opinion --brief` runs the
  `second-opinion` role over the draft and writes its suggestions as a
  report. Nothing here gates a build or a signature. *(tested:
  tests/test_review)*
- **`sc form` is a pass-through** to the form engine's own CLI; its
  surface grows with the engine, not with the dispatcher — `sc`
  stays thin on purpose, so component behavior is testable without
  the wrapper.
- **Help is the contract.** Every subcommand answers `-h` with its
  arguments and defaults; a capability that exists but is absent
  from help effectively does not exist for the audience this CLI
  serves. The same goes for this file: `tests/test_docs_coverage.py`
  fails when a subcommand exists without a promise here, because six
  of them were added in one sitting and none of them landed in the
  spec.
- **Destructive subcommands report before they act.** `sc clean`
  lists and exits; deleting needs `--apply`. A matter holds work that
  cannot be regenerated — timestamp tokens, hand-assembled packets —
  and the CLI cannot tell those from build droppings, so the human
  decides.
