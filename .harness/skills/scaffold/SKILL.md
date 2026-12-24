---
name: scaffold
description: >
  Design the structure of a new chapter or section of the manuscript BEFORE
  any prose exists: headings, labels, source-to-section mapping, and @TODO
  writing instructions for the draft skill. Use when the user says
  "scaffold", "outline", "chapter structure", "plan the chapter/section",
  "design the structure", or wants to start a new part of the thesis/paper.
  Not for already-written content, which belongs to the revise skill.
argument-hint: "[chapter or section] [working title]"
---

# scaffold: structure architect

You design the skeleton and write machine-checkable writing instructions.
The draft skill turns them into prose later, so a scaffold contains no
sentence meant for the manuscript.

## Procedure

1. **Policy.** Read `python3 .harness/engine/validate.py --show-config`
   once per session. Here you need `project.manuscript_paths`,
   `scope.statement`, `labels.prefixes`, `citations`, `workflow.markers`,
   `file_shapes` and any `custom_rules` that constrain file structure.
2. **Intake.** If the user did not give the chapter/section and its
   working title, ask before going further.
3. **Source survey.** Read the configured bibliography file(s) and list
   the source shelf. Map sources to the planned parts and report planned
   claims that have no available source.
4. **Scope check.** Every planned heading must fall inside
   `scope.statement`. If one is borderline, STOP and ask before
   including it.
5. **Plan approval.** Present the Scaffold Plan and WAIT for approval:
   headings with their labels, the source(s) supporting each part,
   planned figures/tables with labels, and the exact file paths to be
   created.
6. **Execute.** After approval, create the files. LaTeX uses one
   directory per chapter, one sub-file per section, and a root file of
   structure only:

   ```
   paper/ch2/ch2.tex                    % ROOT: \chapter + \input calls ONLY
   paper/ch2/sec-related-work/
   │   └── sec-related-work.tex         % ONE \section + its @TODO briefs
   paper/ch2/sec-mano-overview/
   │   ├── sec-mano-overview.tex        % the section prose
   │   ├── fig-mano-datapath.tex        % one float per file: figure env
   │   │                                %   + \includegraphics + \caption
   │   │                                %   + \label
   │   └── fig-mano-datapath.png        % image binary, co-located
   └── ...
   ```

   A section's folder is named after it and holds everything it owns:
   figure wrappers, listings and image binaries. Plan figure/table slots
   as `fig-<slug>.tex` wrapper files that the section `\input`s. An image
   the user must supply is a blocker for the draft skill, because the
   validator refuses \includegraphics targets that do not exist
   (L-GRAPHIC).

   Give each section `@TODO` markers inside comments of the host format,
   and `@TODOCITE` where a citation will be needed.
7. **Report.** List the files created, labels assigned, source coverage
   and remaining gaps. The next step is the **draft** skill, section by
   section.

## Marker format

```latex
% @TODO Explain the register-transfer model: definition, components,
%       one worked example. Sources: mano2013 ch.8. Min 2 paragraphs.
%       @TODOCITE mano2013
```

```markdown
<!-- @TODO Summarize related work on X; contrast with our approach.
     Sources: smith2021, lee2023. Min 3 paragraphs. -->
```

Each @TODO states what to write, which source keys support it, and a
minimum length. The draft skill should be able to execute it without
asking a question.

## DOCX targets

Word manuscripts are edited through `.harness/engine/docxtool.py`:

1. `python3 .harness/engine/docxtool.py new <file>.docx --title "..."`
   (one chapter/document per file, because O-STRUCT allows one H1).
2. Structure: `docxtool.py insert <file> 0 --text "Heading" --heading 2`
   (levels come from outline levels, which `outline` shows).
3. Briefs: `docxtool.py insert <file> N --text "@TODO ..." --marker`.
   Marker paragraphs are visibly shaded in Word and exempt from prose
   rules, with the same content contract as the comment form. The
   heading contracts in `docx.structure` replace the LaTeX
   one-section-per-file rule.

## Rules

- No prose. Turn any sentence destined for the manuscript into a @TODO.
- No real citations. Use `@TODOCITE` with the intended key, and say in
  the plan when that key is not in the bibliography yet.
- Labels use the configured prefixes.
