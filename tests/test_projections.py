"""The projection engine and its install-state ledger (intent 0035)."""

import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import subprocess
import sys

from helpers import SDLC, HomeIsolation, PlacedEngine, RepoCase


def snapshot(root):
    """Every path under root (links as their target text, files as bytes, dirs as None)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            rel = str(p.relative_to(root))
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_dir():
                out[rel] = None
            else:
                out[rel] = p.read_bytes()
    return out


class TmpRoot(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        self.saves = []

    def tearDown(self):
        self._tmp.cleanup()
        super().tearDown()

    def save(self, ledger):
        import copy

        self.saves.append(copy.deepcopy(ledger))

    def apply(self, *specs, ledger=None):
        from sdlc_engine import projections as P

        ledger = {} if ledger is None else ledger
        actions = P.plan(self.root, list(specs), ledger)
        P.apply(self.root, actions, ledger, self.save)
        return ledger

    def assertRefused(self, fn, *needles):
        from sdlc_engine import projections as P

        before = snapshot(self.root)
        with self.assertRaises(P.ProjectionRefused) as cm:
            fn()
        msg = str(cm.exception)
        self.assertIn("Procedure:", msg)
        for n in needles:
            self.assertIn(n, msg)
        self.assertEqual(snapshot(self.root), before)
        return msg


class Registry(TmpRoot):
    """S2 (AC-3): the `sdlc-` rule and path confinement, before any I/O."""

    def test_prefix_refused(self):
        from sdlc_engine import projections as P

        cases = [
            P.Projection("codex", "file", "docs/notes.md", content=b"x"),
            P.Projection("codex", "symlink", ".agents/skills/intent", content="../../skills/intent"),
            P.Projection("gemini", "json-keys", "settings.json", names=(("hooks",),), content=(1,)),
            P.Projection("codex", "toml-tables", "config.toml", names=("mcp_servers.engine",), content=("a = 1\n",)),
        ]
        for spec in cases:
            with self.subTest(spec=spec):
                self.assertRefused(lambda: P.plan(self.root, [spec], {}), "sdlc-")

    def test_md_region_is_exempt_and_registered_projections_conform(self):
        from sdlc_engine import projections as P

        P.check(P.Projection("codex", "md-region", "AGENTS.md", names=("codex",), content="x\n"))
        for harness in P.SUPPORTED:
            for spec in P.desired(harness):
                P.check(spec)  # every registered projection carries the prefix (or v1 markers)

    def test_unknown_kind_and_escaping_paths_refused(self):
        from sdlc_engine import projections as P

        for path in ("../sdlc-x", "/tmp/sdlc-x", "a//sdlc-x", "a/./sdlc-x", ""):
            with self.subTest(path=path):
                self.assertRefused(lambda: P.plan(self.root, [P.Projection("codex", "file", path, content=b"")], {}))
        self.assertRefused(lambda: P.plan(self.root, [P.Projection("codex", "zip", "sdlc-x", content=b"")], {}))


class FileKinds(TmpRoot):
    """S2 (AC-2, AC-3): whole files and symlinks, created and removed only as recorded."""

    FILE = ".agents/skills/sdlc-intent/SKILL.md"
    LINK = ".agents/skills/sdlc-plan"

    def spec(self, harness="codex", content=b"skill\r\n"):
        from sdlc_engine import projections as P

        return P.Projection(harness, "file", self.FILE, content=content)

    def link(self, target="../../skills/plan", harness="codex"):
        from sdlc_engine import projections as P

        return P.Projection(harness, "symlink", self.LINK, content=target)

    def test_greenfield_apply_then_remove_round_trip(self):
        from sdlc_engine import projections as P

        (self.root / "skills" / "plan").mkdir(parents=True)
        before = snapshot(self.root)
        ledger = self.apply(self.spec(), self.link())
        self.assertEqual((self.root / self.FILE).read_bytes(), b"skill\r\n")
        self.assertEqual(os.readlink(self.root / self.LINK), "../../skills/plan")
        self.assertEqual(ledger[self.FILE]["kind"], "file")
        self.assertEqual(ledger[self.LINK]["owners"]["codex"]["target"], "../../skills/plan")
        self.assertEqual(len(self.saves), 2)  # saved after each target
        self.assertEqual({r[3] for r in P.status(self.root, ledger)}, {"current"})
        removed, kept = P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual((sorted(removed), kept), (sorted([self.FILE, self.LINK]), []))
        self.assertEqual(ledger, {})
        self.assertEqual(snapshot(self.root), before)

    def test_reapply_is_a_noop(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec())
        once = snapshot(self.root)
        actions = P.plan(self.root, [self.spec()], ledger)
        self.assertEqual([a.op for a in actions], ["noop"])
        P.apply(self.root, actions, ledger, self.save)
        self.assertEqual(snapshot(self.root), once)

    def test_refusals(self):
        from sdlc_engine import projections as P

        target = self.root / self.FILE
        target.parent.mkdir(parents=True)
        target.write_bytes(b"mine\n")
        self.assertRefused(lambda: P.plan(self.root, [self.spec()], {}), self.FILE, "not recorded")
        (self.root / self.LINK).symlink_to("elsewhere")
        self.assertRefused(lambda: P.plan(self.root, [self.link()], {}), self.LINK)
        os.unlink(self.root / self.LINK)
        self.assertRefused(lambda: P.plan(self.root, [self.link("../../../../etc")], {}), "outside")
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (self.root / "ext").symlink_to(outside.name)
        self.assertRefused(
            lambda: P.plan(self.root, [P.Projection("codex", "file", "ext/sdlc-x", content=b"x")], {}), "symlink"
        )
        self.assertEqual(os.listdir(outside.name), [])

    def test_modified_is_kept_and_reported(self):
        from sdlc_engine import projections as P

        (self.root / "skills" / "plan").mkdir(parents=True)
        ledger = self.apply(self.spec(), self.link())
        (self.root / self.FILE).write_bytes(b"edited\n")
        os.unlink(self.root / self.LINK)
        os.symlink("../../skills/other", self.root / self.LINK)
        rows = {r[0]: r[3] for r in P.status(self.root, ledger)}
        self.assertEqual(rows, {self.FILE: "modified", self.LINK: "modified"})
        self.assertEqual({a.op for a in P.plan(self.root, [self.spec(content=b"v2\n"), self.link()], ledger)}, {"keep"})
        removed, kept = P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual((removed, sorted(kept)), ([], sorted([self.FILE, self.LINK])))
        self.assertEqual((self.root / self.FILE).read_bytes(), b"edited\n")
        self.assertIn(self.FILE, ledger)  # left recorded

    def test_missing_and_stale(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec())
        rows = P.status(self.root, ledger, desired=[self.spec(content=b"v2\n")])
        self.assertEqual(rows[0][3], "stale")
        (self.root / self.FILE).unlink()
        self.assertEqual(P.status(self.root, ledger)[0][3], "missing")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["create"])

    def test_shared_file_kept_until_last_owner(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec("codex"), self.spec("opencode"))
        self.assertEqual(sorted(ledger[self.FILE]["owners"]), ["codex", "opencode"])
        P.remove(self.root, "codex", ledger, self.save)
        self.assertTrue((self.root / self.FILE).exists())
        P.remove(self.root, "opencode", ledger, self.save)
        self.assertFalse((self.root / self.FILE).exists())


class JsonKeys(TmpRoot):
    """S3 (AC-2, AC-3): owned keys spliced into the text; everything else byte-identical."""

    PATH = "settings.json"

    def spec(self, names=(("sdlc-engine",),), values=({"command": "sdlc", "args": ["hook"]},), harness="gemini"):
        from sdlc_engine import projections as P

        return P.Projection(harness, "json-keys", self.PATH, names=tuple(names), content=tuple(values))

    def put(self, text):
        (self.root / self.PATH).write_bytes(text.encode())
        return text.encode()

    FIXTURES = {
        "indent2": '{\n  "theme": "dark",\n  "list": [1, 2]\n}\n',
        "indent4_crlf": '{\r\n    "theme": "dark"\r\n}\r\n',
        "tabs": '{\n\t"a": {\n\t\t"b": 1\n\t}\n}',
        "one_line_empty": "{}",
        "one_line": '{"a": 1, "b": "x"}\n',
        "unicode": '{\n  "name": "caf\u00e9 \\u00e9"\n}\n',
    }

    def test_round_trip_on_every_fixture(self):
        from sdlc_engine import projections as P

        for label, text in self.FIXTURES.items():
            for names, values in (
                ((("sdlc-engine",),), ({"command": "sdlc", "args": ["hook"]},)),
                ((("mcpServers", "sdlc-engine"),), ({"command": "sdlc"},)),  # a missing parent, created
                ((("sdlc-a",), ("sdlc-b",)), (1, "two")),
            ):
                with self.subTest(fixture=label, names=names):
                    original = self.put(text)
                    ledger = self.apply(self.spec(names, values))
                    new = (self.root / self.PATH).read_bytes()
                    doc = json.loads(new)
                    for name, value in zip(names, values):
                        cur = doc
                        for k in name:
                            cur = cur[k]
                        self.assertEqual(cur, value)
                    old_doc = json.loads(original)
                    for name in names:
                        doc_parent = doc
                        for k in name[:-1]:
                            doc_parent = doc_parent[k]
                        del doc_parent[name[-1]]
                    if names[0][0] == "mcpServers":
                        del doc["mcpServers"]
                    self.assertEqual(doc, old_doc)  # the rest of the document is unchanged
                    if "\r\n" in text:
                        self.assertNotIn(b"\n", new.replace(b"\r\n", b""))  # CRLF kept
                    self.assertEqual([r[3] for r in P.status(self.root, ledger)], ["current"])
                    self.assertEqual([a.op for a in P.plan(self.root, [self.spec(names, values)], ledger)], ["noop"])
                    removed, kept = P.remove(self.root, "gemini", ledger, self.save)
                    self.assertEqual((removed, kept, ledger), ([self.PATH], [], {}))
                    self.assertEqual((self.root / self.PATH).read_bytes(), original)

    def test_existing_parent_and_replace(self):
        from sdlc_engine import projections as P

        original = self.put('{\n  "mcpServers": {\n    "user": {"command": "x"}\n  }\n}\n')
        names = (("mcpServers", "sdlc-engine"),)
        ledger = self.apply(self.spec(names, ({"command": "sdlc"},)))
        v2 = self.spec(names, ({"command": "sdlc", "v": 2},))
        self.assertEqual(P.status(self.root, ledger, desired=[v2])[0][3], "stale")
        self.apply(v2, ledger=ledger)
        self.assertEqual(json.loads((self.root / self.PATH).read_text())["mcpServers"]["sdlc-engine"]["v"], 2)
        self.assertEqual(json.loads((self.root / self.PATH).read_text())["mcpServers"]["user"], {"command": "x"})
        P.remove(self.root, "gemini", ledger, self.save)
        self.assertEqual((self.root / self.PATH).read_bytes(), original)

    def test_greenfield_file_created_and_removed(self):
        from sdlc_engine import projections as P

        self.PATH = ".gemini/settings.json"
        ledger = self.apply(self.spec())
        self.assertEqual(json.loads((self.root / self.PATH).read_text()), {"sdlc-engine": {"args": ["hook"], "command": "sdlc"}})
        P.remove(self.root, "gemini", ledger, self.save)
        self.assertFalse((self.root / self.PATH).exists())
        self.assertEqual(snapshot(self.root), {})  # the directory it created is gone too

    def test_modified_kept_and_missing(self):
        from sdlc_engine import projections as P

        self.put('{"a": 1}\n')
        ledger = self.apply(self.spec())
        text = (self.root / self.PATH).read_text()
        (self.root / self.PATH).write_text(text.replace('"sdlc"', '"mine"'))
        self.assertEqual(P.status(self.root, ledger)[0][3], "modified")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["keep"])
        removed, kept = P.remove(self.root, "gemini", ledger, self.save)
        self.assertEqual((removed, kept), ([], [self.PATH]))
        self.put('{"a": 1}\n')
        self.assertEqual(P.status(self.root, ledger)[0][3], "missing")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["create"])

    def test_refusals(self):
        from sdlc_engine import projections as P

        for label, text in (
            ("duplicate", '{"a": 1, "a": 2}'),
            ("comment", '{\n  // note\n  "a": 1\n}'),
            ("trailing comma", '{"a": 1,}'),
            ("array root", "[1, 2]"),
            ("unrecorded key", '{"sdlc-engine": 1}'),
            ("parent not an object", '{"mcpServers": [1]}'),
        ):
            with self.subTest(label):
                self.put(text)
                names = (("mcpServers", "sdlc-engine"),) if label == "parent not an object" else (("sdlc-engine",),)
                self.assertRefused(lambda: P.plan(self.root, [self.spec(names, (1,))], {}), self.PATH)


try:
    import tomllib
except ImportError:  # Python 3.9, 3.10: the scanner alone decides, as at runtime
    tomllib = None

TOML_USER = (
    "# user config\n"
    'model = "o3"   # a comment\n'
    'notes = """\n'
    "[mcp_servers.sdlc-engine]\n"
    "not a header: inside a string\n"
    '"""\n'
    "raw = '''\n"
    "[[x]]\n"
    "'''\n"
    'quoted = "a [b] # c"\n'
    "list = [\n"
    "  1, # one\n"
    "  2,\n"
    "]\n"
    "point = { x = 1, y = [2, 3] }\n"
    "date = 1979-05-27 07:32:00Z\n"
    "\n"
    "[mcp_servers.user]\n"
    'command = "mine"\n'
    'args = ["--flag"]\n'
    "\n"
    "# trailing comment\n"
    '[profiles."a.b"]\n'
    "k = 'v'\n"
)


