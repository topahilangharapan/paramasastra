"""Minimal shell scanner for the pre-tool gate.

Splits a command line into the simple commands it would run, so the gate
can judge what is executed instead of matching text that merely appears
in quotes. shlex is not enough: it discards the difference between a
redirect and a quoted ">", and treats newlines as plain spaces.

This is a guard against ordinary mistakes, not a sandbox. A script passed
to an interpreter (python3 -c, node -e) is opaque to it, so
post_bash_check.py compares the working tree after every command.
"""
import os
import re

OP_CHARS = "|&;()<>\n"
REDIRECT = re.compile(r"^(&>>?|>>|>\||>&|<>|>)$")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
# Commands that run another command given in their arguments:
WRAPPERS = {"sudo", "doas", "env", "xargs", "find", "time", "nohup", "nice",
            "timeout", "command", "builtin", "exec", "stdbuf", "parallel"}
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "{", "!",
            "time"}
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*\+?=")
HARMLESS_TARGET = re.compile(r"^/dev/(null|stdout|stderr|fd/\d+)$")


class ShellParseError(ValueError):
    pass


def _closing_paren(s, i):
    """Index of the ')' closing a '(' that precedes position i."""
    depth, quote = 1, None
    while i < len(s):
        c = s[i]
        if c == "\\" and quote != "'":
            i += 2
            continue
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if not depth:
                return i
        i += 1
    raise ShellParseError("unclosed substitution")


def _tokenize(s):
    """Return (tokens, nested, heredocs). Tokens are (kind, text) with
    kind 'word' or 'op'; nested holds the source of every $(...) and
    `...`; heredocs lists (token index, body)."""
    tokens, nested, heredocs, pending = [], [], [], []
    word, i = None, 0

    def flush():
        nonlocal word
        if word is not None:
            tokens.append(("word", word))
            if len(tokens) > 1 and tokens[-2] in (("op", "<<"), ("op", "<<-")):
                pending.append((len(tokens) - 1, word))
            word = None

    def substitution(i):
        """Consume $(...) or `...` at i; return the next index or None."""
        if s.startswith("$(", i):
            end = _closing_paren(s, i + 2)
            nested.append(s[i + 2:end])
            return end + 1
        if s[i] == "`":
            end = i + 1
            while end < len(s) and s[end] != "`":
                end += 2 if s[end] == "\\" else 1
            if end >= len(s):
                raise ShellParseError("unclosed backtick")
            nested.append(s[i + 1:end])
            return end + 1
        return None

    while i < len(s):
        c = s[i]
        if c == "\\":
            if s[i + 1:i + 2] != "\n":
                word = (word or "") + s[i + 1:i + 2]
            i += 2
        elif c == "'":
            end = s.find("'", i + 1)
            if end < 0:
                raise ShellParseError("unclosed quote")
            word = (word or "") + s[i + 1:end]
            i = end + 1
        elif c == '"':
            word, i = word or "", i + 1
            while True:
                if i >= len(s):
                    raise ShellParseError("unclosed quote")
                if s[i] == '"':
                    i += 1
                    break
                if s[i] == "\\":
                    word += s[i + 1:i + 2]
                    i += 2
                    continue
                nxt = substitution(i)
                word += "$" if nxt else s[i]
                i = nxt or i + 1
        elif c == "`" or s.startswith("$(", i):
            i, word = substitution(i), (word or "") + "$"
        elif c == "#" and word is None:
            while i < len(s) and s[i] != "\n":
                i += 1
        elif c in " \t\r":
            flush()
            i += 1
        elif c in OP_CHARS:
            # '2>file': the digits are a descriptor, not an argument
            if c in "<>" and word is not None and word.isdigit():
                word = None
            flush()
            if c == "\n":
                tokens.append(("op", "\n"))
                i += 1
                for at, delim in pending:
                    body = []
                    while i < len(s):
                        end = s.find("\n", i)
                        end = len(s) if end < 0 else end
                        line, i = s[i:end], end + 1
                        if line.strip() == delim:
                            break
                        body.append(line)
                    heredocs.append((at, "\n".join(body)))
                pending.clear()
                continue
            for op in ("&>>", "<<<", "<<-", "&>", ">>", ">|", ">&", "<>",
                       "<<", "<&", "&&", "||", c):
                if s.startswith(op, i):
                    tokens.append(("op", op))
                    i += len(op)
                    break
        else:
            word = (word or "") + c
            i += 1
    flush()
    return tokens, nested, heredocs


def scan(command, _depth=0):
    """Return a list of (argv, writes) for every simple command, nested
    ones included. writes is True when output is redirected to a file.
    Raises ShellParseError when the command cannot be understood."""
    if _depth > 8:
        raise ShellParseError("nesting too deep")
    tokens, nested, heredocs = _tokenize(command)
    bodies = dict(heredocs)
    out, argv, writes, stdin, i = [], [], False, [], 0

    def close():
        nonlocal argv, writes, stdin
        while argv and (argv[0] in KEYWORDS or ASSIGNMENT.match(argv[0])):
            argv = argv[1:]
        if argv or writes:
            out.append((argv, writes))
        if argv:
            name = os.path.basename(argv[0])
            if name in SHELLS:
                nested.extend(stdin)
                for k, a in enumerate(argv[1:-1], 1):
                    if re.match(r"^-[a-z]*c$", a):
                        nested.append(argv[k + 1])
            elif name == "eval":
                nested.append(" ".join(argv[1:]))
        argv, writes, stdin = [], False, []

    while i < len(tokens):
        kind, text = tokens[i]
        if kind == "word":
            argv.append(text)
        elif REDIRECT.match(text):
            target = (tokens[i + 1][1] if i + 1 < len(tokens)
                      and tokens[i + 1][0] == "word" else None)
            if target is not None:
                i += 1
            is_dup = text == ">&" and re.match(r"^(\d+|-)$", target or "")
            if not is_dup and not HARMLESS_TARGET.match(target or ""):
                writes = True
        elif text in ("<", "<<", "<<-", "<<<", "<&"):
            # '<(' is a process substitution: leave its command to be read
            if i + 1 < len(tokens) and tokens[i + 1][0] == "word":
                i += 1
                if i in bodies:
                    stdin.append(bodies[i])
                elif text == "<<<":
                    stdin.append(tokens[i][1])
        else:
            close()
        i += 1
    close()
    for src in nested:
        out += scan(src, _depth + 1)
    return out


def invocations(argv):
    """Yield every argv that may be executed: the command itself, and for
    wrappers such as sudo or xargs each possible inner command."""
    yield argv
    if argv and os.path.basename(argv[0]) in WRAPPERS:
        for k in range(1, len(argv)):
            yield argv[k:]


def git_subcommand(argv):
    """For a git argv return (subcommand, args, -C directory or None)."""
    i, cdir = 1, None
    while i < len(argv) and argv[i].startswith("-"):
        if argv[i] == "-C" and i + 1 < len(argv):
            cdir = os.path.join(cdir or "", argv[i + 1])
        i += 2 if argv[i] in ("-C", "-c", "--git-dir", "--work-tree",
                              "--namespace") else 1
    return (argv[i] if i < len(argv) else ""), argv[i + 1:], cdir
