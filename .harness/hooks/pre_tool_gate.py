#!/usr/bin/env python3
"""PreToolUse gate — config-driven. Reads the harness config:
  git.require_feature_branch / protected_branches / forbid_bulk_add /
  block_commit_on_protected, protected_paths.deny / confirm / override_env.
Blocks with exit 2 (stderr fed back to Claude); 'confirm' paths emit
permissionDecision: ask. A config that cannot be parsed closes the gate:
only edits inside harness/ pass, so the config can be repaired.
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "engine"))
from validate import repo_root, try_load_config, relpath, norm  # noqa: E402
from shellscan import (ShellParseError, git_subcommand,  # noqa: E402
                       invocations, scan)
from worktree import snapshot, snapshot_path  # noqa: E402

# Used only when the shell scanner cannot parse a command:
RAW_BULK_ADD = re.compile(r"\bgit\s+add\s+(\.|-A\b|--all\b)")
RAW_COMMIT = re.compile(r"\bgit\s+commit\b")
RAW_FETCH = re.compile(r"\b(curl|wget|httpie|http)\s")
RAW_WRITE = re.compile(
    r"\bsed\s+(-\w*\s+)*-i|\btee\b|>>|(?<![<>=])>(?!&)|\bmv\b|"
    r"\brm\b|\bcp\b|\btruncate\b|"
    r"docxtool\.py['\"]?\s+(replace|insert|delete|add-cite|new)\b|"
    r"\bzip\b|\bunzip\s+(-\w*\s+)*-\w*o")

WRITERS = {"tee", "mv", "rm", "cp", "truncate", "zip"}
FETCHERS = {"curl", "wget", "httpie", "http"}
DOCX_WRITES = {"replace", "insert", "delete", "add-cite", "new"}


def branch(root):
    try:
        return subprocess.run(["git", "-C", root, "branch", "--show-current"],
                              capture_output=True, text=True,
                              timeout=10).stdout.strip()
    except Exception:
        return ""


def is_this_repo(root, cwd, cdir):
    """False when `git -C <dir>` points at some other repository."""
    if not cdir:
        return True
    try:
        top = subprocess.run(
            ["git", "-C", os.path.join(cwd, os.path.expanduser(cdir)),
             "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return True
    return not top or os.path.realpath(top) == os.path.realpath(root)


def is_bulk_add(args):
    return any(a == "--all" or re.match(r"^-[a-zA-Z]*A", a)
               or a in ("*", ":/") or os.path.normpath(a) == "."
               for a in args)


def writes_files(argv):
    name = os.path.basename(argv[0])
    if name in WRITERS:
        return True
    if name == "sed":
        return any(re.match(r"^(-[a-zA-Z]*i|--in-place)", a)
                   for a in argv[1:])
    if name == "unzip":
        return any(re.match(r"^-[a-zA-Z]*o", a) for a in argv[1:])
    if name == "find":
        return "-delete" in argv
    for k, a in enumerate(argv[:-1]):
        if os.path.basename(a) == "docxtool.py":
            return argv[k + 1] in DOCX_WRITES
    return False


def inspect(cmd, root, cwd):
    """What a shell command does: {bulk_add, commit, fetch, write}."""
    try:
        commands = scan(cmd)
    except ShellParseError:
        return {"bulk_add": bool(RAW_BULK_ADD.search(cmd)),
                "commit": bool(RAW_COMMIT.search(cmd)),
                "fetch": bool(RAW_FETCH.search(cmd)),
                "write": bool(RAW_WRITE.search(cmd))}
    found = dict.fromkeys(("bulk_add", "commit", "fetch", "write"), False)
    for argv, redirected in commands:
        found["write"] |= redirected
        for inv in invocations(argv):
            if not inv:
                continue
            name = os.path.basename(inv[0])
            found["write"] |= writes_files(inv)
            found["fetch"] |= name in FETCHERS
            if name == "git":
                sub, args, cdir = git_subcommand(inv)
                if sub == "add" and is_bulk_add(args):
                    found["bulk_add"] |= is_this_repo(root, cwd, cdir)
                elif sub == "commit":
                    found["commit"] |= is_this_repo(root, cwd, cdir)
    return found


def record_tree(root, tool_use_id):
    """Save the working tree state for post_bash_check.py. Best effort:
    without it, the turn-end gate still checks the result."""
    try:
        path = snapshot_path(root, tool_use_id)
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        for name in os.listdir(folder):  # left by interrupted commands
            old = os.path.join(folder, name)
            if name.startswith("bash-") and \
                    time.time() - os.path.getmtime(old) > 86400:
                os.remove(old)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(snapshot(root), f)
    except Exception:
        pass


def in_project(root, path):
    try:
        ap_, rt = os.path.abspath(path), os.path.abspath(root)
        return os.path.commonpath([ap_, rt]) == rt
    except ValueError:
        return False


def deny(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def ask(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": reason}}))
    sys.exit(0)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    root = repo_root()
    cfg, err = try_load_config(root)
    if err:
        ti = data.get("tool_input", {}) or {}
        path = ti.get("file_path") or ti.get("notebook_path") or ""
        if path and (not in_project(root, path) or relpath(root, path)
                     .startswith(("harness/", "harness.json"))):
            sys.exit(0)
        deny("BLOCKED by harness: the config cannot be read, so no rule can "
             "be checked. Repair it first with Edit or Write (only harness/ "
             f"is open until then).\n{err}")
    if cfg is None:
        sys.exit(0)

    git = cfg.get("git", {})
    pp = cfg.get("protected_paths", {})
    prot = git.get("protected_branches", ["main", "master"])
    tool = data.get("tool_name", "")
    ti = data.get("tool_input", {}) or {}

    # WEB GATE — references-first policy: no silent internet access
    wg = cfg.get("enforcement", {}).get("web_gate", {})
    if tool in ("WebFetch", "WebSearch"):
        mode = wg.get("mode", "ask")
        if mode == "deny":
            deny("BLOCKED by harness (web_gate: deny): internet access is "
                 "disabled. Work from the local shelf (references/). If it "
                 "is insufficient, tell the user which claims lack sources "
                 "and ask them to change web_gate.mode or add sources.")
        if mode == "ask":
            ask("References-first policy: web access is only for reference "
                "DISCOVERY after the local shelf (references/) is "
                "insufficient. Found references may only be SUGGESTED — "
                "the user downloads them into references/ before they can "
                "be cited. Approve this web request?")
        sys.exit(0)

    if tool == "Bash":
        cmd = ti.get("command", "")
        does = inspect(cmd, root, data.get("cwd") or root)
        if git.get("enabled", True):
            if git.get("forbid_bulk_add", True) and does["bulk_add"]:
                deny("BLOCKED by harness (git.forbid_bulk_add): stage files "
                     "explicitly — git add <file> <file> ...")
            if git.get("block_commit_on_protected", True) and \
                    does["commit"] and branch(root) in prot:
                deny(f"BLOCKED by harness: committing on '{branch(root)}' is "
                     "forbidden. Create a branch: git checkout -b "
                     f"{'|'.join(git.get('branch_prefixes', ['feat/']))}<topic>")

        # Web gate also covers shell fetchers
        if wg.get("block_bash_fetch", True) and does["fetch"]:
            deny("BLOCKED by harness (web_gate): shell downloads bypass "
                 "the references-first gate. Use the WebFetch/WebSearch "
                 "tools (which ask the user) or have the user download "
                 "sources into references/ themselves.")

        # Bash mutation guard — closes the shell bypass around Edit/Write.
        # docxtool mutating commands and raw zip surgery count as writes:
        # the branch gate and protected paths apply to .docx edits too.
        bg = cfg.get("enforcement", {}).get("bash_guard", {})
        if bg.get("enabled", True) and does["write"]:
            if os.environ.get(pp.get("override_env", "ALLOW_PROTECTED")) != "1":
                for d in pp.get("deny", []):
                    if norm(d).rstrip("/") in cmd:
                        deny(f"BLOCKED by harness (bash_guard): this command "
                             f"can write and mentions protected path '{d}'. "
                             "Protected paths must not be modified — not via "
                             "the shell either.")
            if git.get("enabled", True) and \
                    git.get("require_feature_branch", True) and \
                    branch(root) in prot:
                deny(f"BLOCKED by harness (bash_guard): file-writing shell "
                     f"command while on '{branch(root)}'. Create a feature "
                     "branch first (git checkout -b <prefix><topic>) — the "
                     "branch gate applies to bash edits too.")
        if bg.get("enabled", True) and data.get("tool_use_id"):
            record_tree(root, data["tool_use_id"])
        sys.exit(0)

    path = ti.get("file_path") or ti.get("notebook_path") or ""
    if not path:
        sys.exit(0)
    if not in_project(root, path):
        sys.exit(0)
    rel = relpath(root, path)

    # .docx is a zip of XML — Edit/Write would corrupt it. All docx
    # editing goes through the engine CLI, which self-gates/validates.
    if tool in ("Edit", "Write", "NotebookEdit") and \
            rel.lower().endswith(".docx") and \
            cfg.get("formats", {}).get("docx", False):
        deny("BLOCKED by harness: .docx is a binary format — Edit/Write "
             "would corrupt it. Use the docx CLI instead:\n"
             "  python3 .harness/engine/docxtool.py cat|show|outline|cites|"
             "replace|insert|delete|add-cite|new ...\n"
             "(replace preserves citation fields via {{field:k}} "
             "placeholders — run 'show' first.)")

    if os.environ.get(pp.get("override_env", "ALLOW_PROTECTED")) != "1":
        for d in pp.get("deny", []):
            if rel.startswith(norm(d)):
                deny(f"BLOCKED by harness (protected_paths.deny): '{d}' must "
                     "not be modified. If the user explicitly asked, rerun "
                     f"with {pp.get('override_env', 'ALLOW_PROTECTED')}=1.")

    exempt = any(rel.startswith(norm(x)) for x in
                 git.get("exempt_paths", []))
    if git.get("enabled", True) and git.get("require_feature_branch", True) \
            and not exempt:
        b = branch(root)
        if b in prot:
            deny(f"BLOCKED by harness (git.require_feature_branch): you are "
                 f"on '{b}'. Run git checkout -b <prefix><topic> first "
                 f"(prefixes: {git.get('branch_prefixes', [])}), then retry.")

    for c in pp.get("confirm", []):
        if rel == norm(c) or rel.startswith(norm(c).rstrip("/") + "/"):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason":
                    f"harness: '{c}' is a confirm-path — verify the user "
                    "explicitly requested this change."}}))
            sys.exit(0)
    sys.exit(0)


if __name__ == "__main__":
    main()