class TomlTables(TmpRoot):
    """S4 (AC-2, AC-3): whole `sdlc-*` tables inserted, replaced and removed by line."""

    PATH = ".codex/config.toml"
    NAME = "mcp_servers.sdlc-engine"
    BODY = 'command = "sdlc"\nargs = ["hook", "--x"]\n'

    def spec(self, body=BODY, name=NAME, harness="codex"):
        from sdlc_engine import projections as P

        return P.Projection(harness, "toml-tables", self.PATH, names=(name,), content=(body,))

    def put(self, data):
        if isinstance(data, str):
            data = data.encode()
        (self.root / self.PATH).parent.mkdir(parents=True, exist_ok=True)
        (self.root / self.PATH).write_bytes(data)
        return data

    def oracle(self, before, after, owned=None):
        """tomllib, where present: the document minus the owned table is unchanged."""
        if tomllib is None:
            return
        old, new = tomllib.loads(before.decode()), tomllib.loads(after.decode())
        got = new.get("mcp_servers", {}).pop("sdlc-engine", None)
        old.get("mcp_servers", {}).pop("sdlc-engine", None)  # an earlier version of the owned table
        if not new.get("mcp_servers") and "mcp_servers" not in old:
            new.pop("mcp_servers", None)
        self.assertEqual(new, old)
        if owned is not None:
            self.assertEqual(got, owned)

    def test_round_trip(self):
        from sdlc_engine import projections as P

        for label, text in (("user", TOML_USER), ("crlf", TOML_USER.replace("\n", "\r\n")), ("empty", ""),
                            ("no final newline", "a = 1")):
            with self.subTest(label):
                original = self.put(text)
                ledger = self.apply(self.spec())
                new = (self.root / self.PATH).read_bytes()
                self.assertTrue(new.startswith(original))
                if "\r\n" in text:
                    self.assertNotIn(b"\n", new.replace(b"\r\n", b""))
                self.oracle(original, new, {"command": "sdlc", "args": ["hook", "--x"]})
                self.assertEqual([r[3] for r in P.status(self.root, ledger)], ["current"])
                self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["noop"])
                P.remove(self.root, "codex", ledger, self.save)
                self.assertEqual((self.root / self.PATH).read_bytes(), original)

    def test_replace_in_place_keeps_user_tables_after_it(self):
        from sdlc_engine import projections as P

        self.put(TOML_USER)
        ledger = self.apply(self.spec())
        with (self.root / self.PATH).open("a") as f:
            f.write("\n[after]\nz = 1\n")
        with_after = (self.root / self.PATH).read_bytes()
        v2 = self.spec('command = "sdlc2"\n')
        self.assertEqual(P.status(self.root, ledger, desired=[v2])[0][3], "stale")
        self.apply(v2, ledger=ledger)
        new = (self.root / self.PATH).read_bytes()
        self.assertTrue(new.endswith(b"\n[after]\nz = 1\n"))
        self.oracle(with_after, new, {"command": "sdlc2"})
        P.remove(self.root, "codex", ledger, self.save)
        if tomllib:
            doc = tomllib.loads((self.root / self.PATH).read_text())
            self.assertEqual(doc["after"], {"z": 1})
            self.assertNotIn("sdlc-engine", doc["mcp_servers"])

    def test_greenfield_created_and_removed(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec())
        self.assertTrue((self.root / self.PATH).read_text().startswith("[mcp_servers.sdlc-engine]\n"))
        P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual(snapshot(self.root), {})

    def test_modified_kept(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec())
        text = (self.root / self.PATH).read_text()
        (self.root / self.PATH).write_text(text.replace('"sdlc"', '"mine"'))
        self.assertEqual(P.status(self.root, ledger)[0][3], "modified")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["keep"])
        self.assertEqual(P.remove(self.root, "codex", ledger, self.save), ([], [self.PATH]))

    def test_refusals(self):
        from sdlc_engine import projections as P

        cases = {
            "unrecorded": "[mcp_servers.sdlc-engine]\ncommand = 'x'\n",
            "dotted key": 'mcp_servers.sdlc-engine.command = "x"\n',
            "dotted under parent": '[mcp_servers]\nsdlc-engine.command = "x"\n',
            "inline table": 'mcp_servers = { sdlc-engine = { command = "x" } }\n',
            "ancestor value": "mcp_servers = 1\n",
            "array of tables": '[[mcp_servers.sdlc-engine]]\ncommand = "x"\n',
            "sub-table": '[mcp_servers.sdlc-engine.env]\nA = "1"\n',
            "unclassifiable": "this is not toml\n",
            "unterminated": 'a = """\nnever closed\n',
            "unterminated array": "a = [1,\n",
        }
        for label, text in cases.items():
            with self.subTest(label):
                self.put(text)
                self.assertRefused(lambda: P.plan(self.root, [self.spec()], {}), self.PATH)
        self.put(b"a = '\xff'\n")
        self.assertRefused(lambda: P.plan(self.root, [self.spec()], {}), "UTF-8")
        self.assertRefused(lambda: P.plan(self.root, [self.spec("[nested]\nx = 1\n")], {}), "body")


