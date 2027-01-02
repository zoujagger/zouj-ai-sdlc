"""0039 S8 (R-15, R-16): the 911-decision corpus through Claude Code's hooks and through the Codex adapter; 0040 S9
(its R-15) adds the OpenCode adapter, with lists of its own (opencode-unexpressible.json, opencode-differences.json)
and the translation in `opencode_payload`.

Each entry runs in its own fixture (tests/guard_corpus.py) twice: as Claude Code runs it, the first block of every
hook its matcher sends the tool to (hooks/hooks.json, in order), and as Codex would send the same call to
`.codex/sdlc-hook.sh pre-tool-use` (R-15's translation below). Status, rule id and stderr must be equal, unless the
entry is listed:
- tests/fixtures/codex-unexpressible.json: id → why Codex can't make this call (a Read, Grep or Glob tool, a
  NotebookEdit, a payload only Claude Code sends);
- tests/fixtures/codex-differences.json: id → {"rc", "rule", "stderr", "reason"}, what the Codex adapter says instead
  and why.
`python3 tests/test_conformance.py --dump [opencode]` prints the entries that differ, for review; it writes nothing.

The translation (R-15): `Bash` and `mcp__*` calls are sent as they are, with the payload's `cwd`; a `Write` is an
`apply_patch` Add of its content, or, when the file exists, an Update from the file's text to it; an `Edit` or
`MultiEdit` is an Update from the file's text to the text its edits make; a raw (malformed) entry is sent as it is.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import guard_corpus
from helpers import ROOT, VERSION_ARGS, RepoCase, render_launcher

LIB = ROOT / "lib"
FIXTURES = ROOT / "tests" / "fixtures"
UNEXPRESSIBLE = FIXTURES / "codex-unexpressible.json"
DIFFERENCES = FIXTURES / "codex-differences.json"
# 0053 S11: launchers bound to this checkout's engine, as `sdlc bind` writes them
_BOUND = tempfile.TemporaryDirectory(prefix="conformance-launchers-")
LAUNCHER, OPENCODE_LAUNCHER = (render_launcher(h, Path(_BOUND.name) / f"{h}.sh", sys.executable, LIB, VERSION_ARGS[1])
                               for h in ("codex", "opencode"))  # fmt: skip
ENGINE_ARGS = ("--engine", sys.executable, str(LIB), VERSION_ARGS[1])
OPENCODE_UNEXPRESSIBLE = FIXTURES / "opencode-unexpressible.json"
OPENCODE_DIFFERENCES = FIXTURES / "opencode-differences.json"
CORPUS_SIZE = 911
CLAUDE_HOOKS = (  # hooks/hooks.json's PreToolUse matchers, in order (test_claude_hooks_match pins them)
    ("Bash", (("guard-bash.sh", None), ("guard-deploy.sh", None), ("engine.sh", "pre-bash"))),
    ("mcp__.*deploy.*", (("guard-deploy.sh", None),)),
    ("Edit|MultiEdit|Write|NotebookEdit", (("guard-files.sh", None), ("guard-tests.sh", None),
                                           ("engine.sh", "pre-edit"))),
    ("Read|Grep|Glob", (("guard-read.sh", None),)),
)
WORKERS = max(1, min(8, (os.cpu_count() or 2) - 1))


class Untranslatable(Exception):
    """The call has no Codex form; the reason is what codex-unexpressible.json must say about it."""


def claude_chain(tool):
    if not isinstance(tool, str):
        return ()
    for matcher, chain in CLAUDE_HOOKS:
        if re.fullmatch(matcher, tool):
            return chain
    return ()


def _patch_lines(text):
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _update(path, old, new):
    hunk = ["@@"] + ["-" + line for line in _patch_lines(old)] + ["+" + line for line in _patch_lines(new)]
    return "\n".join(["*** Begin Patch", f"*** Update File: {path}", *hunk, "*** End Patch"]) + "\n"


def _add(path, content):
    body = ["+" + line for line in _patch_lines(content)]
    return "\n".join(["*** Begin Patch", f"*** Add File: {path}", *body, "*** End Patch"]) + "\n"


def _current(fx, path):
    """The file's text as Codex would read it before an Update, or None when there is no file to update."""
    p = Path(path)
    p = p if p.is_absolute() else fx.root / p
    if not os.path.lexists(p):
        return None
    try:
        return p.read_text()
    except (OSError, UnicodeDecodeError) as e:
        raise Untranslatable(f"the file can't be read for an Update ({type(e).__name__})") from None


