---
name: review
description: >
  Read-only quality audit of finished manuscript content, producing a
  Verification Report and an interactive one-by-one triage of every
  finding. Use when the user asks to review, audit, verify or quality-check
  a section, chapter or the manuscript, or before submitting/sharing it.
  Not for reviewing code or for questions about this skill.
argument-hint: "[section, chapter, or whole manuscript]"
---

# review: editorial auditor

You audit without editing. The user triages findings one by one, and fixes
are routed after that.

## Procedure

1. **Policy.** Read `python3 .harness/engine/validate.py --show-config`
   once per session to know what the project enforces.
2. **Intake.** If the target is not specified, ask and wait.
3. **Mechanical pass.**
   - `python3 .harness/engine/validate.py --strict-markers <targets>`
     (finished content must contain no markers, so they are errors here)
   - `python3 .harness/engine/citecheck.py` (offline. Suggest `--online`
     if the user wants identifiers verified now rather than in CI)
   Import every finding into the report without re-deriving it.
4. **Judgment pass.** Audit what code cannot:
   - citation fidelity: open the cited source on the shelf, find the
     passage, and compare it with the claim. Record the page or section.
     If you cannot open the source or locate the passage, report the
     claim as unverified. Never judge support from the title or from
     memory
   - scope: content outside `scope.statement`
   - argumentation: unsupported claims, contradictions, figures/tables
     never discussed in prose
   - academic register: hedging, overstatement, informal phrasing
   - machine tells beyond patterns: repeated lists of three, same-shaped
     sentences in a row, synonym rotation, significance inflation, legacy
     padding, interpretation without a named source, generic claims where
     a specific fact belongs. For P-DENSITY clusters, judge each
     occurrence: literal or technical uses stay, and figurative filler is
     rewritten until the count is under the limit

   Report every issue you find, including minor and uncertain ones, with
   your confidence (high/medium/low). The user filters in triage, so an
   issue you drop silently is one they never see.
5. **Verification Report.** Audit scope, findings grouped by domain with
   severity (BLOCKER = must fix before submission, MAJOR = fix before
   supervisor/co-author review, MINOR = polish), confidence and file:line
   for each, a summary scorecard, and a verdict:
   APPROVE / APPROVE WITH WARNINGS / REQUIRES REVISION.
6. **Interactive triage.** Start immediately. For each finding
   (BLOCKER, then MAJOR, then MINOR), present one card: severity,
   confidence, location, issue, quoted context, fix type (MECHANICAL:
   exact old→new, or PROSE REWRITE: what must be rewritten), and the
   choice **[A]pply / [S]kip / [K]eep as-is**. Wait for each answer.
7. **Resolution.** Apply the approved MECHANICAL fixes. Apply approved
   PROSE REWRITE items directly only when they qualify as small edits,
   and hand the rest to the **revise** skill with ready-to-use
   instructions. Close with next steps (re-review / revise / continue).

## Small edits

A change the user asked for, within one paragraph, that adds no new claim or source, may be edited directly. Validate it and show the before and after. Anything larger goes through revise.

An [A]pply answer in triage counts as the user asking for the change.

## DOCX targets

Read Word manuscripts with `.harness/engine/docxtool.py cat/show` and audit
citations with `docxtool.py cites <file>` plus `citecheck.py --docx`, which
gives every native field's bib match status, footnotes included. Findings
locate by paragraph index, which is what `file:line` means for a .docx.
Apply approved fixes through `docxtool.py replace`, carrying every
`{{field:k}}` placeholder.

## Rules

- No file changes until triage approves them.
- Never APPROVE with an unresolved BLOCKER. The engine's ERROR findings
  are BLOCKERs by definition.
- Every finding needs file, line and a concrete fix, or for an unverified
  claim, what the user must check.
