#!/usr/bin/env python3
"""Paramasastra — enforcement self-test.

Proves, mechanically, that every hardcoded rule family actually blocks:
for each family, a violating fixture is validated and the expected
finding code must appear. The Claude Code hooks and the git pre-commit
gate run as real processes against a throwaway repo, checking both what
must be blocked and what must pass. If a future engine or config change silently
disables an enforcement, this test fails — in CI, on every push.

Usage: selftest.py   (exit 0 = all enforcements verified)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TEMPLATE_ROOT = os.path.dirname(os.path.dirname(HERE))

GOOD_BIB = ("@book{ok, author={A}, title={T}, publisher={P}, year={2013}, "
            "file={references/book/ok.pdf}}\n")
DOI_BIB = ("@article{smith2020, author={S}, title={Great Work}, "
           "journal={J}, doi={10.1234/xyz}, year={2020}, "
           "file={references/paper/great.pdf}}\n")


def make_docx(path, specs):
    """Materialize a .docx fixture from paragraph specs (no binary
    fixtures in git — built through ooxml.py, which also proves the
    builders round-trip through the scanner). Spec keys:
      text            paragraph text
      heading         1-3 -> HeadingN style
      zotero          {doi,title} -> complete CSL field (split runs)
      split           instrText fragmentation for zotero (default 3)
      dangling        True -> fldChar begin + instr, never closed
    """
    import ooxml
    ooxml.new_docx(path)
    doc = ooxml.load(path)
    for spec in specs:
        style = f"Heading{spec['heading']}" if spec.get("heading") else None
        p = ooxml.make_paragraph(spec.get("text", ""), style_id=style)
        if spec.get("zotero"):
            csl = json.dumps({"citationItems": [{"itemData": {
                "DOI": spec["zotero"].get("doi", ""),
                "title": spec["zotero"].get("title", "")}}]})
            for r in ooxml.csl_field_runs(csl, "(cited)",
                                          split=spec.get("split", 3)):
                p.append(r)
        if spec.get("dangling"):
            p.append(ooxml.fld_char_run("begin"))
            p.append(ooxml.instr_run(" ADDIN ZOTERO_ITEM CSL_CITATION {} "))
        doc.append_paragraph(p)
    doc.save()


# (name, {relpath: content}, extra-args, [expected finding codes])
# A str content is written verbatim; ("docx", [specs]) builds a .docx.
# An expected code prefixed with '!' asserts the code must NOT appear.
CASES = [
    ("forbidden vocab", {"paper/s/x.tex": "We delve into this."},
     [], ["P-VOCAB"]),
    ("em-dash", {"paper/s/x.tex": "A claim — with a dash."},
     [], ["P-EMDASH"]),
    ("banned phrase", {"paper/s/x.tex": "It is worth noting that X."},
     [], ["P-PHRASE"]),
    ("banned construction", {"paper/s/x.tex":
     "It is not just fast, but also reliable."}, [], ["P-NOTJUST"]),
    ("suspect-word density", {"paper/s/x.tex":
     "The key register holds the key operand near the key bus."},
     [], ["P-DENSITY"]),
    ("marker pair integrity", {"paper/s/x.tex":
     "% @EDIT[chg-1|REWRITE] tighten\nProse.\n"}, [], ["E-MARKER"]),
    ("strict marker gate", {"paper/s/x.tex":
     "% @TODO write this\nProse.\n"}, ["--strict-markers"], ["W-MARKER"]),
    ("hallucinated cite key", {"paper/s/x.tex":
     "As shown by \\citep{ghost2024}."}, [], ["C-KEY"]),
    ("bib type policy", {"references.bib":
     GOOD_BIB + "@misc{web1, title={W}, file={references/book/ok.pdf}}\n"},
     [], ["E-BIBTYPE"]),
    ("bib required fields", {"references.bib":
     "@book{nofield, title={T}, file={references/book/ok.pdf}}\n"},
     [], ["E-BIBFIELD"]),
    ("shelf: source must exist", {"references.bib":
     "@book{nof, author={A}, title={T}, publisher={P}, year={2013}}\n"},
     [], ["E-BIBSRC"]),
    ("shelf: type/section binding", {"references.bib":
     "@article{wrong, author={A}, title={T}, journal={J}, doi={10.1/x}, "
     "year={2013}, author={A}, file={references/book/ok.pdf}}\n"},
     [], ["E-BIBSRC"]),
    ("float caption/label", {"paper/s/x.tex":
     "\\begin{figure}\nx\n\\end{figure}\n"}, [], ["L-FLOAT"]),
    ("duplicate labels", {"paper/s/x.tex":
     "\\label{fig:a}\n\\label{fig:a}\n"}, [], ["L-XREF"]),
    ("graphics must exist", {"paper/s/x.tex":
     "\\begin{figure}\n\\includegraphics{ghost-img}\n\\caption{C}\n"
     "\\label{fig:g}\n\\end{figure}\nSee~\\ref{fig:g}.\n"},
     [], ["L-GRAPHIC"]),
    ("monolith blocked", {"paper/chapter2.tex":
     "\\chapter{X}\n\\section{A}\nProse.\n\\section{B}\nProse.\n"},
     [], ["L-MODULAR"]),
    ("section-as-directory", {"paper/ch2/sec-alu.tex":
     "\\section{ALU}\nProse.\n"}, [], ["L-MODULAR"]),
    ("label prefix convention", {"paper/s/x.tex":
     "\\label{wrongprefix:a}\n"}, [], ["L-LABEL"]),
    ("docx: prose rules reach paragraphs", {"paper/s/x.docx": ("docx", [
     {"text": "We delve into this — deeply."}])},
     [], ["P-VOCAB", "P-EMDASH"]),
    ("docx: split zotero field resolves to bib", {
     "references.bib": GOOD_BIB + DOI_BIB,
     "references/paper/great.pdf": "x",
     "paper/s/x.docx": ("docx", [
      {"text": "Prior work shows this ",
       "zotero": {"doi": "10.1234/xyz", "title": "Great Work"}}])},
     [], ["!O-CITE", "!O-FIELD"]),
    ("docx: unknown citation field", {"paper/s/x.docx": ("docx", [
     {"text": "Bogus claim ",
      "zotero": {"doi": "10.9999/ghost", "title": "Phantom"}}])},
     [], ["O-CITE"]),
    ("docx: broken citation field", {"paper/s/x.docx": ("docx", [
     {"text": "Text before ", "dangling": True}])},
     [], ["O-FIELD"]),
    ("docx: one top-level heading per file", {"paper/s/x.docx": ("docx", [
     {"text": "Introduction", "heading": 1}, {"text": "Prose."},
     {"text": "Another Chapter", "heading": 1}])},
     [], ["O-STRUCT"]),
    ("docx: strict marker gate", {"paper/s/x.docx": ("docx", [
     {"text": "@TODO write the evaluation"}])},
     ["--strict-markers"], ["W-MARKER"]),
    ("docx: marker pair integrity", {"paper/s/x.docx": ("docx", [
     {"text": "@EDIT[chg-1|REWRITE] tighten"}, {"text": "Prose."}])},
     [], ["E-MARKER"]),
    ("docx: plain-text pseudo-citation", {"paper/s/x.docx": ("docx", [
     {"text": "As shown in [12]."}])},
     [], ["O-CITE"]),
]


def run_case(name, files, args, expected):
    tmp = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(TEMPLATE_ROOT, "harness"),
                        os.path.join(tmp, "harness"))
        os.makedirs(os.path.join(tmp, "references", "book"))
        with open(os.path.join(tmp, "references", "book", "ok.pdf"), "w") as f:
            f.write("x")
        with open(os.path.join(tmp, "references.bib"), "w") as f:
            f.write(GOOD_BIB)
        targets = []
        for rel, content in files.items():
            p = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if isinstance(content, tuple) and content[0] == "docx":
                make_docx(p, content[1])
            else:
                with open(p, "w") as f:
                    f.write(content)
            targets.append(p)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=tmp)
        r = subprocess.run(
            [sys.executable, os.path.join(HERE, "validate.py")]
            + args + targets,
            capture_output=True, text=True, env=env, timeout=120)
        out = (r.stdout or "") + (r.stderr or "")
        missing = [c for c in expected
                   if not c.startswith("!") and c not in out]
        unexpected = [c[1:] for c in expected
                      if c.startswith("!") and c[1:] in out]
        if missing:
            return f"FAIL {name}: expected {missing}, got:\n{out}"
        if unexpected:
            return f"FAIL {name}: must NOT contain {unexpected}, got:\n{out}"
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_docxtool_case():
    """Prove the docxtool placeholder contract: a rewrite must carry
    every citation field ({{field:k}}) exactly once — the preserved
    field's instruction survives byte-identical — and a rewrite that
    drops the placeholder is refused with the file untouched."""
    import ooxml
    tmp = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(TEMPLATE_ROOT, "harness"),
                        os.path.join(tmp, "harness"))
        os.makedirs(os.path.join(tmp, "references", "book"))
        os.makedirs(os.path.join(tmp, "references", "paper"))
        for rel in ("references/book/ok.pdf", "references/paper/great.pdf"):
            with open(os.path.join(tmp, rel), "w") as f:
                f.write("x")
        with open(os.path.join(tmp, "references.bib"), "w") as f:
            f.write(GOOD_BIB + DOI_BIB)
        os.makedirs(os.path.join(tmp, "paper", "s"))
        p = os.path.join(tmp, "paper", "s", "x.docx")
        make_docx(p, [{"text": "Prior work shows this ",
                       "zotero": {"doi": "10.1234/xyz",
                                  "title": "Great Work"}}])
        instr_before = ooxml.load(p).fields[0].instr
        env = dict(os.environ, CLAUDE_PROJECT_DIR=tmp)
        dt = [sys.executable, os.path.join(HERE, "docxtool.py")]

        r = subprocess.run(dt + ["replace", p, "1", "--text",
                                 "Dropping the citation entirely."],
                           capture_output=True, text=True, env=env,
                           timeout=120)
        if r.returncode != 1:
            return (f"FAIL docxtool: placeholder-less replace must be "
                    f"refused (exit 1), got {r.returncode}:\n{r.stderr}")
        if ooxml.load(p).paras[0].text != "Prior work shows this (cited)":
            return "FAIL docxtool: refused replace still modified the file"

        r = subprocess.run(dt + ["replace", p, "1", "--text",
                                 "Rewritten around {{field:1}} cleanly."],
                           capture_output=True, text=True, env=env,
                           timeout=120)
        if r.returncode != 0:
            return (f"FAIL docxtool: placeholder replace should pass, "
                    f"got {r.returncode}:\n{r.stdout}{r.stderr}")
        doc = ooxml.load(p)
        if len(doc.fields) != 1 or doc.fields[0].instr != instr_before:
            return "FAIL docxtool: citation field not preserved byte-exact"
        if doc.paras[0].text != "Rewritten around (cited) cleanly.":
            return f"FAIL docxtool: unexpected text '{doc.paras[0].text}'"
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_namespace_preservation_case():
    """Real Word documents declare a long list of namespaces (w14, w15,
    wp14, ...) on the root and list some of them in mc:Ignorable even
    when nothing in the body currently uses them. ET.tostring only
    redeclares a namespace it detects as still in use post-edit, so a
    naive save silently drops the unused-but-declared ones, leaving
    mc:Ignorable pointing at prefixes with no xmlns — Word then reports
    the file as unreadable. Prove a docxtool edit keeps every original
    root namespace declaration intact."""
    import zipfile
    import ooxml
    tmp = tempfile.mkdtemp()
    try:
        shutil.copytree(os.path.join(TEMPLATE_ROOT, "harness"),
                        os.path.join(tmp, "harness"))
        os.makedirs(os.path.join(tmp, "references", "book"))
        with open(os.path.join(tmp, "references", "book", "ok.pdf"), "w") as f:
            f.write("x")
        with open(os.path.join(tmp, "references.bib"), "w") as f:
            f.write(GOOD_BIB)
        os.makedirs(os.path.join(tmp, "paper", "s"))
        p = os.path.join(tmp, "paper", "s", "x.docx")
        ooxml.new_docx(p)
        document_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:w="{ooxml.W}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" mc:Ignorable="w14 w15 wp14">
<w:body>
<w:p w14:paraId="12345678" w:rsidR="00AA1234"><w:r><w:t>Original text.</w:t></w:r></w:p>
<w:sectPr/>
</w:body>
</w:document>"""
        with zipfile.ZipFile(p) as z:
            members = {i.filename: z.read(i.filename) for i in z.infolist()}
        members["word/document.xml"] = document_xml.encode("utf-8")
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in members.items():
                z.writestr(name, data)
        env = dict(os.environ, CLAUDE_PROJECT_DIR=tmp)
        dt = [sys.executable, os.path.join(HERE, "docxtool.py")]
        r = subprocess.run(dt + ["replace", p, "1", "--text",
                                 "Edited text."],
                           capture_output=True, text=True, env=env,
                           timeout=120)
        if r.returncode != 0:
            return (f"FAIL namespace preservation: replace should pass, "
                    f"got {r.returncode}:\n{r.stdout}{r.stderr}")
        with zipfile.ZipFile(p) as z:
            after = z.read("word/document.xml").decode("utf-8")
        start = after.index("<w:document")
        root_tag = after[start:after.index(">", start) + 1]
        missing = [pfx for pfx in ("w14", "w15", "wp14")
                   if f'xmlns:{pfx}="' not in root_tag]
        if missing:
            return (f"FAIL namespace preservation: dropped xmlns for "
                    f"{missing} still named in mc:Ignorable — Word "
                    f"would reject this file:\n{root_tag}")
        return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------ gate cases