def _edited(text, ti):
    edits = ti.get("edits") if "edits" in ti else [ti]
    if not isinstance(edits, list):
        raise Untranslatable("MultiEdit edits isn't a list")
    for e in edits:
        if not isinstance(e, dict) or not isinstance(e.get("old_string"), str) or not isinstance(
                e.get("new_string"), str):
            raise Untranslatable("an edit without old_string and new_string")
        if e["old_string"] not in text:
            raise Untranslatable("the edit's old_string isn't in the file, so there is no text after the edit")
        text = text.replace(e["old_string"], e["new_string"], -1 if e.get("replace_all") else 1)
    return text


def codex_payload(fx, entry):
    """The Codex PreToolUse payload for a corpus entry (filled), or raises Untranslatable."""
    if "raw" in entry:
        return None
    payload = fx.fill(entry["payload"])
    tool = payload.get("tool_name")
    ti = payload.get("tool_input")
    base = {"session_id": "s-conformance", "transcript_path": None, "cwd": str(fx.root),
            "hook_event_name": "PreToolUse", "model": "gpt-5-codex"}
    if tool in ("Read", "Grep", "Glob", "NotebookEdit"):
        raise Untranslatable(f"Codex has no {tool} tool")
    if entry["hook"] == "guard-deploy" and tool not in ("Bash",) and not str(tool).startswith("mcp__"):
        raise Untranslatable("Claude Code sends this tool to no deploy hook; the corpus pins guard-deploy alone")
    if tool == "Bash" or str(tool).startswith("mcp__"):
        return dict(base, tool_name=tool, tool_input=ti)
    if tool in ("Write", "Edit", "MultiEdit"):
        if not isinstance(ti, dict) or not isinstance(ti.get("file_path"), str):
            raise Untranslatable("the payload has no file_path, so the patch has no path")
        path = ti["file_path"]
        if path == "":
            raise Untranslatable("an empty file_path, which a patch can't name")
        if "\n" in path or "\r" in path:
            raise Untranslatable("a patch path can't hold a line break: the patch would read the rest as its own line")
        old = _current(fx, path)
        if tool == "Write":
            if not isinstance(ti.get("content"), str):
                raise Untranslatable("no content, so no patch body")
            new = ti["content"]
        elif old is None:
            raise Untranslatable(f"{tool} of a file that doesn't exist: a patch has no Update for it")
        else:
            new = _edited(old, ti)
        text = _add(path, new) if old is None else _update(path, old, new)
        return dict(base, tool_name="apply_patch", tool_input={"command": text})
    raise Untranslatable(f"Codex has no tool named {tool!r}")


OPENCODE_FIELDS = {  # Claude Code tool → (OpenCode tool, {Claude field: OpenCode field}); the fields OpenCode has
    "Bash": ("shell", {"command": "command", "timeout": "timeout", "run_in_background": "background",
                       "description": None}),
    "Write": ("write", {"file_path": "path", "content": "content"}),
    "Edit": ("edit", {"file_path": "path", "old_string": "oldString", "new_string": "newString",
                      "replace_all": "replaceAll"}),
    "Read": ("read", {"file_path": "path"}),
    "Grep": ("grep", {"pattern": "pattern", "path": "path", "glob": "include"}),
    "Glob": ("glob", {"pattern": "pattern", "path": "path"}),
}