class BindLedger(PlacedEngine, RepoCase):
    """S5 (AC-1 to AC-5): bind/unbind record md-region projections in install-state; 0033 regions are adopted."""

    STATE = ".aiops/install-state.json"

    def ledger(self):
        return json.loads((self.root / self.STATE).read_text())["projections"]

    def bytes_of(self, *rels):
        return {r: (self.root / r).read_bytes() if (self.root / r).exists() else None for r in rels}

    def test_records_and_adopts(self):
        from sdlc_engine import bindings

        bindings.bind(self.root, "claude")  # as 0033 left it: a region, no ledger entry
        r = self.run_sdlc("bind", "codex")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Bound codex guidance in AGENTS.md.", r.stdout)
        st = json.loads((self.root / self.STATE).read_text())
        self.assertEqual(st["schema"], 2)
        owners = st["projections"]["AGENTS.md"]["owners"]
        self.assertEqual((st["projections"]["AGENTS.md"]["kind"], sorted(owners)), ("md-region", ["claude", "codex"]))
        region = bindings.parse_region((self.root / "AGENTS.md").read_text())
        self.assertEqual(owners["codex"]["sha256"], hashlib.sha256(region.sections["codex"].encode()).hexdigest())
        once = self.bytes_of("AGENTS.md", self.STATE)
        r = self.run_sdlc("bind", "codex")
        self.assertIn("already current", r.stdout)
        self.assertEqual(self.bytes_of("AGENTS.md", self.STATE), once)

    def test_unbind_restores_crlf_bytes(self):
        original = b"User rules\r\n\r\nMore\r\n"
        (self.root / "AGENTS.md").write_bytes(original)
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        r = self.run_sdlc("unbind", "codex")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Unbound codex guidance from AGENTS.md.", r.stdout)
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), original)
        self.assertNotIn("AGENTS.md", self.ledger())
        self.assertIn("No matching managed binding", self.run_sdlc("unbind", "codex").stdout)

    def test_shared_file_keeps_other_owner(self):
        self.run_sdlc("bind", "codex")
        self.run_sdlc("bind", "opencode")
        self.assertEqual(self.run_sdlc("unbind", "codex").returncode, 0)
        self.assertEqual(sorted(self.ledger()["AGENTS.md"]["owners"]), ["opencode"])
        text = (self.root / "AGENTS.md").read_text()
        self.assertIn("### Harness: opencode", text)
        self.assertNotIn("### Harness: codex", text)

    def test_dry_run_writes_nothing(self):
        before = self.bytes_of("AGENTS.md", self.STATE)
        r = self.run_sdlc("bind", "gemini", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GEMINI.md", r.stdout)
        self.assertIn("install-state.json", r.stdout)
        self.assertEqual(self.bytes_of("AGENTS.md", self.STATE), before)
        self.assertFalse((self.root / "GEMINI.md").exists())

    def test_without_aiops_matches_0033(self):
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        self.assertTrue((self.root / "AGENTS.md").exists())
        self.assertEqual(self.run_sdlc("unbind", "codex").returncode, 0)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.assertFalse((self.root / ".aiops").exists())

    def test_malformed_markers_refused_without_writes(self):
        (self.root / "AGENTS.md").write_text("x\n<!-- zouj-ai-sdlc:begin v1 -->\nno end\n")
        before = self.bytes_of("AGENTS.md", self.STATE)
        for cmd in ("bind", "unbind"):
            r = self.run_sdlc(cmd, "codex")
            self.assertEqual(r.returncode, 1, cmd)
            self.assertIn("refused", r.stderr)
            self.assertIn("Procedure:", r.stderr)
        self.assertEqual(self.bytes_of("AGENTS.md", self.STATE), before)

    def test_agent_filter(self):
        before = self.bytes_of("AGENTS.md", self.STATE)
        r = self.run_sdlc("bind", "codex", env={"CLAUDECODE": "1"})  # state 1: the read-only lock holds
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("-I", r.stderr)  # the human's terminal command
        self.assertIn("bind codex", r.stderr)
        self.assertEqual(self.bytes_of("AGENTS.md", self.STATE), before)
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)  # the human's own run
        r = self.run_sdlc("unbind", "codex", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("unbind codex", r.stderr)
        self.assertIn("### Harness: codex", (self.root / "AGENTS.md").read_text())
        self.to_execution()
        # 0039 R-13: codex's hooks and launcher are human-owned, so the agent's unbind is refused even in state 4
        r = self.run_sdlc("unbind", "codex", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(".codex/hooks.json", r.stderr)
        self.assertIn("unbind codex", r.stderr)

    def test_non_markdown_kinds_need_a_ledger(self):
        import contextlib
        import io
        from unittest.mock import patch

        from sdlc_engine import cli
        from sdlc_engine import projections as P

        shutil.rmtree(self.root / ".aiops")
        spec = P.Projection("gemini", "json-keys", "settings.json", names=(("sdlc-x",),), content=(1,))
        err = io.StringIO()
        with patch.object(P, "desired", return_value=[spec]), patch.object(cli, "project_root", return_value=self.root), \
                contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["bind", "gemini"]), 1)
        self.assertIn("sdlc init", err.getvalue())
        self.assertFalse((self.root / "settings.json").exists())
        self.assertFalse((self.root / ".aiops").exists())


class LedgerTamper(TmpRoot):
    """Review round 1, H-1: a recorded entry is re-validated before remove() reads or deletes it and before
    status() reads it: a relative path inside the root, no symlinked parent, the `sdlc-` rule, a known kind."""

    def setUp(self):
        super().setUp()
        self.outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.outside, True)
        self.victim = self.outside / "victim.txt"
        self.victim.write_bytes(b"precious\n")
        self.hash = hashlib.sha256(b"precious\n").hexdigest()

    def tampered(self):
        (self.root / "README.md").write_bytes(b"precious\n")
        os.symlink(str(self.outside), self.root / "sdlc-dir")
        return {
            "path outside the root": {"../" + self.outside.name + "/victim.txt": {"kind": "file", "owners": {
                "codex": {"sha256": self.hash}}}},
            "symlinked parent": {"sdlc-dir/victim.txt": {"kind": "file", "owners": {"codex": {"sha256": self.hash}}}},
            "no sdlc- prefix": {"README.md": {"kind": "file", "owners": {"codex": {"sha256": self.hash}}}},
            "unknown kind": {"sdlc-x": {"kind": "zip", "owners": {"codex": {"sha256": self.hash}}}},
            "json key without prefix": {"s.json": {"kind": "json-keys", "owners": {"codex": {"names": [["a"]]}}}},
            "toml table without prefix": {"c.toml": {"kind": "toml-tables", "owners": {"codex": {"names": ["a.b"]}}}},
            "md-region outside the guidance files": {"README.md": {"kind": "md-region", "owners": {"codex": {}}}},
        }

    def test_remove_refuses_with_zero_writes(self):
        import copy

        from sdlc_engine import projections as P

        cases = self.tampered()
        for label, ledger in cases.items():
            with self.subTest(label):
                before, saved = copy.deepcopy(ledger), len(self.saves)
                snap = snapshot(self.root)
                with self.assertRaises(P.ProjectionRefused) as cm:
                    P.remove(self.root, "codex", ledger, self.save)
                self.assertIn("Procedure:", str(cm.exception))
                self.assertEqual((ledger, len(self.saves)), (before, saved))
                self.assertEqual(snapshot(self.root), snap)
                self.assertTrue(self.victim.exists())
                self.assertEqual((self.root / "README.md").read_bytes(), b"precious\n")

    def test_status_reports_modified_without_following(self):
        from sdlc_engine import projections as P

        for label, ledger in self.tampered().items():
            with self.subTest(label):
                self.assertEqual([r[3] for r in P.status(self.root, ledger)], ["modified"])

    def test_outside_sibling_is_refused(self):
        """The exact reproduction: `../outside/victim.txt`, a directory beside the root."""
        from sdlc_engine import projections as P

        sibling = self.root.parent / f"{self.root.name}-outside"
        sibling.mkdir()
        self.addCleanup(shutil.rmtree, sibling, True)
        (sibling / "victim.txt").write_bytes(b"precious\n")
        ledger = {f"../{sibling.name}/victim.txt": {"kind": "file", "owners": {"codex": {"sha256": self.hash}}}}
        with self.assertRaises(P.ProjectionRefused):
            P.remove(self.root, "codex", ledger, self.save)
        self.assertTrue((sibling / "victim.txt").exists())
        self.assertEqual(P.status(self.root, ledger)[0][3], "modified")


class LedgerTamperCli(PlacedEngine, RepoCase):
    """H-1 through the CLI: `sdlc unbind` exits non-zero and writes nothing; `list-installed` reads `modified`."""

    def test_unbind_refuses_and_list_installed_reports_modified(self):
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        (self.root / "README.md").write_bytes(b"precious\n")
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"]["README.md"] = {"kind": "file", "owners": {"codex": {
            "sha256": hashlib.sha256(b"precious\n").hexdigest()}}}
        state.write_text(json.dumps(st))
        before = {p: (self.root / p).read_bytes() for p in ("README.md", "AGENTS.md", ".aiops/install-state.json")}
        r = self.run_sdlc("unbind", "codex")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("README.md", r.stderr)
        self.assertIn("Procedure:", r.stderr)
        self.assertEqual({p: (self.root / p).read_bytes() for p in before}, before)
        r = self.run_sdlc("list-installed")
        self.assertRegex(r.stdout, r"modified\s+README\.md \(file, codex\)")


class EditedMarkdown(PlacedEngine, RepoCase):
    """Review round 1, L-2: an edited section is regenerated by `bind` (as in 0033) and kept by upgrade and repair."""

    def test_bind_regenerates_upgrade_and_repair_keep(self):
        from sdlc_engine import bindings

        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        agents = self.root / "AGENTS.md"
        original = agents.read_text()
        edited = original.replace("advisory", "EDITED-BY-USER", 1)
        self.assertNotEqual(edited, original)
        agents.write_text(edited)
        rows = self.run_sdlc("list-installed").stdout
        self.assertRegex(rows, r"modified\s+AGENTS\.md \(md-region, codex\)")
        for cmd in (("repair", "--yes"), ("upgrade", "--yes")):
            r = self.run_sdlc(*cmd)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(agents.read_text(), edited, cmd)
        self.assertIn("kept AGENTS.md (codex)", r.stdout)
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        self.assertEqual(agents.read_text(), original)
        self.assertNotIn("EDITED-BY-USER", bindings.parse_region(agents.read_text()).sections["codex"])


