---
name: update-harness
description: >
  Update, extend, tune, or refactor the Paramasastra harness itself — its rules,
  config fragments, enforcement wiring, hooks, docs, or this skill. Use when
  the user says "update the harness", "add a rule", "change the policy",
  "tune enforcement", "loosen/tighten a check", or asks why the harness
  blocked something and wants it changed.
argument-hint: "[rule or behavior to change]"
---

# Updating the Paramasastra harness

You are modifying the enforcement system itself. The doctor
(`.harness/engine/doctor.py`) blocks any harness edit that leaves the
system inconsistent. The order below produces changes that pass it.

## The harness surface

| Part | Location | Role |
|---|---|---|
| Policy | `harness/` fragments + `harness/presets/` + `harness/rules.d/` | WHAT is enforced (the only place rules live) |
| Engine | `.harness/engine/validate.py`, `.harness/engine/citecheck.py`, `.harness/engine/doctor.py` | HOW rules are checked (generic; changes rarely) |
| Shell scanner | `.harness/engine/shellscan.py` | What a Bash command would run, for the pre-tool gate |
| Working tree | `.harness/engine/worktree.py` | Which files changed, for the turn-end and after-Bash checks |
| Self-test | `.harness/engine/selftest.py` | Proves that rules, hooks and pre-commit block what they should and pass what they should |
| Docx engine | `.harness/engine/ooxml.py` (parser), `.harness/engine/docxtool.py` (edit CLI), `harness/65-docx.json` (policy) | .docx manuscripts: extraction, editing, citation-field policy |
| Claude hooks | `.harness/hooks/` + `.harness/claude-settings-hooks.json` | Enforcement at tool-call time |
| Git gate | `.githooks/pre-commit` | Enforcement at commit time |
| CI | `.github/workflows/harness.yml` | Enforcement at push/PR time |
| Installer | `scripts/install-harness.sh` | Wires hooks into `.claude/settings.json`, copies skills to `.claude/skills/` |
| Docs | `README.md`, `CLAUDE.md`, `harness/rules.d/README.md`, this skill | Must never go stale (doctor D-DOCPATH/D-DOCID) |

## Decision ladder — always prefer the highest rung

1. **Rule change** (new/changed/removed rule, severity, word list, path,
   scope keyword): edit JSON only. New rules go in `harness/rules.d/`;
   knob changes go in the owning fragment; shared lists in
   `harness/presets/`. NEVER implement a rule in Python if JSON can
   express it.
2. **Enforcement change** (when/where checks run): edit
   `harness/90-enforcement.json`. Only if a genuinely new check *kind* is
   needed, add a case arm in `.githooks/pre-commit` AND document the new
   id in `README.md` (doctor D-CHECKID/D-DOCID enforce this pairing).
3. **Engine change** (new rule *family* JSON can't express): extend
   `.harness/engine/validate.py`, expose it as config, add it to the
   relevant fragment, add a self-test case, document it.
4. **Hook or skill change**: edit `.harness/hooks/*`,
   `.harness/claude-settings-hooks.json` or `.harness/skills/*`. The
   copies under `.claude/` are generated, so never edit them directly.
   Tell the user to re-run `scripts/install-harness.sh` (doctor D-STALE
   detects drift). A hook change needs a gate case in the self-test, with
   one command that must be blocked and one that must pass.

## Mandatory procedure

1. Read the current policy: `python3 .harness/engine/validate.py --show-config`
2. Make the change at the highest possible rung of the ladder.
3. Lint: `python3 .harness/engine/validate.py --check-config`
4. **Update every doc that mentions the changed behavior** — `README.md`,
   `CLAUDE.md`, `harness/rules.d/README.md`, and this skill if the
   surface table or ladder changed. Stale docs are a BLOCKING doctor error.
5. Prove behavior with a fixture: create a throwaway file that violates
   the new/changed rule, run `python3 .harness/engine/validate.py <file>`,
   confirm the expected finding, delete the fixture. For engine, hook or
   pre-commit changes, run `python3 .harness/engine/selftest.py`.
6. Run the doctor and fix everything it reports:
   `python3 .harness/engine/doctor.py`
7. If hooks or skills changed: remind the user to re-run
   `bash scripts/install-harness.sh` and restart their Claude Code session.

## Hard constraints

- Never deliver a harness change while `doctor.py` or `selftest.py`
  exits non-zero, and never disable a check to make it pass.
- Policy lives ONLY in `harness/` — never hardcode a rule value in the
  engine or hooks.
- Loosening enforcement (removing checks, lowering severities, adding
  protected-path overrides) requires the user's explicit confirmation —
  restate what protection is being removed before doing it.