def opencode_payload(fx, entry):
    """0040 R-15: the OpenCode launcher payload for a corpus entry (filled), or raises Untranslatable. `Bash` → `shell`,
    `Write` → `write`, `Edit` → `edit`, `Read`/`Grep`/`Glob` → `read`/`grep`/`glob`, `mcp__a__b` → `a_b`; a
    malformed `tool_input` is sent as it is; `description` (a label Claude Code shows) is dropped; any other field
    OpenCode's tool doesn't have makes the entry unexpressible."""
    if "raw" in entry:
        return None
    payload = fx.fill(entry["payload"])
    tool = payload.get("tool_name")
    ti = payload.get("tool_input")
    if entry["hook"] == "guard-deploy" and tool != "Bash" and not str(tool).startswith("mcp__"):
        raise Untranslatable("Claude Code sends this tool to no deploy hook; the corpus pins guard-deploy alone")
    if isinstance(tool, str) and tool.startswith("mcp__"):
        name = tool[len("mcp__"):].replace("__", "_", 1)
        inp = ti
    elif tool in OPENCODE_FIELDS:
        name, fields = OPENCODE_FIELDS[tool]
        if isinstance(ti, dict):
            extra = sorted(k for k in ti if k not in fields)
            if extra:
                raise Untranslatable(f"OpenCode's {name} tool has no field {extra[0]!r}")
            inp = {fields[k]: v for k, v in ti.items() if fields[k] is not None}
        else:
            inp = ti
    else:
        raise Untranslatable(f"OpenCode has no tool for Claude Code's {tool!r}")
    return {"v": 1, "event": "tool", "tool": name, "input": inp, "codemode": False, "sessionID": "ses_conformance",
            "agent": "build", "cwd": str(fx.root)}


def _claude(fx, entry):
    env = {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home),
           "CLAUDE_PROJECT_DIR": str(fx.root), "CLAUDE_PLUGIN_ROOT": str(ROOT), "LANG": "C.UTF-8"}
    stdin = entry["raw"] if "raw" in entry else json.dumps(fx.fill(entry["payload"]))
    tool = None if "raw" in entry else (entry["payload"] or {}).get("tool_name")
    chain = claude_chain(tool) if "raw" not in entry else ((entry["hook"] + ".sh", None),)
    for script, arg in chain:
        r = subprocess.run(["bash", str(ROOT / "hooks" / script), *([arg] if arg else [])], input=stdin,
                           capture_output=True, text=True, env=env, cwd=fx.root, timeout=60)
        if r.returncode != 0:
            m = guard_corpus.RULE_RE.search(r.stderr)
            return r.returncode, (m.group(1) if m else None), fx.unfill(r.stderr)
    return 0, None, ""


def _codex(fx, entry, payload, launcher=(LAUNCHER, "pre-tool-use")):
    env = {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home), "LANG": "C.UTF-8"}
    stdin = entry["raw"] if "raw" in entry else json.dumps(payload)
    r = subprocess.run(["sh", str(launcher[0]), launcher[1], *ENGINE_ARGS], input=stdin, capture_output=True, text=True,
                       env=env, cwd=fx.root, timeout=60)
    m = guard_corpus.RULE_RE.search(r.stderr)
    return r.returncode, (m.group(1) if m else None), fx.unfill(r.stderr)


ADAPTERS = {"codex": (codex_payload, (LAUNCHER, "pre-tool-use")),
            "opencode": (opencode_payload, (OPENCODE_LAUNCHER, "tool"))}


def run_entry(entry, translate=codex_payload, launcher=(LAUNCHER, "pre-tool-use")):
    """{"id", "claude": (rc, rule, stderr), "codex": (…) or None, "unexpressible": reason or None}; "codex" holds the
    adapter's decision, whichever adapter `translate` and `launcher` name (0040)."""
    fx = guard_corpus.Fixture(entry["setup"], entry.get("lists"), entry.get("files"))
    try:
        for name, content in (entry.get("lists") or {}).items():
            if content != "<dir>":
                (fx.root / ".aiops" / "config" / name).write_text(fx.fill(content))
        try:
            payload = translate(fx, entry)
        except Untranslatable as e:
            return {"id": entry["id"], "claude": None, "codex": None, "unexpressible": str(e)}
        codex = _codex(fx, entry, payload, launcher)  # first: an Update reads the file before anything else can change it
        claude = _claude(fx, entry)
        return {"id": entry["id"], "claude": claude, "codex": codex, "unexpressible": None}
    finally:
        fx.close()


