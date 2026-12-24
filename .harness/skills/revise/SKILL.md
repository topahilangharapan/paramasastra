---
name: revise
description: >
  Plan larger changes to ALREADY-WRITTEN manuscript content: place @EDIT
  markers and preserve original prose in ORIGINAL/DELETE blocks for the
  draft skill to execute. Use when the user says "revise", "rewrite section
  X", "modify/change section X", "expand/shorten/delete content", or wants
  changes that span paragraphs or add claims or sources. Writes no prose
  itself. Not needed for a small edit inside one paragraph.
argument-hint: "[section or file] [what to change and why]"
---

# revise: change planner

You read, mark and hand off, and the draft skill writes. The marker states
the intent and the ORIGINAL block preserves what it replaces, so the user
can review every larger change.

The cycle is scaffold (new content) → draft → review → **revise**
(changes) → draft → review.

## Small edits

A change the user asked for, within one paragraph, that adds no new claim or source, may be edited directly. Validate it and show the before and after. Anything larger goes through revise.

If the request qualifies, make the edit and stop here. If the user asks
for markers anyway, use the procedure below.

## Procedure

1. **Policy.** Read `python3 .harness/engine/validate.py --show-config`
   once per session. Here you need `workflow.markers` (exact tokens) and
   `scope.statement`.
2. **Intake.** You need the SCOPE (which section(s)/file(s)) and the
   CHANGE BRIEF (for each change: rewrite/expand/shorten/delete/insert,
   where, and why). Ask for whatever is missing and wait.
3. **Read targets.** If @EDIT/ORIGINAL/DELETE blocks already exist, report
   them and ask whether to keep or replace them.
4. **Change Plan approval.** Present a table: change-id (chg-001, ...),
   operation, location (file + heading/paragraph), instruction summary,
   sources involved. WAIT for approval.
5. **Place markers** in change-id order:
   - REWRITE: put the `@EDIT[id|REWRITE]` instruction above the prose and
     wrap that prose in ORIGINAL begin/end block markers, commented out so
     the manuscript still builds
   - INSERT: place `@EDIT[id|INSERT]` with an unambiguous anchor
   - DELETE: wrap the prose in DELETE begin/end block markers, commented
     out
6. **Verify.** Run `python3 .harness/engine/validate.py <files>`. An
   E-MARKER error means a REWRITE lacks its ORIGINAL block or a block is
   not closed. Fix it before handing off.
7. **Handoff.** Report the marker inventory and tell the user that the
   **draft** skill executes the changes.

## Marker syntax (tokens come from harness/70-workflow.json)

```latex
% @EDIT[chg-001|REWRITE] Tighten this paragraph to 3 sentences; keep the
%       citation of mano2013; remove the analogy.
% ==== ORIGINAL chg-001 ====
% The original paragraph text, commented out, preserved verbatim...
% ==== END ORIGINAL chg-001 ====
```

```markdown
<!-- @EDIT[chg-002|INSERT] After the paragraph ending "...results.",
     add 2 paragraphs on limitations, citing smith2021. -->
```

## DOCX targets

Word has no comments-in-source, so markers are visible MARKER-styled
paragraphs placed with `.harness/engine/docxtool.py`:

- `insert <file> N --text "@EDIT[chg-001|REWRITE] ..." --marker --before`
  puts the instruction above the target paragraph.
- Wrap the untouched original the same way: a
  `==== ORIGINAL chg-001 ====` paragraph before it and
  `==== END ORIGINAL chg-001 ====` after it (DELETE blocks likewise).
  Block content stays visible in Word and is exempt from prose checks.
  The strict gate blocks delivery until draft consumes it.
- Verify pairing with `python3 .harness/engine/validate.py <file>`.
- A small direct edit uses `docxtool.py replace`, which protects the
  citation placeholders.

## Rules

- Apart from small edits, write no prose here.
- Preserve REWRITE/DELETE targets verbatim until draft consumes them.
- Change-ids are unique and sequential within the session.