class LedgerMetadataTamper(TmpRoot):
    """Review round 2 (R2-1 to R2-4): the owner fields remove() acts on are validated too, before any read, change
    or deletion: `seps`, `created_dirs`, `created_parents`, `empty_inner`, `created_file`, and dict-shaped entries."""

    TABLE = "[sdlc-x]\na = 1\n"
    USER = '[user]\nkey = "precious"\n\n'

    def setUp(self):
        super().setUp()
        self.outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.outside, True)
        (self.outside / "empty").mkdir()
        (self.root / "c.toml").write_text(self.USER + self.TABLE)
        (self.root / "s.json").write_text('{"user": {"sdlc-x": 1}}\n')
        (self.root / "other").mkdir()
        (self.root / "real").mkdir()
        os.symlink("real", self.root / "linkdir")

    def toml(self, **extra):
        from sdlc_engine import projections as P

        owner = {"names": ["sdlc-x"], "sha256": P.sha256(self.TABLE)}
        owner.update(extra)
        return {"c.toml": {"kind": "toml-tables", "owners": {"codex": owner}}}

    def json_entry(self, **extra):
        from sdlc_engine import projections as P

        owner = {"names": [["user", "sdlc-x"]], "sha256": P._canon([("user", "sdlc-x")], [1])}
        owner.update(extra)
        return {"s.json": {"kind": "json-keys", "owners": {"codex": owner}}}

    def gone(self, dirs, path="sdlc-a/sdlc-gone"):
        return {path: {"kind": "file", "owners": {"codex": {"sha256": "0", "created_dirs": dirs}}}}

    def cases(self):
        return {
            "R2-1 seps holding user content": self.toml(seps={"sdlc-x": self.USER}),
            "R2-1 seps for an unrecorded name": self.toml(seps={"user": "\n"}),
            "R2-1 seps not a dict": self.toml(seps=["\n"]),
            "R2-2 created_dirs absolute": self.gone([str(self.outside / "empty")]),
            "R2-2 created_dirs escaping": self.gone([f"../{self.outside.name}/empty"]),
            "R2-2 created_dirs not an ancestor": self.gone(["other"]),
            "R2-2 created_dirs the path itself": self.gone(["sdlc-a/sdlc-gone"]),
            "R2-2 created_dirs through a symlink": self.gone(["linkdir"], path="linkdir/sdlc-gone"),
            "R2-2 created_dirs not a list": self.gone("sdlc-a"),
            "R2-3 created_parents not a prefix": self.json_entry(created_parents=[["other"]]),
            "R2-3 created_parents the name itself": self.json_entry(created_parents=[["user", "sdlc-x"]]),
            "R2-3 created_parents empty": self.json_entry(created_parents=[[]]),
            "R2-3 empty_inner not whitespace": self.json_entry(empty_inner={'["user"]': '"k": 1'}),
            "R2-3 created_file not a bool (json)": self.json_entry(created_file="yes"),
            "R2-3 created_file not a bool (toml)": self.toml(created_file=1),
            "R2-4 entry is a list": {"sdlc-x": ["codex"]},
            "R2-4 entry is null": {"sdlc-x": None},
            "R2-4 owners is a list": {"sdlc-x": {"kind": "file", "owners": ["codex"]}},
            "R2-4 owner is a list": {"sdlc-x": {"kind": "file", "owners": {"codex": ["x"]}}},
        }

    def test_remove_refuses_with_zero_writes(self):
        import copy

        from sdlc_engine import projections as P

        for label, ledger in self.cases().items():
            with self.subTest(label):
                before, saved, snap = copy.deepcopy(ledger), len(self.saves), snapshot(self.root)
                outside = snapshot(self.outside)
                with self.assertRaises(P.ProjectionRefused) as cm:
                    P.remove(self.root, "codex", ledger, self.save)
                self.assertIn("Procedure:", str(cm.exception))
                self.assertEqual((ledger, len(self.saves)), (before, saved))
                self.assertEqual(snapshot(self.root), snap)
                self.assertEqual(snapshot(self.outside), outside)

    def test_status_reports_modified(self):
        from sdlc_engine import projections as P

        for label, ledger in self.cases().items():
            with self.subTest(label):
                rows = P.status(self.root, ledger)
                self.assertTrue(rows)
                self.assertEqual({r[3] for r in rows}, {"modified"})

    def test_valid_metadata_still_removes(self):
        """The checks don't refuse what the engine itself records: apply, then remove, round-trips."""
        from sdlc_engine import projections as P

        (self.root / "c.toml").write_text("a = 1")
        (self.root / "s.json").write_text("{}")
        before = snapshot(self.root)
        ledger = self.apply(
            P.Projection("codex", "toml-tables", "c.toml", ("sdlc-x",), ("b = 2\n",)),
            P.Projection("codex", "json-keys", "s.json", (("mcp", "sdlc-x"),), (1,)),
            P.Projection("codex", "file", "sdlc-a/deep/sdlc-f", content=b"x"),
        )
        self.assertEqual({r[3] for r in P.status(self.root, ledger)}, {"current"})
        P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual(snapshot(self.root), before)

    def test_toml_delete_postcondition(self):
        """A seps value that passes validation still can't make delete() drop anything but newlines."""
        from sdlc_engine import projections as P

        (self.root / "c.toml").write_text("k = 1\n" + self.TABLE)
        owner = {"names": ["sdlc-x"], "seps": {"sdlc-x": "\n"}}
        before = (self.root / "c.toml").read_bytes()
        P.TomlKind().delete(self.root, "c.toml", owner, {})
        # The newline before the table is the user's own (no blank line there), so it stays (0036 R3-2).
        self.assertEqual((self.root / "c.toml").read_text(), "k = 1\n")
        (self.root / "c.toml").write_bytes(before)
        with self.assertRaises(P.ProjectionRefused):
            P.TomlKind().delete(self.root, "c.toml", dict(owner, seps={"sdlc-x": "k = 1\n"}), {})
        self.assertEqual((self.root / "c.toml").read_bytes(), before)


class LedgerMalformedCli(PlacedEngine, RepoCase):
    """R2-4 through the CLI: a ledger entry that isn't a dict never ends in a traceback."""

    def test_no_traceback_and_zero_writes(self):
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"]["sdlc-x"] = ["codex"]
        state.write_text(json.dumps(st))
        before = state.read_bytes()
        for cmd in (("list-installed",), ("unbind", "codex"), ("repair", "--yes"), ("upgrade", "--dry-run")):
            with self.subTest(cmd):
                r = self.run_sdlc(*cmd)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(state.read_bytes(), before)
        r = self.run_sdlc("list-installed")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"modified\s+sdlc-x ")
        r = self.run_sdlc("unbind", "codex")
        self.assertEqual(r.returncode, 1)
        self.assertIn("sdlc-x", r.stderr)
        self.assertIn("Procedure:", r.stderr)
        self.assertIn("### Harness: codex", (self.root / "AGENTS.md").read_text())

    def test_guidance_entry_not_a_dict(self):
        """Region adoption reads the guidance targets' entries before anything else: one that isn't a dict is reported
        and refused, never a traceback, and nothing is written."""
        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"]["AGENTS.md"] = ["codex"]
        state.write_text(json.dumps(st))
        before = (state.read_bytes(), (self.root / "AGENTS.md").read_bytes())
        for cmd in (("list-installed",), ("unbind", "codex"), ("bind", "codex"), ("repair", "--yes"),
                    ("upgrade", "--dry-run")):
            with self.subTest(cmd):
                r = self.run_sdlc(*cmd)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual((state.read_bytes(), (self.root / "AGENTS.md").read_bytes()), before)
        self.assertRegex(self.run_sdlc("list-installed").stdout, r"modified\s+AGENTS\.md ")
        for cmd in (("unbind", "codex"), ("bind", "codex")):
            r = self.run_sdlc(*cmd)
            self.assertEqual(r.returncode, 1, cmd)
            self.assertIn("Procedure:", r.stderr)

    def test_toml_seps_through_unbind(self):
        """The round-2 reproduction: `sdlc unbind` exits 1 and the user's TOML table stays."""
        from sdlc_engine import projections as P

        self.assertEqual(self.run_sdlc("bind", "codex").returncode, 0)
        user, table = '[user]\nkey = "precious"\n\n', "[sdlc-x]\na = 1\n"
        (self.root / "c.toml").write_text(user + table)
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"]["c.toml"] = {"kind": "toml-tables", "owners": {"codex": {
            "names": ["sdlc-x"], "sha256": P.sha256(table), "seps": {"sdlc-x": user}}}}
        state.write_text(json.dumps(st))
        before = state.read_bytes()
        r = self.run_sdlc("unbind", "codex")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual((self.root / "c.toml").read_text(), user + table)
        self.assertEqual(state.read_bytes(), before)
        self.assertRegex(self.run_sdlc("list-installed").stdout, r"modified\s+c\.toml \(toml-tables, codex\)")