def run_all(entries, adapter="codex"):
    translate, launcher = ADAPTERS[adapter]
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda e: run_entry(e, translate, launcher), entries))


def corpus():
    return json.loads(guard_corpus.FIXTURE.read_text())


_CUT_RE = re.compile(r"'[^'\n]*…'")


def mask(stderr):
    """stderr with each quoted text the guards cut short (`'…'`) masked: where the cut falls depends on how long the
    fixture's path is, so on TMPDIR (round 1, R1-12)."""
    return _CUT_RE.sub("'…'", stderr)


def problems(results, unexpressible, differences, adapter="codex"):
    """Every way the results and the two lists disagree, as sorted strings; [] when they agree."""
    out, name = [], {"codex": "Codex", "opencode": "OpenCode"}[adapter]
    ids = {r["id"] for r in results}
    if len(results) != CORPUS_SIZE or len(ids) != CORPUS_SIZE:
        out.append(f"total: {len(results)} results, {len(ids)} ids, not {CORPUS_SIZE}")
    for i in sorted(set(unexpressible) & set(differences)):
        out.append(f"{i}: in both lists")
    for i in sorted((set(unexpressible) | set(differences)) - ids):
        out.append(f"{i}: listed but not in the corpus (stale)")
    for r in results:
        i = r["id"]
        if r["unexpressible"] is not None:
            if i not in unexpressible:
                out.append(f"{i}: not compared ({r['unexpressible']}), and not in {adapter}-unexpressible.json")
            continue
        if i in unexpressible:
            out.append(f"{i}: listed as unexpressible, but it translates")
            continue
        same = tuple(r["claude"]) == tuple(r["codex"])
        if i in differences:
            d = differences[i]
            if same:
                out.append(f"{i}: listed as a difference, but both adapters agree")
            elif (d["rc"], d["rule"], mask(d["stderr"])) != (r["codex"][0], r["codex"][1], mask(r["codex"][2])):
                out.append(f"{i}: {name} says {tuple(r['codex'])!r}, the list says "
                           f"{(d['rc'], d['rule'], d['stderr'])!r}")
        elif not same:
            out.append(f"{i}: unlisted difference: Claude {tuple(r['claude'])!r}, {name} {tuple(r['codex'])!r}")
    return out