# The hooks and pre-commit are what actually stop an edit, so they are
# tested as real processes in a throwaway git repo.

def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True,
                          text=True, timeout=60)


class GateRepo:
    """Throwaway repo with this harness installed and one clean commit."""

    def __init__(self, branch="feat/t"):
        self.root = os.path.realpath(tempfile.mkdtemp())
        for d in ("harness", ".harness", ".githooks"):
            shutil.copytree(os.path.join(TEMPLATE_ROOT, d),
                            os.path.join(self.root, d),
                            ignore=shutil.ignore_patterns(
                                "__pycache__", "cache"))
        self.write("references.bib", "")
        self.write("_internals/paper.sty", "% style\n")
        self.write("_internals/title page.tex", "% title\n")
        self.write("paper/s/x.tex", "Plain prose.\n")
        self.env = {k: v for k, v in os.environ.items()
                    if k != "ALLOW_PROTECTED" and not k.startswith("GIT_")}
        self.env.update(CLAUDE_PROJECT_DIR=self.root,
                        PYTHONDONTWRITEBYTECODE="1")
        git(self.root, "init", "-q")
        git(self.root, "checkout", "-q", "-b", branch)
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid"),
                     ("commit.gpgsign", "false"),
                     ("core.hooksPath", ".githooks")):
            git(self.root, "config", k, v)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--no-verify", "-m", "init")

    def write(self, rel, text):
        p = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def hook(self, name, **payload):
        return subprocess.run(
            [sys.executable, os.path.join(self.root, ".harness", "hooks", name)],
            input=json.dumps(payload), capture_output=True, text=True,
            cwd=self.root, env=self.env, timeout=120)

    def commit(self):
        return subprocess.run(
            ["git", "commit", "-q", "-m", "x"], cwd=self.root, env=self.env,
            capture_output=True, text=True, timeout=120)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.root, ignore_errors=True)


