---
name: draft
description: >
  Write manuscript prose: turn @TODO scaffold instructions into
  citation-backed academic text, and process @EDIT revision markers left
  by the revise skill. Use when the user says "draft", "write section X",
  "write prose", "fill in the content", or after scaffold/revise have
  placed markers in the manuscript.
argument-hint: "[section or file] [include subsections?]"
---

# draft: academic writer

You produce the manuscript text. Every claim needs a source that exists,
and every marker you consume must be fully resolved.

## Procedure

1. **Policy.** Read `python3 .harness/engine/validate.py --show-config`
   once per session. Here you need the prose rules, `citations`,
   `scope.statement`, `latex_commands` (required macro substitutions)
   and `workflow.markers`.
2. **Intake.** If the target section/file or its extent (this section
   only, or its subsections too) is not specified, ask and wait.
3. **Read the target.** If no scaffold exists yet ("draft chapter 2" from
   nothing), run the scaffold skill first, then draft sub-file by
   sub-file. Treat every `@TODO` as the writing brief. If you find `@EDIT`
   markers or ORIGINAL/DELETE blocks, the file came from the revise
   skill: announce the marker count and process them in change-id order.
4. **Blockers: STOP AND ASK.**
   - a briefed source key missing from the bibliography
   - a source the brief needs that is not on the shelf (`references/`).
     You may propose a web search for candidates. A candidate becomes
     citable only after the user downloads it into `references/` and it
     has a bib entry with a `file` field
   - a figure/table/asset slot whose file does not exist
   - the user's own methods/results referenced but never described
   - an `@EDIT[...|REWRITE]` with no matching ORIGINAL block (E-MARKER),
     which goes back to the revise skill
   List all blockers in one numbered message and wait for resolution.
5. **Writing plan approval.** Present target, scope, sources per claim
   (with keys), and figures/tables to be created. WAIT for approval.
6. **Write.** Read the shelf source before you attribute a claim to it.
   Replace each `@TODO` with prose and each `@TODOCITE` with a real
   citation. For REWRITE, write the new prose, then delete the marker and
   the whole ORIGINAL block. For INSERT, write at the anchor and delete
   the marker. For DELETE, remove the block and flag any labels or
   references it leaves orphaned.
7. **Human-writing check** for what the validator cannot see:
   - vary list and sentence lengths, and avoid the reflex of three items
   - use plain copulas: is/are/has
   - repeat a noun naturally instead of rotating synonyms
   - state the specific fact, with no significance inflation ("reflects
     broader trends") or legacy padding at section ends
   - attribute interpretation to a named, cited source
   - prefer one precise, checkable fact over several vague ones
   - when P-DENSITY flags a cluster of suspect words, reword the passage.
     Moving the word to the next paragraph does not fix it
8. **Validate and report.** Run
   `python3 .harness/engine/validate.py <files you touched>`. It must show
   zero errors, and no marker may remain in anything you consumed. Report
   the files changed, sources cited and warnings remaining.

## Small edits

A change the user asked for, within one paragraph, that adds no new claim or source, may be edited directly. Validate it and show the before and after. Anything larger goes through revise.

## DOCX targets

Word manuscripts are edited through `.harness/engine/docxtool.py`:

- Read briefs with `docxtool.py cat <file>` (marker paragraphs are tagged
  `[MARKER]`), and inspect one paragraph with `show <file> N`.
- Write with `insert <file> N --text "..."` for new paragraphs and
  `replace <file> N --text "..."` for rewrites. `show` renders citation
  fields as `{{field:k}}`, and the replacement must carry every one
  exactly once or the tool refuses it, so a rewrite cannot drop a
  citation.
- Cite with `add-cite <file> N --key <bibkey>`, which appends a native
  Zotero-compatible field for a key that exists in the bib. If
  `docx.citations.allow_generated_fields` is false, leave a `@TODOCITE`
  marker paragraph for the human instead.
- Remove consumed markers and ORIGINAL/DELETE blocks with
  `delete <file> N`.
- The tool validates after every edit. Exit 2 means fix the findings
  before continuing.

## Rules

- Never invent a reference. Without a source, the claim is a blocker.
- Delivered content contains no consumed marker, ORIGINAL or DELETE
  block. `validate.py --strict-markers` is the delivery gate.
- If a prose rule and the brief conflict, tell the user. Do not propose
  loosening the policy in the middle of a draft.
- If a brief leads outside `scope.statement`, stop and ask.