class SharedTargets(TmpRoot):
    """0036 S1 (0035 review round 3, LOW-5): `created_file` and `created_dirs` belong to the target's ledger entry, so a
    target several harnesses share is restored byte for byte whichever of them unbinds first."""

    ORDERS = (("codex", "gemini"), ("gemini", "codex"))

    def specs(self, harness, json_path="x/y/s.json", toml_path="x/y/c.toml"):
        from sdlc_engine import projections as P

        return [
            P.Projection(harness, "json-keys", json_path, (("mcp", f"sdlc-{harness}"),), ({"on": True},)),
            P.Projection(harness, "toml-tables", toml_path, (f"sdlc-{harness}",), (f"name = \"{harness}\"\n",)),
        ]

    def bind_all(self, ledger, first, second, **kw):
        self.apply(*self.specs(first, **kw), ledger=ledger)
        self.apply(*self.specs(second, **kw), ledger=ledger)

    def unbind(self, ledger, harness):
        from sdlc_engine import projections as P

        return P.remove(self.root, harness, ledger, self.save)

    def test_json_and_toml_restore_in_both_orders(self):
        for bind_order in self.ORDERS:
            for unbind_order in self.ORDERS:
                with self.subTest(bind=bind_order, unbind=unbind_order):
                    before, ledger = snapshot(self.root), {}
                    self.bind_all(ledger, *bind_order)
                    self.assertTrue((self.root / "x/y/s.json").exists())
                    self.unbind(ledger, unbind_order[0])
                    self.assertTrue((self.root / "x/y/c.toml").exists(), "the file stays while an owner remains")
                    self.unbind(ledger, unbind_order[1])
                    self.assertEqual(snapshot(self.root), before)
                    self.assertFalse((self.root / "x").exists())
                    self.assertEqual(ledger, {})

    def test_existing_files_keep_their_bytes(self):
        originals = {
            "LF": ({"s.json": b'{\n  "user": 1\n}\n', "c.toml": b"[user]\nk = 1\n"}),
            "CRLF": ({"s.json": b'{\r\n  "user": 1\r\n}\r\n', "c.toml": b"[user]\r\nk = 1\r\n"}),
        }
        for label, files in originals.items():
            for unbind_order in self.ORDERS:
                with self.subTest(label, unbind=unbind_order):
                    for name, data in files.items():
                        (self.root / name).write_bytes(data)
                    before, ledger = snapshot(self.root), {}
                    self.bind_all(ledger, "codex", "gemini", json_path="s.json", toml_path="c.toml")
                    self.assertNotEqual(snapshot(self.root), before)
                    for h in unbind_order:
                        self.unbind(ledger, h)
                    self.assertEqual(snapshot(self.root), before)

    def test_facts_on_the_entry_not_the_owners(self):
        ledger = {}
        self.bind_all(ledger, "codex", "gemini")
        dirs = set()
        for path in ("x/y/s.json", "x/y/c.toml"):
            entry = ledger[path]
            self.assertIs(entry.get("created_file"), True, path)
            dirs |= set(entry.get("created_dirs") or [])  # recorded on the target written first
            for harness, owner in entry["owners"].items():
                self.assertNotIn("created_file", owner, (path, harness))
                self.assertNotIn("created_dirs", owner, (path, harness))
        self.assertEqual(sorted(dirs), ["x", "x/y"])

    def test_file_and_symlink_controls(self):
        from sdlc_engine import projections as P

        for unbind_order in self.ORDERS:
            with self.subTest(unbind=unbind_order):
                before, ledger = snapshot(self.root), {}
                for h in unbind_order[::-1]:
                    self.apply(P.Projection(h, "file", "d/sdlc-f/SKILL.md", content=b"same\n"),
                               P.Projection(h, "symlink", "d/sdlc-l", content="../t"), ledger=ledger)
                for h in unbind_order:
                    self.unbind(ledger, h)
                self.assertEqual(snapshot(self.root), before)

    def test_legacy_owner_level_facts(self):
        """A ledger written by 0.6.0 keeps the facts on the owner that created the file: it is still restored, and
        the next write moves the facts to the entry."""
        for unbind_order in self.ORDERS:
            with self.subTest(unbind=unbind_order):
                before, ledger = snapshot(self.root), {}
                self.bind_all(ledger, "codex", "gemini")
                for entry in ledger.values():  # the 0.6.0 shape: the creator's owner record holds the facts
                    facts = {k: entry.pop(k) for k in ("created_file", "created_dirs") if k in entry}
                    entry["owners"]["codex"].update(facts)
                    entry["owners"]["gemini"].update({"created_file": False, "created_dirs": []})
                for h in unbind_order:
                    self.unbind(ledger, h)
                self.assertEqual(snapshot(self.root), before)
        ledger = {}
        self.apply(*self.specs("codex"), ledger=ledger)
        for entry in ledger.values():
            entry["owners"]["codex"].update({k: entry.pop(k) for k in ("created_file", "created_dirs")})
        self.apply(*self.specs("gemini"), ledger=ledger)
        self.assertEqual(sorted({d for e in ledger.values() for d in e.get("created_dirs") or []}), ["x", "x/y"])
        for entry in ledger.values():
            self.assertIs(entry["created_file"], True)
            self.assertFalse(any("created_file" in o or "created_dirs" in o for o in entry["owners"].values()))

    def test_entry_level_tamper_refused(self):
        import copy

        from sdlc_engine import projections as P

        tampered = {
            "a non-ancestor created_dirs": {"created_dirs": ["other"]},
            "an absolute created_dirs": {"created_dirs": [str(self.root.parent)]},
            "created_dirs not a list": {"created_dirs": "x"},
            "created_file not a bool": {"created_file": "yes"},
        }
        for label, facts in tampered.items():
            with self.subTest(label):
                self.root = Path(tempfile.mkdtemp(dir=self._tmp.name)).resolve()  # a clean tree per case
                ledger = {}
                self.bind_all(ledger, "codex", "gemini")
                ledger["x/y/c.toml"].update(facts)
                before, saved, snap = copy.deepcopy(ledger), len(self.saves), snapshot(self.root)
                with self.assertRaises(P.ProjectionRefused) as cm:
                    P.remove(self.root, "codex", ledger, self.save)
                self.assertIn("Procedure:", str(cm.exception))
                self.assertEqual((ledger, len(self.saves), snapshot(self.root)), (before, saved, snap))
                rows = {(r[0], r[2]): r[3] for r in P.status(self.root, ledger)}
                self.assertEqual(rows[("x/y/c.toml", "codex")], "modified")


class SharedReplaceRefused(TmpRoot):
    """0038 S3: 0037 review round 2, N-3 (spec R-8). A file codex and opencode co-own is replaced only when every
    owner still has what it recorded and every co-owner wants the new bytes; otherwise refused, nothing written."""

    FILE = ".agents/skills/sdlc-intent/SKILL.md"

    def spec(self, harness, content):
        from sdlc_engine import projections as P

        return P.Projection(harness, "file", self.FILE, content=content)

    def shared(self):
        return self.apply(self.spec("codex", b"v1\n"), self.spec("opencode", b"v1\n"))

    def refused(self, ledger):
        import copy

        from sdlc_engine import projections as P

        before, saves = copy.deepcopy(ledger), len(self.saves)
        self.assertRefused(lambda: P.plan(self.root, [self.spec("codex", b"v2\n")], ledger),
                           "shared with opencode", "want different content")
        self.assertEqual(ledger, before)
        self.assertEqual(len(self.saves), saves)
        self.assertEqual((self.root / self.FILE).read_bytes(), b"v1\n")

    def test_co_owner_wants_other_bytes(self):
        from unittest import mock

        from sdlc_engine import projections as P

        ledger = self.shared()
        with mock.patch.object(P, "_wants", return_value=b"other\n"):
            self.refused(ledger)
        with mock.patch.object(P, "_wants", return_value=b"v2\n"):  # the control: the same bytes move both
            self.apply(self.spec("codex", b"v2\n"), ledger=ledger)
        self.assertEqual((self.root / self.FILE).read_bytes(), b"v2\n")
        self.assertEqual(sorted(ledger[self.FILE]["owners"]), ["codex", "opencode"])

    def test_owner_shas_differ(self):
        from unittest import mock

        from sdlc_engine import projections as P

        ledger = self.shared()
        ledger[self.FILE]["owners"]["opencode"]["sha256"] = hashlib.sha256(b"older\n").hexdigest()
        with mock.patch.object(P, "_wants", return_value=b"v2\n"):
            self.refused(ledger)


class GeminiProjections(unittest.TestCase):
    """0038 S4 (R-1, R-2): gemini wants exactly codex's .agents/ files, and the bind list can't change any bytes."""

    def files(self, harness):
        from sdlc_engine import projections as P

        return {s.path: s.content for s in P.desired(harness) if s.kind == "file"}

    def test_desired_gemini_equals_codex_files(self):
        gemini = self.files("gemini")
        codex = {p: v for p, v in self.files("codex").items() if not p.startswith(".codex/")}  # 0039: its launcher
        self.assertEqual(gemini, codex)
        self.assertEqual(len(gemini), 28)
        self.assertEqual(sum(p.startswith(".agents/skills/") for p in gemini), 25)
        self.assertEqual(sum(p.startswith(".agents/sdlc-assets/") for p in gemini), 3)
        self.assertFalse([p for p in gemini if p.startswith(".gemini/") or "/agents/" in p])

    def test_bind_order_irrelevant_to_bytes(self):
        from sdlc_engine import canonical
        from sdlc_engine import projections as P

        base = canonical.packaged()
        mapping = canonical.load_mapping(harness="agents", base=base)
        self.assertEqual(mapping["bind"], ["codex", "gemini", "opencode"])
        rendered = canonical.render_projection(mapping, base, P._version())
        for bind in (["codex", "opencode"], ["opencode"], ["gemini"]):
            with self.subTest(bind):
                self.assertEqual(canonical.render_projection({**mapping, "bind": bind}, base, P._version()), rendered)