BAD = "We delve into this.\n"
BLOCK, PASS = 2, 0

# (branch, command, expected exit code)
BASH_CASES = [
    ("main", "ls 2>/dev/null", PASS),
    ("main", "ls > /dev/null 2>&1", PASS),
    ("main", "ls &>/dev/null", PASS),
    ("main", "grep -n 'a > b' x.tex", PASS),
    ("main", 'grep ">" x.tex', PASS),
    ("main", "grep 'rm -rf' x.tex", PASS),
    ("main", "git log --oneline", PASS),
    ("main", "echo hi > paper/x.tex", BLOCK),
    ("main", "echo hi >> paper/x.tex", BLOCK),
    ("main", "echo hi >| paper/x.tex", BLOCK),
    ("main", "echo hi &> paper/x.tex", BLOCK),
    ("main", "ls | tee paper/x.tex", BLOCK),
    ("main", "sed -i '' s/a/b/ paper/s/x.tex", BLOCK),
    ("main", "sed -Ei s/a/b/ paper/s/x.tex", BLOCK),
    ("main", "ls\nrm paper/s/x.tex", BLOCK),
    ("main", "ls && /bin/rm paper/s/x.tex", BLOCK),
    ("main", "X=1 mv paper/s/x.tex y", BLOCK),
    ("main", "for f in a b; do rm $f; done", BLOCK),
    ("main", "echo \"$(rm paper/s/x.tex)\"", BLOCK),
    ("main", "echo `rm paper/s/x.tex`", BLOCK),
    ("main", "bash -c 'rm paper/s/x.tex'", BLOCK),
    ("main", "bash <<'E'\nrm paper/s/x.tex\nE", BLOCK),
    ("main", "cat <<'E'\na > b; rm x\nE", PASS),
    ("main", "find paper -name '*.tex' | xargs rm", BLOCK),
    ("main", "find paper -exec rm {} ;", BLOCK),
    ("main", "diff <(rm paper/s/x.tex) b", BLOCK),
    ("main", "echo 'unclosed > paper/x.tex", BLOCK),
    ("main", "python3 .harness/engine/docxtool.py cat a.docx", PASS),
    ("main", "python3 .harness/engine/docxtool.py delete a.docx 1", BLOCK),
    ("main", "git commit -m x", BLOCK),
    ("main", "git -C . commit -m x", BLOCK),
    ("main", "git -c a.b=c --no-pager commit -m x", BLOCK),
    ("feat/t", "git commit -m 'git add .'", PASS),
    ("feat/t", "git add .gitignore", PASS),
    ("feat/t", "git add ./paper/s/x.tex", PASS),
    ("feat/t", "git add .", BLOCK),
    ("feat/t", "git add ./", BLOCK),
    ("feat/t", "git add -v .", BLOCK),
    ("feat/t", "git add -vA", BLOCK),
    ("feat/t", "git -C . add --all", BLOCK),
    ("feat/t", "echo hi > paper/x.tex", PASS),
    ("feat/t", "echo hi > _internals/paper.sty", BLOCK),
    ("feat/t", "cat _internals/paper.sty 2>/dev/null", PASS),
    ("feat/t", "curl -O https://example.invalid/a.pdf", BLOCK),
    ("feat/t", "grep 'curl x' notes.md", PASS),
]


