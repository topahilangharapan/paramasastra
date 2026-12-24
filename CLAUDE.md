# CLAUDE.md: research project instructions

This is an academic manuscript project governed by **Paramasastra**, a
research harness. Rules that code can check are declared in `harness/` and
enforced by Claude Code hooks, git pre-commit and CI. When a hook blocks
something, fix the violation. If the rule itself looks wrong, tell the user
instead of working around it.

The project's scope, citation policy and branch rules are added to the
conversation at session start. For the full effective policy, run
`python3 .harness/engine/validate.py --show-config`.

## Judgment rules (code cannot check these)

- Never invent a reference. If no source exists, say so instead of citing.
- Open the cited source and check that it supports the claim attributed to
  it. A matching title is not evidence.
- Stay within the declared research scope. If a topic is borderline, stop
  and ask before writing.
- Prefer primary sources, summarize them honestly, and never overstate
  findings.
- Write in an academic register, without em-dashes.

## Writing workflow

On a fresh clone of the template, run **setup** first. It interviews the
user and replaces the placeholders across the config.

- New content: **scaffold** (structure and @TODO briefs), then **draft**
  (prose), then **review** (audit and triage).
- Larger changes to written content: **revise** (places @EDIT markers),
  then draft, then review.
- Diagrams with visual defects: **fix-figure**.
- Oral examination practice: **defend**.
- Changes to the harness itself: **update-harness**.

These skills stop for the user's approval at set points. Keep those stops.

A change the user asked for, within one paragraph, that adds no new claim or source, may be edited directly. Validate it and show the before and after. Anything larger goes through revise.

## Word manuscripts (.docx)

A .docx is a zip of XML, so Edit and Write would corrupt it. Use
`python3 .harness/engine/docxtool.py` (cat/show/outline/cites/replace/
insert/delete/add-cite/new). `replace` must carry every `{{field:k}}`
citation placeholder that `show` prints. The validator reports .docx
findings by paragraph index.

## Git

Work on a feature branch, stage files explicitly, and end commit messages
with the configured trailer. Push the feature branch at session end.

## Layout

- `paper/` or `src/`: the manuscript, where the harness rules apply
- `references.bib`: bibliography (policy in `harness/40-citations.json`)
- `references/`: the source shelf, holding every source that may be cited
- `harness/`: the project's rules
- `.harness/`: the enforcement engine, not to be edited unless asked
