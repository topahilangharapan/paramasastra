#!/usr/bin/env python3
"""SessionStart and UserPromptSubmit — context generated FROM the harness
config, so it always matches the live policy.

SessionStart (startup, resume, clear, compact): the project's own values,
such as scope and allowed source types. The compact event restores them
after the conversation is summarized. General rules live in CLAUDE.md,
which Claude Code reloads by itself.

UserPromptSubmit: one line with the current branch, the only fact here
that changes during a session.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "engine"))
from validate import repo_root, try_load_config  # noqa: E402


def current_branch(root):
    try:
        return subprocess.run(
            ["git", "-C", root, "branch", "--show-current"],
            capture_output=True, text=True, timeout=5).stdout.strip() or "?"
    except Exception:
        return "?"


def branch_line(cfg, branch):
    git = cfg.get("git", {})
    line = f"harness: branch '{branch}'"
    if git.get("enabled", True) and git.get("require_feature_branch", True) \
            and branch in git.get("protected_branches", []):
        line += (" is protected. Create a feature branch before editing "
                 f"(prefixes: {', '.join(git.get('branch_prefixes', []))})")
    return line + "."


def session_digest(cfg, branch):
    git, cit = cfg.get("git", {}), cfg.get("citations", {})
    name = cfg.get("project", {}).get("name", "?")
    paths = cfg.get("project", {}).get("manuscript_paths", [])
    lines = [f"<harness-policy project='{name}'>",
             branch_line(cfg, branch),
             f"Manuscript paths: {', '.join(paths)}"]
    scope = cfg.get("scope", {}).get("statement", "").strip()
    if scope:
        lines.append(f"Research scope: {scope}")
    if git.get("enabled", True) and git.get("commit_trailer"):
        lines.append(f"Commit trailer: {git['commit_trailer']}")
    bibs = ", ".join(cit.get("bib_files", []))
    if cit.get("allowed_types"):
        lines.append(f"Bibliography: {bibs}. Allowed entry types: "
                     f"{', '.join(cit['allowed_types'])}")
    shelf = cit.get("local_sources", {})
    if shelf.get("enabled"):
        d = shelf.get("dir", "references/")
        lines.append(
            f"Source shelf: cite only sources stored in {d}, with a bib "
            "`file` field pointing there. When the shelf lacks a source, "
            "name the unsupported claims and ask before searching the web. "
            "The user downloads a suggested source before it can be cited.")
    lines += cfg.get("enforcement", {}).get("digest", {}) \
                .get("extra_lines", [])
    lines.append("</harness-policy>")
    return "\n".join(lines)


def main():
    try:
        data = json.load(sys.stdin) or {}
    except Exception:
        data = {}
    root = repo_root()
    cfg, err = try_load_config(root)
    if err:
        print("harness: the config cannot be read, so edits are blocked "
              f"until harness/ is repaired. {err}")
        return
    if cfg is None or not cfg.get("enforcement", {}).get("digest", {}) \
            .get("enabled", True):
        return
    branch = current_branch(root)
    if data.get("hook_event_name") == "SessionStart":
        print(session_digest(cfg, branch))
    else:
        print(branch_line(cfg, branch))


if __name__ == "__main__":
    main()