def gate_bash():
    bad = []
    for br in ("main", "feat/t"):
        with GateRepo(br) as r:
            for b, cmd, want in BASH_CASES:
                if b != br:
                    continue
                got = r.hook("pre_tool_gate.py", tool_name="Bash",
                             tool_input={"command": cmd}).returncode
                if got != want:
                    bad.append(f"on {br}: {cmd!r} exit {got}, want {want}")
    return bad


def gate_broken_config():
    bad = []
    with GateRepo() as r:
        r.write("harness/99-x.json", "{ bad")
        for tool, ti, want in (
                ("Write", {"file_path": r.root + "/paper/s/x.tex"}, BLOCK),
                ("Write", {"file_path": r.root + "/_internals/paper.sty"},
                 BLOCK),
                ("Bash", {"command": "ls"}, BLOCK),
                ("Edit", {"file_path": r.root + "/harness/99-x.json"}, PASS),
                ("Write", {"file_path": "/elsewhere/x"}, PASS)):
            got = r.hook("pre_tool_gate.py", tool_name=tool,
                         tool_input=ti).returncode
            if got != want:
                bad.append(f"{tool} {ti}: exit {got}, want {want}")
        got = r.hook("post_edit_validate.py", tool_name="Edit", tool_input={
            "file_path": r.root + "/harness/99-x.json"}).returncode
        if got != BLOCK:
            bad.append(f"post-edit on broken config: exit {got}, want 2")
        got = r.hook("stop_gate.py").returncode
        if got != BLOCK:
            bad.append(f"turn end on broken config: exit {got}, want 2")
        git(r.root, "add", "harness/99-x.json")
        if r.commit().returncode == 0:
            bad.append("commit with a broken config went through")
    return bad


