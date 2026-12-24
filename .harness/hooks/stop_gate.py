#!/usr/bin/env python3
"""Stop hook — turn-end gate.

Hard part (enforcement.stop_gate.block_on_validation_errors): if any
modified/untracked manuscript file has validator ERRORs when Claude tries
to end its turn, BLOCK (exit 2) and feed the findings back. This catches
anything that slipped past per-edit validation (e.g. shell edits).

The gate blocks once per stop. If errors remain when Claude stops again,
the turn ends (blocking forever would deadlock) and the user is told what
is still wrong; pre-commit and CI keep refusing it.

Soft part: non-blocking reminder when the tree is dirty (commit protocol).
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = os.path.join(os.path.dirname(HERE), "engine")
sys.path.insert(0, ENGINE)
from validate import repo_root, try_load_config  # noqa: E402

CHECKABLE = (".tex", ".md", ".qmd", ".Rmd", ".bib", ".docx")


def changed_files(root):
    """Every changed path, new directories expanded to their files. With
    -z, a rename or copy is followed by a second field: the old path."""
    raw = subprocess.run(
        ["git", "-C", root, "status", "--porcelain", "-z",
         "--untracked-files=all"],
        capture_output=True, text=True, timeout=30, check=True).stdout
    fields = iter(raw.split("\0"))
    files = []
    for entry in fields:
        if not entry:
            continue
        files.append(entry[3:])
        if "R" in entry[:2] or "C" in entry[:2]:
            next(fields, None)
    return files


def notify(msg):
    print(json.dumps({"systemMessage": msg}))
    sys.exit(0)


def main():
    root = repo_root()
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    second_stop = bool(data.get("stop_hook_active"))

    def block(msg):
        if second_stop:
            notify("harness: the turn ended with unresolved problems.\n" + msg)
        print(msg, file=sys.stderr)
        sys.exit(2)

    cfg, err = try_load_config(root)
    if err:
        block(f"Turn-end gate: the harness config cannot be read.\n{err}")
    if cfg is None or not cfg.get("git", {}).get("enabled", True):
        sys.exit(0)
    try:
        files = changed_files(root)
        branch = subprocess.run(
            ["git", "-C", root, "branch", "--show-current"],
            capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        sys.exit(0)
    if not files:
        sys.exit(0)

    checkable = [os.path.join(root, f) for f in files
                 if f.endswith(CHECKABLE)]
    sg = cfg.get("enforcement", {}).get("stop_gate", {})
    if sg.get("block_on_validation_errors", True) and checkable:
        r = subprocess.run(
            [sys.executable, os.path.join(ENGINE, "validate.py")] + checkable,
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            block("Turn-end gate: modified manuscript files still have "
                  "validator ERRORs. Fix them before finishing:\n"
                  + (r.stdout or "") + (r.stderr or ""))
    if second_stop:
        sys.exit(0)

    trailer = cfg.get("git", {}).get("commit_trailer", "")
    notify(f"harness: {len(files)} uncommitted change(s) on '{branch}'. "
           "Stage explicitly, commit"
           + (f" with trailer '{trailer}'" if trailer else "")
           + ", and push before ending the session.")


if __name__ == "__main__":
    main()