class SharedTargetsRound2(TmpRoot):
    """0036 review round 1: R3-1 (disjoint JSON parents) and R3-2 (a user-edited TOML separator)."""

    ORDERS = (("codex", "gemini"), ("gemini", "codex"))

    def json_specs(self, harness):
        from sdlc_engine import projections as P

        parent = {"codex": "x", "gemini": "y"}[harness]
        return [P.Projection(harness, "json-keys", "s.json", ((parent, f"sdlc-{harness}"),), ({"on": True},))]

    def toml(self, harness):
        from sdlc_engine import projections as P

        return P.Projection(harness, "toml-tables", "c.toml", (f"sdlc-{harness}",), (f"k = \"{harness}\"\n",))

    def unbind(self, ledger, harness):
        from sdlc_engine import projections as P

        return P.remove(self.root, harness, ledger, self.save)

    def test_disjoint_json_parents_both_orders(self):
        """R3-1: keys under different parents; the parent one owner created goes with it, and the other owner can
        still unbind (a stale `created_parents` entry used to lock it)."""
        for existing in (None, b'{\n  "user": 1\n}\n'):
            for order in self.ORDERS:
                with self.subTest(existing=bool(existing), order=order):
                    self.root = Path(tempfile.mkdtemp(dir=self._tmp.name)).resolve()
                    if existing:
                        (self.root / "s.json").write_bytes(existing)
                    before, ledger = snapshot(self.root), {}
                    for h in ("codex", "gemini"):
                        self.apply(*self.json_specs(h), ledger=ledger)
                    self.unbind(ledger, order[0])
                    import json as _json

                    doc = _json.loads((self.root / "s.json").read_text())
                    self.assertNotIn({"codex": "x", "gemini": "y"}[order[0]], doc)
                    self.unbind(ledger, order[1])
                    self.assertEqual((snapshot(self.root), ledger), (before, {}))

    def test_toml_user_deleted_the_blank_line(self):
        """R3-2, one owner: the user removed the blank line before our table and added a table after it; unbind keeps
        the user's own line ending."""
        (self.root / "c.toml").write_text("a = 1\n")
        ledger = self.apply(self.toml("codex"))
        text = (self.root / "c.toml").read_text()
        self.assertEqual(text, 'a = 1\n\n[sdlc-codex]\nk = "codex"\n')
        (self.root / "c.toml").write_text(text.replace("a = 1\n\n", "a = 1\n") + "[user]\nz = 9\n")
        self.unbind(ledger, "codex")
        self.assertEqual((self.root / "c.toml").read_text(), "a = 1\n[user]\nz = 9\n")

    def test_toml_user_deleted_the_blank_line_two_owners(self):
        """R3-2, two owners: whichever unbinds first, the user's final newline survives."""
        for order in self.ORDERS:
            with self.subTest(order=order):
                self.root = Path(tempfile.mkdtemp(dir=self._tmp.name)).resolve()
                (self.root / "c.toml").write_text("a = 1\n")
                ledger = {}
                self.apply(self.toml("codex"), ledger=ledger)
                self.apply(self.toml("gemini"), ledger=ledger)
                text = (self.root / "c.toml").read_text()
                (self.root / "c.toml").write_text(text.replace("a = 1\n\n", "a = 1\n", 1))
                for h in order:
                    self.unbind(ledger, h)
                self.assertEqual((self.root / "c.toml").read_text(), "a = 1\n")

    def test_toml_no_final_newline_then_a_user_table(self):
        """R3-2: the file had no final newline (a two-newline separator) and the user appended a table after ours:
        the user's table stays on its own line."""
        (self.root / "c.toml").write_text("a = 1")
        ledger = self.apply(self.toml("codex"))
        with (self.root / "c.toml").open("a") as f:
            f.write("[user]\nz = 9\n")
        self.unbind(ledger, "codex")
        self.assertEqual((self.root / "c.toml").read_text(), "a = 1\n[user]\nz = 9\n")


class SharedTargetsRound3(TmpRoot):
    """0036 review round 2: N-1 (a no-final-newline TOML shared by several owners), N-6 (the TOML postcondition
    guards on its own) and R3-4 (tampered facts refused before a bind writes)."""

    def toml(self, harness):
        from sdlc_engine import projections as P

        return P.Projection(harness, "toml-tables", "c.toml", (f"sdlc-{harness}",), (f"k = \"{harness}\"\n",))

    def test_no_final_newline_any_owners_any_order(self):
        """N-1: an existing file without a final newline comes back byte for byte, LF or CRLF, with two or three owners
        unbinding in every order (a separator moves to the table after it when its owner leaves first)."""
        import itertools

        from sdlc_engine import projections as P

        for original in (b"a = 1", b"a = 1\r\nb = 2", b"a = 1\n", b"a = 1\r\n"):
            for owners in (("codex", "gemini"), ("codex", "gemini", "opencode")):
                for order in itertools.permutations(owners):
                    with self.subTest(original=original, order=order):
                        self.root = Path(tempfile.mkdtemp(dir=self._tmp.name)).resolve()
                        (self.root / "c.toml").write_bytes(original)
                        ledger = {}
                        for h in owners:
                            self.apply(self.toml(h), ledger=ledger)
                        for h in order:
                            P.remove(self.root, h, ledger, self.save)
                        self.assertEqual(((self.root / "c.toml").read_bytes(), ledger), (original, {}))

    def test_postcondition_refuses_on_its_own(self):
        """N-6: if the separator logic ever cut the user's bytes, the postcondition refuses before writing."""
        from unittest import mock

        from sdlc_engine import projections as P

        (self.root / "c.toml").write_text("a = 1\n")
        ledger = self.apply(self.toml("codex"))
        before = (self.root / "c.toml").read_bytes()
        with mock.patch.object(P.TomlKind, "_cut", staticmethod(lambda sep, b, tail: b[-3:] + sep)):
            with self.assertRaises(P.ProjectionRefused):
                P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual((self.root / "c.toml").read_bytes(), before)

    def test_tampered_facts_refused_before_bind(self):
        """R3-4: a second owner's bind validates the recorded entry before merging its facts, so a tampered fact is
        refused with nothing written and nothing saved."""
        from sdlc_engine import projections as P

        for key, value in (("created_parents", 5), ("created_dirs", "abc"), ("created_file", "yes"),
                           ("empty_inner", [1])):
            with self.subTest(key):
                self.root = Path(tempfile.mkdtemp(dir=self._tmp.name)).resolve()
                ledger = {}
                self.apply(P.Projection("codex", "json-keys", "s.json", (("x", "sdlc-codex"),), (1,)), ledger=ledger)
                ledger["s.json"][key] = value
                before, saves = snapshot(self.root), len(self.saves)
                spec = P.Projection("gemini", "json-keys", "s.json", (("y", "sdlc-gemini"),), (2,))
                with self.assertRaises(P.ProjectionRefused):
                    P.apply(self.root, P.plan(self.root, [spec], ledger), ledger, self.save)
                with self.assertRaises(P.ProjectionRefused):
                    P.apply(self.root, [P.Action(spec, "create", None, b"", {})], ledger, self.save)
                self.assertEqual((snapshot(self.root), len(self.saves)), (before, saves))