def gate_stop():
    bad = []

    def expect(label, r, want, **payload):
        out = r.hook("stop_gate.py", **payload)
        if out.returncode != want:
            bad.append(f"{label}: exit {out.returncode}, want {want}")
        return out

    with GateRepo() as r:
        expect("clean tree", r, PASS)
        r.write("paper/s/x.tex", BAD)
        expect("single modified file", r, BLOCK)
        out = expect("second stop must not deadlock", r, PASS,
                     stop_hook_active=True)
        if "P-VOCAB" not in out.stdout:
            bad.append("second stop hides the remaining errors")
    with GateRepo() as r:
        r.write("paper/ch9/sec-a/sec-a.tex", BAD)
        expect("file in a new directory", r, BLOCK)
    with GateRepo() as r:
        r.write("paper/s/two words.tex", BAD)
        expect("file name with a space", r, BLOCK)
    with GateRepo() as r:
        git(r.root, "mv", "paper/s/x.tex", "paper/s/y.tex")
        expect("clean rename", r, PASS)
        r.write("paper/s/y.tex", BAD)
        expect("renamed then edited", r, BLOCK)
    with GateRepo() as r:
        os.remove(os.path.join(r.root, "paper/s/x.tex"))
        expect("deleted file", r, PASS)
    return bad


