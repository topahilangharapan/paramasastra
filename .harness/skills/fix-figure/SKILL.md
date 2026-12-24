---
name: fix-figure
description: >
  Repair a figure or diagram with visual defects: overlapping labels,
  misaligned arrows, crowded elements, routing errors, clipped content.
  Builds the manuscript, renders the figure page to an image, visually
  inspects it, fixes the source, and re-verifies with a second render.
  Use when the user says "fix the figure", mentions overlap/alignment/
  layout problems in a diagram, or a figure "looks wrong" or "broken".
argument-hint: "[figure label, file, or caption] [what looks wrong]"
---

# fix-figure: render, inspect, fix

Judge the rendered output, not the source. Every fix is confirmed by
looking at a second render.

Scope: LaTeX/Markdown figure sources only. Word (.docx) drawings are not
supported in v1, so tell the user to fix those in Word directly.

## Procedure

1. **Intake.** Identify the figure by label, file path or caption text,
   and search the manuscript tree for its source file.
2. **Build.** Run `python3 .harness/engine/build.py --force`. Figure
   repair may build a manuscript that still has validation findings,
   which is the documented use of --force. The PDF lands in the newest
   `build/<timestamp>_v<N>/` folder. If `workflow.build.command` or `main`
   is unset, ask the user and save the answer to
   `harness/70-workflow.json`.
3. **Project figure rules.** If the project keeps a figure-conventions
   document (check the project docs and `harness/rules.d/`), apply it. If
   a fix reveals a gap in it, propose a rule.
4. **First render.** Find the page containing the figure, convert it to
   PNG (e.g. `pdftoppm -r 200 -f N -l N`) and VIEW the image. For a dense
   diagram, also view crops of each region at higher resolution (e.g.
   `pdftoppm -r 400 -f N -l N -x X -y Y -W W -H H`), because small gaps
   and touching lines disappear at page scale.
5. **Inspect.** Check element overlaps, label collisions and clearance,
   arrow/connector endpoints against the faces they should touch,
   crossings through element bodies, content clipped at the canvas edge,
   crowding, font-size consistency, and alignment of siblings.
6. **Diagnose and fix.** For each defect, state the cause and the exact
   source change. Change the figure source only. Global layout and margins
   affect every other page.
7. **Second render (mandatory).** Rebuild, re-render, and VIEW the page
   and the same crops again. Confirm that each defect is gone and no new
   one appeared. If problems remain, repeat for at most 3 rounds, then
   report what resists and why.
8. **Report.** Defects found, fixes applied, before/after status, and any
   proposed figure rule.

## Rules

- Never claim a figure is fixed without the second render.
- One figure per session unless the user asks for a batch.
- If the build fails for reasons unrelated to the figure, report the build
  error and leave the unrelated files alone.