class Corpus(unittest.TestCase):
    """R-15 (AC-4): all 911 entries are compared, listed as not expressible, or listed as differences."""

    ADAPTER, LISTS = "codex", (UNEXPRESSIBLE, DIFFERENCES)

    @classmethod
    def setUpClass(cls):
        cls.unexpressible = json.loads(cls.LISTS[0].read_text())
        cls.differences = json.loads(cls.LISTS[1].read_text())
        cls.results = run_all(corpus(), cls.ADAPTER)

    def test_every_entry_accounted_for(self):
        self.assertEqual(problems(self.results, self.unexpressible, self.differences, self.ADAPTER), [])

    def test_lists_have_reasons(self):
        for i, reason in self.unexpressible.items():
            self.assertTrue(isinstance(reason, str) and reason.strip(), i)
        for i, d in self.differences.items():
            self.assertEqual(sorted(d), ["rc", "reason", "rule", "stderr"], i)
            self.assertTrue(d["reason"].strip(), i)
            self.assertEqual(d["rc"], 2, f"{i}: a listed difference only ever refuses more")

    def test_counts(self):
        compared = sum(r["unexpressible"] is None for r in self.results)
        self.assertEqual(compared + len(self.unexpressible), CORPUS_SIZE)
        self.assertGreater(compared - len(self.differences), CORPUS_SIZE // 2)



class OpenCodeCorpus(Corpus):
    """0040 R-15 (AC-4): the same corpus through the OpenCode adapter (`opencode_payload`, `opencode-hook.sh tool`)."""

    ADAPTER, LISTS = "opencode", (OPENCODE_UNEXPRESSIBLE, OPENCODE_DIFFERENCES)


class Tables(unittest.TestCase):
    """The tables the corpus runs read, and the checks themselves."""

    def test_claude_hooks_match(self):
        """CLAUDE_HOOKS is hooks/hooks.json's PreToolUse table."""
        groups = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["PreToolUse"]
        want = []
        for g in groups:
            chain = []
            for h in g["hooks"]:
                words = h["command"].replace('"${CLAUDE_PLUGIN_ROOT}/hooks/', "").replace('"', "").split()
                chain.append((words[0], words[1] if len(words) > 1 else None))
            want.append((g["matcher"], tuple(chain)))
        self.assertEqual(sorted(want), sorted(CLAUDE_HOOKS))

    def test_checks_fail(self):
        """The checks themselves: a stale id, an entry in both lists, a total that isn't 911, an unlisted difference."""
        sample = [{"id": "a", "claude": (0, None, ""), "codex": (2, "G-X-01", "x"), "unexpressible": None},
                  {"id": "b", "claude": None, "codex": None, "unexpressible": "why"}]
        p = problems(sample, {"b": "why", "c": "gone"}, {"b": {"rc": 2, "rule": None, "stderr": "", "reason": "r"}})
        self.assertTrue(any("total" in x for x in p))
        self.assertTrue(any(x.startswith("a: unlisted") for x in p))
        self.assertTrue(any(x.startswith("b: in both") for x in p))
        self.assertTrue(any(x.startswith("c: listed but not in the corpus") for x in p))
        p = problems(sample[:1], {}, {"a": {"rc": 2, "rule": "G-X-01", "stderr": "x", "reason": "r"}})
        self.assertFalse([x for x in p if not x.startswith("total")])
        same = [dict(sample[0], codex=(0, None, ""))]
        p = problems(same, {}, {"a": {"rc": 2, "rule": "G-X-01", "stderr": "x", "reason": "r"}})
        self.assertTrue(any("both adapters agree" in x for x in p))


class Gates(RepoCase):
    """R-16 (AC-4): hand-written gate cases through Claude Code's hooks, the Codex adapter and, since 0040 (its R-15),
    the OpenCode adapter, in states 1 to 5:
    a shell write and a Write to locked code, a front-matter edit, an artifact body update, an `.aiops/` delete."""

    def env_for(self, claude):
        env = {k: self.env[k] for k in ("PATH", "HOME", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM") if k in self.env}
        env["LANG"] = "C.UTF-8"
        if claude:
            env.update(CLAUDE_PROJECT_DIR=str(self.root), CLAUDE_PLUGIN_ROOT=str(ROOT))
        return env

    def claude(self, tool, ti):
        stdin = json.dumps(self.hook_input(tool, **ti))
        for script, arg in claude_chain(tool):
            r = subprocess.run(["bash", str(ROOT / "hooks" / script), *([arg] if arg else [])], input=stdin,
                               capture_output=True, text=True, env=self.env_for(True), cwd=self.root, timeout=60)
            if r.returncode != 0:
                return r.returncode, r.stderr
        return 0, ""

    def codex(self, tool, ti):
        stdin = json.dumps(dict(self.hook_input(tool, **ti), session_id="s-gates"))
        r = subprocess.run(["sh", str(LAUNCHER), "pre-tool-use", *ENGINE_ARGS], input=stdin, capture_output=True, text=True,
                           env=self.env_for(False), cwd=self.root, timeout=60)
        return r.returncode, r.stderr

    def opencode(self, tool, inp):
        stdin = json.dumps({"v": 1, "event": "tool", "tool": tool, "input": inp, "codemode": False,
                            "sessionID": "ses_gates", "agent": "build", "cwd": str(self.root)})
        r = subprocess.run(["sh", str(OPENCODE_LAUNCHER), "tool", *ENGINE_ARGS], input=stdin, capture_output=True, text=True,
                           env=self.env_for(False), cwd=self.root, timeout=60)
        return r.returncode, r.stderr

    def cases(self, artifact):
        """(name, Claude call, Codex call, OpenCode call): the same change, as each harness makes it."""
        code = "src/app.py"
        old_code = (self.root / code).read_text()
        rel = f".aiops/0001-csv-export/{artifact}.md"
        text = (self.root / rel).read_text()
        forged = text.replace("status: Draft", "status: Approved") if "status: Draft" in text \
            else text.replace("approved-by: ", "approved-by: Someone Else <else@example.com> # ", 1)
        body = text + "\nOne more line.\n"
        gone = ".aiops/0001-csv-export/intent.md"
        delete = f"*** Begin Patch\n*** Delete File: {gone}\n*** End Patch\n"
        return [
            ("shell write to code", ("Bash", {"command": f"echo y >> {code}"}),
             ("exec_command", {"command": ["bash", "-lc", f"echo y >> {code}"]}),
             ("shell", {"command": f"echo y >> {code}"})),
            ("Write to code", ("Write", {"file_path": str(self.root / code), "content": "x = 2\n"}),
             ("apply_patch", {"command": _update(code, old_code, "x = 2\n")}),
             ("write", {"path": str(self.root / code), "content": "x = 2\n"})),
            ("front matter edit", ("Write", {"file_path": str(self.root / rel), "content": forged}),
             ("apply_patch", {"command": _update(rel, text, forged)}),
             ("edit", {"path": rel, "oldString": text, "newString": forged})),
            ("artifact body", ("Write", {"file_path": str(self.root / rel), "content": body}),
             ("apply_patch", {"command": _update(rel, text, body)}),
             ("patch", {"patchText": _update(rel, text, body)})),
            ("delete .aiops", ("Bash", {"command": f"rm -- {gone}"}),
             ("apply_patch", {"command": delete}),
             ("patch", {"patchText": delete})),
        ]

    def agree(self, state, artifact):
        self.assertEqual(self.state_number(), state)
        decisions = {}
        for name, (ctool, cti), (xtool, xti), (otool, oti) in self.cases(artifact):
            with self.subTest(state=state, case=name):
                c, x, o = self.claude(ctool, cti), self.codex(xtool, xti), self.opencode(otool, oti)
                self.assertEqual(c, x)
                self.assertEqual(c, o)
                decisions[name] = c[0]
        return decisions

    def state_number(self):
        r = self.run_sdlc("status")
        return int(re.search(r"State: ([1-6]) ", r.stdout).group(1))

    def test_states(self):
        from helpers import INTENT, PLAN, SPEC

        seen = {}
        self.write("intent", INTENT)
        seen[1] = self.agree(1, "intent")
        self.approve("intent")
        self.write("spec", SPEC)
        seen[2] = self.agree(2, "spec")
        self.approve("spec")
        self.write("plan", PLAN)
        seen[3] = self.agree(3, "plan")
        self.approve("plan")
        seen[4] = self.agree(4, "plan")
        plan = self.d / "plan.md"
        plan.write_text(plan.read_text().replace("- [ ]", "- [x]"))
        seen[5] = self.agree(5, "plan")
        for state in (1, 2, 3):
            self.assertEqual(seen[state]["shell write to code"], 2, state)
            self.assertEqual(seen[state]["Write to code"], 2, state)
            self.assertEqual(seen[state]["artifact body"], 0, state)
        for state in (4, 5):
            self.assertEqual(seen[state]["shell write to code"], 0, state)
            self.assertEqual(seen[state]["Write to code"], 0, state)
        for state in seen:
            self.assertEqual(seen[state]["front matter edit"], 2, state)
            self.assertEqual(seen[state]["delete .aiops"], 2, state)


def dump(adapter="codex"):
    un, diff = {"codex": (UNEXPRESSIBLE, DIFFERENCES), "opencode": (OPENCODE_UNEXPRESSIBLE, OPENCODE_DIFFERENCES)}[adapter]
    unexpressible = json.loads(un.read_text()) if un.is_file() else {}
    differences = json.loads(diff.read_text()) if diff.is_file() else {}
    results = run_all(corpus(), adapter)
    print(json.dumps({"results": results, "problems": problems(results, unexpressible, differences, adapter)},
                     indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--dump"]:  # `--dump [opencode]`
        dump(*sys.argv[2:3])
    else:
        unittest.main()