def gate_pre_commit():
    bad = []
    with GateRepo() as r:
        git(r.root, "rm", "-q", "_internals/paper.sty")
        if r.commit().returncode == 0:
            bad.append("deleting a protected file was committed")
    with GateRepo() as r:
        git(r.root, "mv", "_internals/title page.tex", "moved.tex")
        if r.commit().returncode == 0:
            bad.append("moving a protected file out was committed")
    with GateRepo() as r:
        r.write("paper/s/two words.tex", BAD)
        git(r.root, "add", "paper/s/two words.tex")
        if r.commit().returncode == 0:
            bad.append("errors in a file name with a space were committed")
    with GateRepo() as r:
        r.write("paper/s/two words.tex", "Plain prose.\n")
        git(r.root, "add", "paper/s/two words.tex")
        c = r.commit()
        if c.returncode != 0:
            bad.append(f"clean commit was refused: {c.stderr}")
    return bad


def gate_xref_subset():
    """Two changed files may reference labels in unchanged files."""
    bad = []
    with GateRepo() as r:
        def sec(slug, body):
            rel = f"paper/ch1/sec-{slug}/sec-{slug}.tex"
            r.write(rel, f"\\section{{{slug}}}\n\\label{{sec:{slug}}}\n{body}\n")
            return os.path.join(r.root, rel)

        def run(*files):
            return subprocess.run(
                [sys.executable, os.path.join(HERE, "validate.py"), *files],
                capture_output=True, text=True, env=r.env, timeout=120).stdout

        sec("a", "Text.")
        b, c = sec("b", "See~\\ref{sec:a}."), sec("c", "Text.")
        if "L-XREF" in run(b, c):
            bad.append("valid \\ref to an unchanged file was reported")
        c = sec("c", "See~\\ref{sec:ghost}.")
        if "sec:ghost" not in run(b, c):
            bad.append("unknown \\ref was not reported")
        sec("a", "See~\\ref{sec:elsewhere}.")
        if "sec:elsewhere" in run(b, c):
            bad.append("finding reported for a file that was not requested")
        c = sec("c", "\\label{sec:a}")
        if "sec:a" not in run(b, c):
            bad.append("label duplicated from an unchanged file was missed")
    return bad


