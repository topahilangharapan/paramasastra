#!/usr/bin/env python3
"""PostToolUse / PostToolUseFailure for Bash — check what a command wrote.

pre_tool_gate.py judges a command by its text, which cannot reveal what a
script does (python3 -c, make, node). It also records the working tree
before the command. This hook compares the tree afterwards and applies the
same rules to the files that changed: protected paths, the branch gate and
the validator. A failed command is checked too, since it may have written
files before failing.

The change has already happened, so exit 2 reports it to Claude. The hook
never reverts anything: the file may hold work the user wants.
Honours enforcement.bash_guard.enabled.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
sys.path.insert(0, ENGINE)
from validate import repo_root, try_load_config, norm  # noqa: E402
from worktree import snapshot, snapshot_path  # noqa: E402


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    root = repo_root()
    path = snapshot_path(root, data.get("tool_use_id", ""))
    try:
        with open(path, encoding="utf-8") as f:
            before = json.load(f)
        os.remove(path)
        after = snapshot(root)
    except Exception:
        sys.exit(0)  # no baseline: the turn-end gate still checks the tree

    touched = [f for f in after if f not in before or before[f] != after[f]]
    if not touched:
        sys.exit(0)
    cfg, err = try_load_config(root)
    if err:
        print("The harness config can no longer be read after this command. "
              f"Repair it before anything else:\n{err}", file=sys.stderr)
        sys.exit(2)
    if cfg is None or not cfg.get("enforcement", {}) \
            .get("bash_guard", {}).get("enabled", True):
        sys.exit(0)

    problems = []
    pp, git = cfg.get("protected_paths", {}), cfg.get("git", {})
    protected = []
    if os.environ.get(pp.get("override_env", "ALLOW_PROTECTED")) != "1":
        protected = [f for f in touched
                     if any(f.startswith(norm(d)) for d in pp.get("deny", []))]
    if protected:
        problems.append("Protected paths were modified: "
                        + ", ".join(protected))

    if git.get("enabled", True) and git.get("require_feature_branch", True):
        branch = subprocess.run(
            ["git", "-C", root, "branch", "--show-current"],
            capture_output=True, text=True, timeout=10).stdout.strip()
        governed = [f for f in touched if not any(
            f.startswith(norm(x)) for x in git.get("exempt_paths", []))]
        if branch in git.get("protected_branches", []) and governed:
            problems.append(f"Files were changed on protected branch "
                            f"'{branch}': " + ", ".join(governed))

    check = [os.path.join(root, f) for f in touched
             if after[f] is not None and f not in protected]
    if check:
        r = subprocess.run(
            [sys.executable, os.path.join(ENGINE, "validate.py")] + check,
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            problems.append("Validation failed. Fix every [ERROR]:\n"
                            + (r.stdout or "") + (r.stderr or ""))
    if problems:
        print("harness: the command you just ran broke a rule.\n"
              + "\n".join(problems)
              + "\nFor a protected path or branch, tell the user what "
              "changed and ask how to proceed. Do not discard changes you "
              "did not make.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