class HarnessProjections(PlacedEngine, RepoCase):
    """0037 S4 (R-6 to R-10a): desired() adds the skill and agent files; bind's summary; the plugin warning."""

    STATE = ".aiops/install-state.json"

    def test_desired_per_harness(self):
        import time

        from sdlc_engine import projections as P

        want = {"claude": (25 + 12 + 4, (".claude/agents", ".claude/sdlc-assets", ".claude/skills")),
                "codex": (25 + 3, (".agents/sdlc-assets", ".agents/skills")),
                # 0040 R-10, R-11: the shared skills, then the 12 agents and the one template they reference
                "opencode": (25 + 3 + 12 + 1, (".agents/sdlc-assets", ".agents/skills", ".opencode/agents",
                                              ".opencode/sdlc-assets")),
                "gemini": (25 + 3, (".agents/sdlc-assets", ".agents/skills"))}  # 0038 R-2: was (0, ()) in 0037
        for harness, (count, tops) in want.items():
            with self.subTest(harness):
                start = time.monotonic()
                specs = P.desired(harness)
                self.assertLess(time.monotonic() - start, 0.5)
                self.assertEqual(specs[0].kind, "md-region")
                files = specs[1:-2] if harness in ("codex", "opencode") else specs[1:]  # 0039, 0040: hooks last
                self.assertEqual(len(files), count)
                self.assertTrue(all(s.kind == "file" and "/sdlc-" in "/" + s.path for s in files))
                self.assertEqual(tuple(sorted({"/".join(s.path.split("/")[:2]) for s in files})), tops)
                self.assertEqual([s.path for s in files], sorted(s.path for s in files))
        self.assertEqual([s.content for s in P.desired("codex")[1:-2]],
                         [s.content for s in P.desired("opencode")[1:] if s.path.startswith(".agents/")])

    def test_bind_codex_then_opencode_coown(self):
        for h in ("codex", "opencode"):
            r = self.run_sdlc("bind", h)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        led = json.loads((self.root / self.STATE).read_text())["projections"]
        entry = led[".agents/skills/sdlc-intent/SKILL.md"]
        self.assertEqual((entry["kind"], sorted(entry["owners"])), ("file", ["codex", "opencode"]))
        self.assertTrue((self.root / ".agents/sdlc-assets/templates/docs/adr.md").is_file())
        self.assertEqual(self.run_sdlc("unbind", "codex").returncode, 0)
        self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
        self.assertEqual(self.run_sdlc("unbind", "opencode").returncode, 0)
        self.assertFalse((self.root / ".agents").exists())

    def test_bind_without_aiops_stays_guidance_only(self):
        import tempfile as _t

        with _t.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            r = subprocess.run([sys.executable, SDLC, "bind", "codex"], cwd=tmp, capture_output=True, text=True,
                               env=self.env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("### Harness: codex", (Path(tmp) / "AGENTS.md").read_text())
            self.assertFalse((Path(tmp) / ".agents").exists())
            self.assertIn("sdlc init", r.stdout)

    def test_plugin_enabled_warns(self):
        (self.root / ".claude").mkdir()
        (self.root / ".claude" / "settings.json").write_text('{"enabledPlugins": {"zouj-ai-sdlc@zouj": true}}\n')
        r = self.run_sdlc("bind", "claude")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("appears twice", r.stdout)
        self.assertTrue((self.root / ".claude/skills/sdlc-intent/SKILL.md").is_file())
        self.assertTrue((self.root / ".claude/agents/sdlc-implementer.md").is_file())

    def test_summary_counts(self):
        r = self.run_sdlc("bind", "codex")
        self.assertIn("Bound codex guidance in AGENTS.md.", r.stdout)
        self.assertIn("25 in .agents/skills", r.stdout)
        self.assertIn("3 in .agents/sdlc-assets", r.stdout)
        from sdlc_engine.projections import CODEX_NOTE  # 0039 R-14: the first bind also prints the hooks' note

        note = CODEX_NOTE.replace("{engine}", r.stdout.partition("the engine they run (")[2].partition("):")[0])
        self.assertIn(note, r.stdout)
        self.assertLess(len(r.stdout.replace(note + "\n", "").splitlines()), 6, r.stdout)
        r = self.run_sdlc("bind", "codex")
        self.assertIn("already current", r.stdout)
        self.assertLess(len(r.stdout.splitlines()), 6, r.stdout)
        r = self.run_sdlc("unbind", "codex")
        self.assertIn("Unbound codex guidance from AGENTS.md.", r.stdout)
        self.assertIn("25 in .agents/skills", r.stdout)
        self.assertLess(len(r.stdout.splitlines()), 6, r.stdout)


class Boundaries(unittest.TestCase):
    """0035 R-12 (AC-5): the branch changes nothing under core/, guards/, hooks/, adapters/, the 911-decision corpus
    or defaults/protected-paths (and its packaged mirror); 0039 adds exactly ALLOWED_0039."""

    PROTECTED = (
        "lib/sdlc_engine/core/", "lib/sdlc_engine/guards/", "lib/sdlc_engine/adapters/", "hooks/",
        "tests/fixtures/guard-corpus.json", "defaults/protected-paths",
        "lib/sdlc_engine/resources/defaults/protected-paths", "lib/sdlc_engine/resources/hooks/",
    )

    def test_protected_paths_untouched(self):
        import subprocess

        from helpers import ROOT

        def git(*args):
            return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)

        if git("rev-parse", "--verify", "-q", "main").returncode != 0:
            self.skipTest("not a git checkout with main")
        changed = set()
        for args in (("diff", "--name-only", "main...HEAD"), ("diff", "--name-only", "HEAD"),
                     ("ls-files", "--others", "--exclude-standard")):
            changed |= set(git(*args).stdout.split())
        hits = sorted(c for c in changed if c.startswith(self.PROTECTED) and c not in self.ALLOWED)
        self.assertEqual(hits, [])

    # 0039 (its plan: the Codex adapter beside claude_code.py, R-13's two protected-paths lines in both copies)
    ALLOWED_0039 = frozenset((
        "lib/sdlc_engine/adapters/codex.py", "lib/sdlc_engine/adapters/codex_patch.py", "defaults/protected-paths",
        "lib/sdlc_engine/resources/defaults/protected-paths",
    ))
    # 0040 (spec R-2): the OpenCode adapter beside codex.py; R-13's lines go in the two protected-paths copies above
    ALLOWED_0040 = frozenset(("lib/sdlc_engine/adapters/opencode.py",))
    # 0048 (its plan): the audit log's call in claude_code.py, .aiops/logs/ guarded, and AuditSink's docstring
    ALLOWED_0048 = frozenset((
        "lib/sdlc_engine/adapters/claude_code.py", "lib/sdlc_engine/guards/paths.py", "lib/sdlc_engine/core/contracts.py",
    ))
    # 0051 S3 (its plan): the guards read the shipped lists from the package (core.lists.SHIPPED)
    ALLOWED_0051 = frozenset((
        "lib/sdlc_engine/core/lists.py", "lib/sdlc_engine/core/rules/bash.py", "lib/sdlc_engine/core/rules/files.py",
        "lib/sdlc_engine/core/rules/read.py", "lib/sdlc_engine/core/rules/tests.py",
    ))
    # 0052 (its plan): F2a's engine protection; S1 adds _engine_hits (human_only.py, bash.py, the re-export), S2 the
    # engines record's error and its G-FAIL-05 message (errors.py, port.py), S3 ToolCall.engine_roots (model.py), S5
    # the gate guard on the same roots (bounds.py, commands.py, edit.py)
    ALLOWED_0052 = frozenset((
        "lib/sdlc_engine/guards/human_only.py", "lib/sdlc_engine/guards/bash.py", "lib/sdlc_engine/guards/__init__.py",
        "lib/sdlc_engine/core/errors.py", "lib/sdlc_engine/core/port.py", "lib/sdlc_engine/core/model.py",
        "lib/sdlc_engine/guards/bounds.py", "lib/sdlc_engine/guards/commands.py", "lib/sdlc_engine/guards/edit.py",
    ))
    # 0053 S19 (its plan): the comment on the `py=` line of the plugin's hooks, in both copies
    ALLOWED_0053 = frozenset(base + name for base in ("hooks/", "lib/sdlc_engine/resources/hooks/") for name in (
        "engine.sh", "guard-bash.sh", "guard-deploy.sh", "guard-files.sh", "guard-read.sh", "guard-tests.sh",
        "post-edit-format.sh", "stop-verify.sh"))  # fmt: skip
    ALLOWED_0053 |= {"lib/sdlc_engine/guards/git_ops.py"}  # 0053 review round 2, M-B: the untracked hook files
    ALLOWED = ALLOWED_0039 | ALLOWED_0040 | ALLOWED_0048 | ALLOWED_0051 | ALLOWED_0052 | ALLOWED_0053


GROUP_PRE = {"matcher": "^(Bash)$", "hooks": [{"type": "command", "command": 'sh ".codex/sdlc-hook.sh" pre-tool-use',
                                              "timeout": 60, "statusMessage": "sdlc-guards"}]}
GROUP_STOP = {"hooks": [{"type": "command", "command": 'sh ".codex/sdlc-hook.sh" stop', "timeout": 600,
                         "statusMessage": "sdlc-stop-verify"}]}
USER_GROUP = '{"matcher": "Bash", "hooks": [{"type": "command", "command": "./mine.sh"}]}'