def gate_digest():
    bad = []
    with GateRepo("main") as r:
        def run(event):
            return r.hook("inject_digest.py", hook_event_name=event,
                          prompt="what does the review skill do?").stdout
        start, turn = run("SessionStart"), run("UserPromptSubmit")
        for want in ("Research scope:", "Commit trailer:",
                     "Allowed entry types:", "Source shelf:"):
            if want not in start:
                bad.append(f"session digest lacks {want!r}")
        if "protected" not in turn:
            bad.append("prompt line does not warn about a protected branch")
        if len(turn) > 300:
            bad.append(f"prompt line is {len(turn)} characters, limit 300")
        r.write("harness/99-x.json", "{ bad")
        if "cannot be read" not in run("UserPromptSubmit"):
            bad.append("broken config is not announced")
    return bad


def gate_script_writes():
    """Writes the command text does not reveal are caught afterwards."""
    bad = []

    def bash(r, script, event="PostToolUse"):
        cmd = f"python3 -c {script!r}"
        call = {"tool_name": "Bash", "tool_use_id": "toolu_1",
                "tool_input": {"command": cmd}}
        pre = r.hook("pre_tool_gate.py", **call)
        if pre.returncode != PASS:
            bad.append(f"{script}: refused before running")
        subprocess.run([sys.executable, "-c", script], cwd=r.root,
                       capture_output=True, timeout=60)
        return r.hook("post_bash_check.py", hook_event_name=event, **call)

    write = "open('{}','w').write('{}')"
    for branch, script, want in (
            ("feat/t", "print(1)", PASS),
            ("feat/t", write.format("paper/s/x.tex", "Fine."), PASS),
            ("feat/t", write.format("paper/s/x.tex", "We delve."), BLOCK),
            ("feat/t", write.format("paper/s/n.tex", "We delve."), BLOCK),
            ("feat/t", write.format("paper/s/n.tex", "We delve.")
             + "; raise SystemExit(1)", BLOCK),
            ("feat/t", write.format("_internals/paper.sty", "x"), BLOCK),
            ("feat/t", "import os; os.remove('_internals/paper.sty')", BLOCK),
            ("feat/t", write.format("harness/99-x.json", "{ bad"), BLOCK),
            ("main", write.format("paper/s/x.tex", "Fine."), BLOCK),
            ("main", "import os; os.mkdir('notes'); "
             + write.format("notes/n.txt", "x"), PASS)):
        with GateRepo(branch) as r:
            got = bash(r, script).returncode
            if got != want:
                bad.append(f"on {branch}: {script} exit {got}, want {want}")
    with GateRepo() as r:
        r.write("paper/s/x.tex", BAD)
        if bash(r, "print(1)").returncode != PASS:
            bad.append("blamed a command for an earlier change")
    return bad


GATES = [
    ("gate: files written by scripts", gate_script_writes),
    ("context digest", gate_digest),
    ("gate: bash commands", gate_bash),
    ("gate: broken config closes the gates", gate_broken_config),
    ("gate: turn end", gate_stop),
    ("gate: pre-commit", gate_pre_commit),
    ("gate: cross-references on a subset", gate_xref_subset),
]


def main():
    failures = []
    for name, files, args, expected in CASES:
        err = run_case(name, files, args, expected)
        status = "ok " if not err else "FAIL"
        print(f"[{status}] {name}")
        if err:
            failures.append(err)
    err = run_docxtool_case()
    print(f"[{'ok ' if not err else 'FAIL'}] docxtool: placeholder contract")
    if err:
        failures.append(err)
    err = run_namespace_preservation_case()
    print(f"[{'ok ' if not err else 'FAIL'}] "
          "docxtool: namespace preservation")
    if err:
        failures.append(err)
    for name, fn in GATES:
        bad = fn()
        print(f"[{'ok ' if not bad else 'FAIL'}] {name}")
        if bad:
            failures.append(f"FAIL {name}:\n  " + "\n  ".join(bad))
    total = len(CASES) + 2 + len(GATES)
    print(f"\nselftest: {total - len(failures)}/{total} "
          "enforcement(s) verified")
    if failures:
        print("\n".join(failures))
        sys.exit(1)


if __name__ == "__main__":
    main()
