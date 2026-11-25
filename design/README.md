# design/ — how it's built, and why

Where `specs/` states what each component must accomplish, this
directory records the *decisions* that shaped how it does so:
lightweight **Architecture Decision Records** (ADRs). The goal is
coherence — a place where a change that cuts across components gets
checked against the reasoning that produced the current seams, so the
project accretes decisions instead of middleware.

## Rules

- One decision per file, numbered, never edited after acceptance —
  supersede with a new ADR that links back.
- Format: **Context** (the forces), **Decision** (one paragraph),
  **Consequences** (what gets easier, what gets harder, what we gave
  up). Alternatives considered get a sentence each, not an essay.
- Write the ADR when the decision is made, not after the code works.
  An unrecorded decision is a future argument.
- If implementing something requires violating an accepted ADR, stop
  and write the superseding ADR first.

## Index

- [0001](adr/0001-plain-files-over-database.md) Plain files over a database
- [0002](adr/0002-polyglot-python-node.md) Polyglot Python + Node, thin CLI
- [0003](adr/0003-connector-contract.md) Connectors as processes with a NEW-line protocol
- [0004](adr/0004-launchd-with-fda-shim.md) launchd + compiled FDA shim for scheduling on macOS
- [0005](adr/0005-headless-claude-triage.md) AI triage as a headless Claude Code session
- [0006](adr/0006-forms-as-descriptors.md) JC forms as YAML descriptors, one engine
- [0007](adr/0007-mc025-overflow.md) Overflow spills to MC-025, never shrinks below legibility
- [0008](adr/0008-pytest-plus-llm-judge.md) pytest + in-house LLM judge for the test harness
- [0009](adr/0009-tiered-nonblocking-testing.md) Tiered nonblocking testing with delegated cheap-model runs
- [0010](adr/0010-no-buried-magic.md) No buried magic; extraction where it pays
- [0011](adr/0011-directory-policy-single-owner.md) One owner for directory policy, asked over a process boundary
- [0012](adr/0012-credential-reference-not-store.md) A matter names a credential, not a credential store
- [0013](adr/0013-system-dependencies-declared-once.md) System dependencies declared in a manifest; the image is built from it
- [0014](adr/0014-docket-shaped-commits.md) Docket-shaped commits, and what an agent may commit
- [0015](adr/0015-unfiled-documents-announce-themselves.md) An unfiled document says so on every page
- [0016](adr/0016-every-matter-has-a-backup-upstream.md) Every matter has a backup upstream; the default is a local bare repo
- [0017](adr/0017-banner-stamps-the-whole-packet.md) The draft banner stamps the whole packet, in a reclaimed band
- [0018](adr/0018-form-attachments-are-not-pleadings.md) A form attachment is not a pleading, and the build enforces it
- [0019](adr/0019-one-system-not-two.md) One system, not two: the typed library is removed
- [0020](adr/0020-agent-harness-agnostic.md) One agent-CLI seam; contracts named AGENTS.md
- [0021](adr/0021-skills-as-capability-packaging.md) Skills: capability packaging for agents, one SKILL.md each
- [0022](adr/0022-paper-anchored-attestation.md) Paper-anchored attestation: pinned keys, dual hashes, a signed manifest
- [0023](adr/0023-esignature-behind-one-interface.md) E-signature through DocuSeal, cloud or self-hosted behind one interface
- [0024](adr/0024-files-first-flows.md) Judgment work as files-first flows; build work stays in Make
- [0025](adr/0025-estate-pack.md) An estate pack: plain-document instruments on the attestation protocol
- [0026](adr/0026-barcodes-and-verbatim-blocks.md) Barcodes at physical module size; verbatim fixed-width blocks
- [0027](adr/0027-styled-signblocks-esign-fields.md) Styled signature blocks; instruments carry their e-sign fields
- [0028](adr/0028-estate-share-folder.md) Estate matters publish a share folder: destination, never source
- [0029](adr/0029-skill-granularity.md) Skill granularity: split by co-activation, demote by layer
- [0030](adr/0030-ron-through-proof.md) RON through Proof; parallel clients, not an e-sign abstraction
- [0031](adr/0031-matter-held-configuration.md) Matters own their configuration; prosaic stores no state
- [0032](adr/0032-local-modules.md) Local modules: a gitignored local/ overlay for deployment-specific descriptors
- [0033](adr/0033-overlay-form-technology.md) Overlay form technology: draw, flatten, never trust AcroForm
- [0034](adr/0034-module-repos-as-submodules.md) Module repos: commit-pinned submodules under modules/
- [0035](adr/0035-front-matter-defaults.md) Front-matter defaults: box config, shadowed by matter config
- [0036](adr/0036-attest-artifacts-not-builds.md) Attest artifacts byte-for-byte; no build reproducibility
- [0037](adr/0037-no-acroform-filling.md) AcroForm filling prohibited; overlay is the only form technology
- [0038](adr/0038-raw-mail-is-the-record.md) Raw mail is the record; the print view is a rendering of it
- [0039](adr/0039-cli-first-mode-aware-builds.md) CLI-first builds: `sc` is the only build interface; freshness is mode-aware
- [0040](adr/0040-routine-operations-are-harness-commands.md) Routine operations are harness commands run on small models; sessions start from `sc brief`
- [0041](adr/0041-searchability-is-audited-not-assumed.md) Searchability is audited and repaired (`sc text audit|ensure`), never assumed; `sc find` exits 2 on any gap
- [0042](adr/0042-derived-artifacts-in-parallel-directories.md) Derived artifacts live under `derived/<kind>/` mirroring the matter, never beside originals
- [0043](adr/0043-knowledge-is-a-vault-of-notes.md) Knowledge is a vault of typed notes with front matter; Obsidian-compatible, Obsidian-optional; `sc knowledge`
- [0044](adr/0044-standby-supervisor.md) A standby supervisor per matter: inbox watcher, honest sync summaries, agent roles, nightly refine that proposes, the daily standup
- [0045](adr/0045-preflight-review-is-optional.md) Preflight review is four optional persona checks with hash-tied reports and computed staleness; never a gate
- [0046](adr/0046-overlay-is-the-only-form-technology.md) Form-layer filling removed outright; overlay is the only technology, required explicitly; text centers in its box
- [0047](adr/0047-case-names-are-italicized-or-the-build-fails.md) A roman case name in running text fails the build in every renderer; title lines and verbatim text are exempt
- [0048](adr/0048-phone-store-is-a-derived-index.md) The phone message store is a derived SQLite index of the backups, ingested incrementally by bisecting ordered files; never a record
- [0049](adr/0049-drafts-are-not-mail.md) Gmail drafts are not mail: never listed, fetched, stored, rendered, counted or reported; legacy captures are audited and moved to `.private/`, never deleted
- [0050](adr/0050-project-tools-run-through-sc.md) Project tools run through `sc` under the project environment; `sc setup`/`sc doctor`; stock programs declared; bare `python3` scripts hop into the venv
- [0051](adr/0051-entity-matter-type.md) Entity matter type: `sc init --type entity`; the record book is `assets/` in ten numbered plain-named sections, `START HERE.md` is the front page for readers without prosaic, every INDEX row carries a status
- [0052](adr/0052-entity-journal-of-acts.md) Entity journal of acts: `assets/JOURNAL.md` (formerly the matter root), one numbered dated entry per official act; append-only, amendments annotated, checked by `sc journal check` and refused at commit unless the human's `Journal-Override:` footer

Also:

- [hosted-deployment-notes.md](hosted-deployment-notes.md) — constraints a
  server-hosted deployment would have to satisfy. Not a decision; a
  record of the forces, kept so the local-first design doesn't
  foreclose it by accident.
