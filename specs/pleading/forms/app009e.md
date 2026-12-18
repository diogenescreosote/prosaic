# Spec: APP-009E — Proof of Electronic Service (Court of Appeal)

## Purpose

APP-009E proves that a document was served electronically in a
proceeding in the Court of Appeal. Its printed notice sends the
person completing it to the Information Sheet for Proof of Service
(Court of Appeal) (form APP-009-INFO). One page: the caption, the
declarant's address and electronic service address (item 2), the
documents served by exact title (item 3), the person served with
their electronic service address and the date (item 4), and the
declaration under penalty of perjury. Service by mail or by personal
delivery is proved on APP-009 instead. It is an optional form, and a
`technology: overlay` descriptor: every value is drawn as page
content at its widget's rectangle and the output is flattened.

## Promises

1. **The output is flattened.** No AcroForm dictionary, no widget
   annotations, no interactive chrome (the Print, Save and Clear
   buttons and the gray privacy banner at the page foot are gone).
   *(tested: test_output_carries_no_form_layer)*
2. **Every value lands in the box the printed form gives it.**
   *(verified by a fill of every field's own name, rasterized and
   read; registry-wide smoke fill tested)*
3. **The declarant is whoever served, and is never assumed.** Item 1
   recites only "at least 18 years of age": the form has no
   not-a-party recital, so it does not bar a party who served
   electronically from signing. The descriptor still binds nothing
   about the declarant to the caption: `declarant_address`,
   `declarant_eservice_address` and `print_name` default to `""`, and
   the only caption bindings are the case name (`short_title`) and
   the superior court case number. *(untested; defaults are `""` and
   the agent guide carries the rule)*
4. **Signature and signature date are never machine-filled.**
   `sig_date` and `signature` default to `""` and are typed e-sign
   areas for the single party `declarant`. *(tested:
   test_mandatory_blanks_survive_a_rich_fill)*
5. **The declarant is asked to type only what was not supplied.**
   `declarant_address` and `print_name` are e-sign areas (`text`,
   `name`) carrying `unless:` on their own field name, so each drops
   out of the e-sign sidecar when the source's forms block supplies a
   value. *(verified by hand: a forms-block fill leaves `sig_date`
   and `signature` alone in the sidecar; untested)*
6. **Contradictory boxes fail the fill.** Residence and business in
   item 2a are an `at_most_one` checkbox group.
7. **The item-4 block keeps one type size.** The served person's
   name, the parties represented and the electronic service address
   share `size_group: served`.
8. **The descriptor matches the shipped blank's revision**
   (APP-009E [New January 1, 2017]). *(tested:
   test_descriptor_matches_blank)*

## Non-obvious constraints

- **The Court of Appeal case number has no caption binding.**
  `appellate_case_number` defaults to `""` and is set once the court
  has assigned a number.
- **Widget leaf names repeat**: `Text2[0]` is both the item-2b
  electronic service address and the printed name under the
  declaration; `CheckBx2[0]` is both the item-2a "business" box and
  the item-4 attachment box. Every `map:` is the full dotted path.
  The two address boxes are separate fields (`CheckBox2[0]`,
  `CheckBx2[0]`), each with on-state `/1`, not a radio pair.
- **The form's root is `APP_009E[0]`**, with an underscore, where
  APP-009's is `APP-009[0]`.
- **The signature line has no widget.** The `signature` rect is
  hand-authored on the rule right of the printed arrowhead and
  verified with `sc form preview app009e`; re-verify after any
  blank-revision bump.
- **Item 2b is not bound to the filer's e-service address.** EFS-050
  binds its counterpart to `eservice_address`; here the declarant may
  be someone other than the filer, so the field is empty unless the
  forms block supplies it.
- **The `unless:` on `declarant_address` and `print_name` reads the
  forms block and front matter only.** A value passed through
  `sc form fill --data` is drawn, yet its typed area stays in the
  sidecar. A form headed for e-signature takes those two values in
  the forms block.
- **Item 4 holds one person served.** Several persons go on an
  attachment headed "APP-009E, Item 4" with `served_in_attachment`
  checked.
