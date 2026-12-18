# Spec: RP-003 — Transcript Request Form (Sonoma County local form)

## Purpose

RP-003 is the Superior Court of California, County of Sonoma's local
Transcript Request Form (adopted for mandatory use, effective
November 14, 2024). A party sends it to the court reporter who took
down a hearing to order a transcript: the case name and number, the
department, the reporter, the date or dates wanted, who is asking, the
nature of the proceeding and the date the transcript is needed. It is
e-mailed to the reporter, not filed. One page, ten blanks, no
checkboxes and no signature line. It is the registry's first
county-local form: domain `ca/sonoma`, id `sonoma_rp003` (the county is
in the id because local form numbers repeat from court to court). It is
a `technology: overlay` descriptor: every value is drawn as page
content and the output is flattened.

## Promises

1. **The output is flattened.** No AcroForm dictionary and no widget
   annotations survive a fill. *(tested: test_smoke_fill,
   `sc form check sonoma_rp003`)*
2. **The caption binds as on any other form.** The two halves of the
   case name bind `petitioner` and `respondent`, the case number binds
   `case_number`, and REQUESTED BY binds the filer's name and role.
   *(tested: test_smoke_fill draws the fixture case number)*
3. **What the caption cannot know is never guessed.** `department`,
   `reporter_name`, `dates_requested`, `proceedings`, `needed_by` and
   `dated` default to blank; the department of the reported hearing is
   not taken from `hearing_dept`, which names an upcoming one.
   *(untested; the defaults are `""`)*
4. **A long party name wraps instead of colliding.** Each half of the
   case name has a hand-authored `rect:` taking in the clear space
   above its rule, `fit: shrink_wrap` and `valign: bottom`, so one line
   rests on the rule and a second stacks above it, clear of the printed
   "VS." and of the instructions above. *(verified by rasterized fill)*
5. **Name and title sit over their captions.** The blank has one
   REQUESTED BY widget above two printed captions; the descriptor
   splits it into `requester_name` and `requester_title`, each with its
   own `rect:`; only the first carries the `map:`, since no two fields
   may share a widget. *(verified by rasterized fill)*
6. **No signature is placed.** The form prints no signature line; the
   descriptor declares no e-sign party, and `dated` is left for the
   human. *(tested: `sc form check sonoma_rp003` empty fill)*
7. **The descriptor matches the shipped blank's revision** (RP-003,
   Eff. 11/14/24). *(tested: test_descriptor_matches_blank)*

## Non-obvious constraints

- **One form per reporter.** The form's own instruction; when different
  reporters took different days, each gets a form listing only that
  reporter's dates. The descriptor does not enforce this.
- **Not for confidential proceedings.** The form sends those to the
  court's local form RP-002, which a judicial officer approves; RP-002
  is not in the registry.
- **The widget for the nature of the proceedings has a leading space in
  its name** (`" PX Motion PleaSentencing Trial Testimony etc"`); the
  `map:` carries it verbatim.
- **The court serves the same form at two addresses**
  (`request-transcript-rp-003.pdf` and `request-transcript-rp-003_0.pdf`,
  identical text, different bytes). The shipped blank is the `_0` file,
  the one the court's transcript page links.
- **The blank is a Word export,** not a LiveCycle form: no chrome
  buttons, no privacy banner, nothing to white out.