class JsonItems(TmpRoot):
    """0039 S6 (R-11, AC-3): matcher groups spliced into arrays of a shared `.codex/hooks.json`, removed byte for
    byte."""

    PATH = ".codex/hooks.json"

    def spec(self, items=None, harness="codex"):
        from sdlc_engine import projections as P

        items = items if items is not None else ((("hooks", "PreToolUse"), GROUP_PRE), (("hooks", "Stop"), GROUP_STOP))
        return P.Projection(harness, "json-items", self.PATH, names=tuple(p for p, _ in items),
                            content=tuple(v for _, v in items))

    def put(self, text):
        (self.root / ".codex").mkdir(exist_ok=True)
        (self.root / self.PATH).write_bytes(text.encode())
        return text.encode()

    FIXTURES = {
        "empty_object": "{}",
        "empty_object_nl": "{}\n",
        "empty_hooks": '{\n  "hooks": {}\n}\n',
        "empty_array": '{\n  "hooks": {\n    "PreToolUse": []\n  }\n}\n',
        "user_group": '{\n  "hooks": {\n    "PreToolUse": [\n      ' + USER_GROUP + '\n    ]\n  }\n}\n',
        "user_group_crlf": ('{\r\n  "hooks": {\r\n    "PreToolUse": [\r\n      ' + USER_GROUP
                            + '\r\n    ]\r\n  },\r\n  "other": 1\r\n}\r\n'),
        "indent4": '{\n    "x": true,\n    "hooks": {\n        "Stop": [\n            ' + USER_GROUP + '\n        ]\n    }\n}\n',
        "tabs": '{\n\t"hooks": {\n\t\t"PreToolUse": [\n\t\t\t' + USER_GROUP + '\n\t\t]\n\t}\n}\n',
        "no_final_newline": '{\n  "hooks": {\n    "PreToolUse": [\n      ' + USER_GROUP + '\n    ]\n  }\n}',
        "one_line": '{"hooks": {"PreToolUse": [' + USER_GROUP + '], "Stop": []}}',
    }

    def expected(self, original):
        doc = json.loads(original)
        hooks = doc.setdefault("hooks", {})
        hooks.setdefault("PreToolUse", []).append(GROUP_PRE)
        hooks.setdefault("Stop", []).append(GROUP_STOP)
        return doc

    def test_round_trip_on_every_fixture(self):
        from sdlc_engine import projections as P

        for label, text in self.FIXTURES.items():
            with self.subTest(fixture=label):
                original = self.put(text)
                ledger = self.apply(self.spec())
                new = (self.root / self.PATH).read_bytes()
                self.assertEqual(json.loads(new), self.expected(original))
                self.assertTrue(new.startswith(original[: original.find(b"[") + 1 if b"[" in original else 1]))
                if b"\r\n" in original:
                    self.assertNotIn(b"\n", new.replace(b"\r\n", b""))  # CRLF kept
                self.assertEqual([r[3] for r in P.status(self.root, ledger)], ["current"])
                self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["noop"])
                removed, kept = P.remove(self.root, "codex", ledger, self.save)
                self.assertEqual((removed, kept, ledger), ([self.PATH], [], {}))
                self.assertEqual((self.root / self.PATH).read_bytes(), original)

    def test_indentation_follows_the_file(self):
        self.put(self.FIXTURES["indent4"])
        self.apply(self.spec())
        text = (self.root / self.PATH).read_text()
        self.assertIn('\n            {\n                "hooks": [', text)  # the Stop array's items, 4 spaces deep
        self.put(self.FIXTURES["tabs"])
        self.apply(self.spec(), ledger={})
        self.assertIn('\n\t\t\t{\n\t\t\t\t"hooks": [', (self.root / self.PATH).read_text())

    def test_greenfield_file_created_and_removed(self):
        from sdlc_engine import projections as P

        ledger = self.apply(self.spec())
        text = (self.root / self.PATH).read_text()
        self.assertEqual(json.loads(text), self.expected("{}"))
        self.assertTrue(text.startswith('{\n  "hooks": {\n') and text.endswith("}\n"))
        P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual(snapshot(self.root), {})

    def test_replace_when_stale(self):
        from sdlc_engine import projections as P

        original = self.put(self.FIXTURES["user_group"])
        ledger = self.apply(self.spec())
        v2 = dict(GROUP_PRE, matcher="^(Bash|shell)$")
        spec2 = self.spec(((("hooks", "PreToolUse"), v2), (("hooks", "Stop"), GROUP_STOP)))
        self.assertEqual(P.status(self.root, ledger, desired=[spec2])[0][3], "stale")
        self.apply(spec2, ledger=ledger)
        doc = json.loads((self.root / self.PATH).read_text())
        self.assertEqual(doc["hooks"]["PreToolUse"], [json.loads(USER_GROUP), v2])
        P.remove(self.root, "codex", ledger, self.save)
        self.assertEqual((self.root / self.PATH).read_bytes(), original)

    def test_modified_kept_and_missing(self):
        from sdlc_engine import projections as P

        self.put(self.FIXTURES["user_group"])
        ledger = self.apply(self.spec())
        text = (self.root / self.PATH).read_text()
        (self.root / self.PATH).write_text(text.replace('"timeout": 600', '"timeout": 5'))
        self.assertEqual(P.status(self.root, ledger)[0][3], "modified")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["keep"])
        self.assertEqual(P.remove(self.root, "codex", ledger, self.save), ([], [self.PATH]))
        self.put(self.FIXTURES["user_group"])
        self.assertEqual(P.status(self.root, ledger)[0][3], "missing")
        self.assertEqual([a.op for a in P.plan(self.root, [self.spec()], ledger)], ["create"])

    def test_refusals(self):
        unrecorded = '{"hooks": {"Stop": [' + json.dumps(GROUP_STOP) + "]}}\n"
        for label, text, needle in (
            ("invalid JSON", '{"hooks": {', "strict JSON"),
            ("comments", '{"hooks": {} // x\n}', "strict JSON"),
            ("duplicate keys", '{"hooks": {}, "hooks": {}}', "duplicate key"),
            ("hooks not an object", '{"hooks": []}', "isn't an object"),
            ("event not an array", '{"hooks": {"PreToolUse": {}}}', "isn't an array"),
            ("top level not an object", "[]", "top level"),
            ("an unrecorded sdlc- group", unrecorded, "not recorded"),
        ):
            with self.subTest(label):
                self.put(text)
                self.assertRefused(lambda: self.apply(self.spec()), needle)
        self.put("{" + " " * (1 << 20) + "}")
        self.assertRefused(lambda: self.apply(self.spec()), "1 MiB")
        (self.root / self.PATH).unlink()
        (self.root / "real.json").write_text("{}")
        os.symlink("../real.json", self.root / self.PATH)
        self.assertRefused(lambda: self.apply(self.spec()), "symlink")

    def test_check_rules(self):
        from sdlc_engine import projections as P

        bad_marker = dict(GROUP_PRE, hooks=[dict(GROUP_PRE["hooks"][0], statusMessage="guards")])
        other_command = dict(GROUP_PRE, hooks=[dict(GROUP_PRE["hooks"][0], command="./run.sh")])
        for label, items, needle in (
            ("a marker without sdlc-", ((("hooks", "PreToolUse"), bad_marker),), "sdlc-"),
            ("a handler that isn't the launcher", ((("hooks", "PreToolUse"), other_command),), "sdlc-hook.sh"),
            ("an empty pointer", (((), GROUP_PRE),), "pointer"),
            ("a non-object item", ((("hooks", "Stop"), [1]),), "object"),
        ):
            with self.subTest(label):
                self.assertRefused(lambda: P.plan(self.root, [self.spec(items)], {}), needle)

    def test_ledger_tamper(self):
        import copy

        from sdlc_engine import projections as P

        good = self.apply(self.spec())
        entry = good[self.PATH]
        owner = entry["owners"]["codex"]
        cases = {
            "an item without the marker": {**owner, "items": [{"pointer": ["hooks", "Stop"],
                                                               "value": {"hooks": [{"command": "x"}]}}]},
            "a bad pointer": {**owner, "items": [{"pointer": "hooks", "value": GROUP_STOP}]},
            "no items": {**owner, "items": []},
        }
        facts = {"a created parent below no pointer": {"created_parents": [["other"]]},
                 "a non-boolean created_file": {"created_file": "yes"},
                 "non-whitespace inner text": {"empty_inner": {'["hooks"]': "x"}}}
        for label, bad in list(cases.items()) + list(facts.items()):
            with self.subTest(label):
                ledger = copy.deepcopy(good)
                if label in cases:
                    ledger[self.PATH]["owners"]["codex"] = bad
                else:
                    ledger[self.PATH].update(bad)
                snap = snapshot(self.root)
                with self.assertRaises(P.ProjectionRefused):
                    P.remove(self.root, "codex", ledger, self.save)
                self.assertEqual(snapshot(self.root), snap)
                self.assertEqual([r[3] for r in P.status(self.root, ledger)], ["modified"])



def bound(name):
    """A binding template's bytes for the engine running this test (0053 S11)."""
    from helpers import ROOT
    from sdlc_engine import engine_record, projections

    text = (ROOT / "lib/sdlc_engine/resources/templates/bindings" / name).read_text(encoding="utf-8")
    return projections.render_engine(text, engine_record.running()).encode("utf-8")


class OpenCodeDesired(unittest.TestCase):
    """0040 S8 (R-10): desired("opencode") is 0037's specs and S7's agents, then the launcher and the plugin; the other
    harnesses don't change, and nothing targets OpenCode's config or the user's own plugins and agents."""

    def test_opencode(self):
        from sdlc_engine import projections as P

        specs = P.desired("opencode")
        launcher, plugin = specs[-2:]
        self.assertEqual((launcher.kind, launcher.path), ("file", ".opencode/sdlc-hook.sh"))
        self.assertEqual(launcher.content, bound("opencode-hook.sh"))
        self.assertEqual((plugin.kind, plugin.path), ("file", ".opencode/plugins/sdlc-zouj.ts"))
        self.assertEqual(plugin.content, bound("opencode-plugin.ts"))
        paths = [s.path for s in specs]
        self.assertEqual(len([p for p in paths if p.startswith(".opencode/agents/sdlc-")]), 12)
        for p in paths:
            self.assertNotRegex(p, r"(^|/)opencode\.jsonc?$")
            self.assertFalse(p.startswith(".opencode/") and "/sdlc-" not in "/" + p, p)
        for spec in specs:
            P.check(spec)

    def test_note(self):
        from sdlc_engine import projections as P

        self.assertIsNone(P.opencode_note([".agents/skills/sdlc-intent/SKILL.md"]))
        for written in ([".opencode/plugins/sdlc-zouj.ts"], [".opencode/sdlc-hook.sh"]):
            note = P.opencode_note(written)
            for phrase in ("no review step", "OpenCode's log", "only warn", "approvals", "guarantee", "v2.6.6"):
                self.assertIn(phrase, note)
        self.assertIn(P.opencode_note([".opencode/sdlc-hook.sh"]), P.hooks_note([".opencode/sdlc-hook.sh"]))
        self.assertIsNone(P.hooks_note(["x"]))


class CodexDesired(unittest.TestCase):
    """0039 S7 (R-10): desired("codex") is 0037's specs, then the launcher and the three hook items; no other harness
    changes, and nothing targets .codex/config.toml or .codex/agents/."""

    def test_codex(self):
        from sdlc_engine import projections as P

        specs = P.desired("codex")
        launcher, hooks = specs[-2:]
        self.assertEqual((launcher.kind, launcher.path), ("file", ".codex/sdlc-hook.sh"))
        self.assertEqual(launcher.content, bound("codex-hook.sh"))
        self.assertEqual((hooks.kind, hooks.path), ("json-items", ".codex/hooks.json"))
        template = json.loads(bound("codex-hooks.json"))["hooks"]
        self.assertEqual(hooks.names, (("hooks", "PreToolUse"), ("hooks", "UserPromptSubmit"), ("hooks", "Stop")))
        self.assertEqual(hooks.content, tuple(template[event][0] for event in ("PreToolUse", "UserPromptSubmit", "Stop")))
        self.assertEqual([s.path for s in specs[1:-2]],
                         [s.path for s in P.desired("opencode")[1:] if s.path.startswith(".agents/")])
        for spec in specs:
            P.check(spec)

    def test_other_harnesses_unchanged(self):
        from sdlc_engine import projections as P

        for harness in P.SUPPORTED:
            for spec in P.desired(harness):
                with self.subTest(harness=harness, path=spec.path):
                    self.assertFalse(spec.path.startswith((".codex/config.toml", ".codex/agents")))
                    if harness != "codex":
                        self.assertNotEqual(spec.kind, "json-items")
                        self.assertFalse(spec.path.startswith(".codex/"))
        agents = {s.path: s.content for s in P.desired("gemini") if s.kind == "file"}
        self.assertEqual(len(agents), 28)
        self.assertEqual({s.path: s.content for s in P.desired("codex")[1:-2]}, agents)


if __name__ == "__main__":
    unittest.main()
