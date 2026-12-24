"""Uncommitted changes in the working tree, shared by the hooks.

snapshot() before and after a shell command shows which files the command
touched, whatever program did the writing.
"""
import os
import subprocess

RUNTIME_CACHE = ".harness/cache/"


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
        paths = [entry[3:]]
        if "R" in entry[:2] or "C" in entry[:2]:
            old = next(fields, None)
            if old and "R" in entry[:2]:
                paths.append(old)
        files += [p for p in paths if not p.startswith(RUNTIME_CACHE)]
    return files


def snapshot(root):
    """{path: [mtime, size]} for changed files, None when deleted."""
    snap = {}
    for f in changed_files(root):
        try:
            st = os.lstat(os.path.join(root, f))
            snap[f] = [st.st_mtime_ns, st.st_size]
        except OSError:
            snap[f] = None
    return snap


def snapshot_path(root, tool_use_id):
    safe = "".join(c for c in str(tool_use_id) if c.isalnum() or c in "-_")
    return os.path.join(root, RUNTIME_CACHE, f"bash-{safe}.json")
