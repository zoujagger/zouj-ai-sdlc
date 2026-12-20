"""Canonical, harness-neutral skills and agent role contracts (intent 0036, ADR 0009).

`canonical/skills/<id>/SKILL.md` and `canonical/agents/<id>.md` are the source; `canonical/harnesses/<harness>.json`
renders them for one harness, the only place harness syntax lives. Claude Code's `skills/` and `agents/` are generated
from them by `scripts/canonical.py` (`make canonical`). Development-time only: no hook and no `sdlc` command imports
this module. Stdlib only, Python >= 3.9.
"""

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .artifacts import FM_RE

SKILLS = Path("canonical") / "skills"
AGENTS = Path("canonical") / "agents"
HARNESSES = Path("canonical") / "harnesses"
SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "agent.json"  # the repository's: development-time

ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKILL_KEYS = ("id", "description", "arguments", "invocation")
SKILL_REQUIRED = ("id", "description")
INVOCATIONS = ("user", "model")

FIX_SOURCE = "edit the canonical source to remove it (a placeholder from ADR 0009 where the meaning is needed), then run `make canonical`"
FIX_FRONT = "fix the front matter of the canonical source (ADR 0009), then run `make canonical`"

# R-5: harness syntax that may appear only in canonical/harnesses/<harness>.json. Matched in any case and across line
# breaks (`Claude⏎Code`), over the whole text (0036 review round 1, R3-5).
FORBIDDEN = [re.compile(rx, re.IGNORECASE) for rx in (
    r"\$\{?ARGUMENTS\b\}?",
    r"/zouj-ai-sdlc:[a-z0-9-]*",
    r"\$\{?CLAUDE_[A-Z0-9_]+\}?|\bCLAUDE_[A-Z0-9_]+",
    r"\bCLAUDE\.md\b",
    r"(?<![\w-])\.claude\b[\w./-]*",
    r"\b(?:AskUserQuestion|TodoWrite|WebFetch|WebSearch|NotebookEdit)\b",
    r"\bClaude\s+Code\b",
    r"\bsub-?agent",
    r"\bEdit\s+and\s+Write\b",
    r"\bclaude\s+(?:[\"']|-[a-z-]*\b)",  # the CLI run with a prompt or an option: {{sdlc:cli}}
)]

# R-7: name -> number of arguments.
PLACEHOLDERS = {
    "args": 0,
    "command": 1,
    "plugin-root": 0,
    "guidance-file": 0,
    "settings-file": 0,
    "ask-tool": 0,
    "delegate": 0,
    "harness": 0,
    "write-tools": 0,
    "cli": 0,
}
PLACEHOLDER_START = "{{sdlc:"
PLACEHOLDER_RE = re.compile(r"\{\{sdlc:([a-z-]+)(?::([^{}\s]*))?\}\}")


@dataclass
class Problem:
    path: Path
    line: int
    key: str
    reason: str
    procedure: str

    def __str__(self):
        where = f"{self.path}:{self.line}" if self.line else str(self.path)
        key = f" `{self.key}`" if self.key else ""
        return f"{where}:{key} {self.reason}. Procedure: {self.procedure}."


@dataclass
class Source:
    """One canonical file: its front matter in order (values verbatim), body and text."""

    path: Path
    id: str
    front: dict
    body: str
    text: str
    front_lines: dict = field(default_factory=dict)
    dupes: list = field(default_factory=list)


def read_front(text):
    """(front, body, {key: line}) with every value kept verbatim: the text after `key: `, unquoted, `#` included.
    `artifacts.parse` drops a ` #…` suffix and strips quotes (plan deviation, S2). None if there is no block."""
    m = FM_RE.match(text)
    if not m:
        return None
    front, lines, dupes = {}, {}, []
    for n, line in enumerate(m.group(1).split("\n"), start=2):
        key, sep, val = line.partition(":")
        if not sep or not key.strip() or key != key.strip():
            front.setdefault("", None)
            lines.setdefault("", n)
            continue
        if key in front:
            dupes.append(key)
        front[key] = val[1:] if val.startswith(" ") else val
        lines[key] = n
    return front, text[m.end() :], lines, dupes


def _load(path, sid):
    text = path.read_bytes().decode("utf-8")
    parsed = read_front(text)
    if parsed is None:
        return Source(path, sid, {}, text, text)
    front, body, lines, dupes = parsed
    return Source(path, front.get("id", ""), front, body, text, lines, dupes)


@dataclass
class Agent(Source):
    """A role contract: `contract` holds the parsed values (lists as lists, `commands` as a list or "any")."""

    contract: dict = field(default_factory=dict)


def agent_schema():
    """The repository's schemas/agent.json, or None where it isn't present (an installed package: 0037 plan)."""
    try:
        return json.loads(SCHEMA.read_text())
    except OSError:
        return None


def packaged():
    """The canonical sources the engine projects (0037 R-2): the plugin root's `canonical/` when it has one (a
    checkout or the plugin), else the package's `resources/canonical/`, read through `asset_resources`."""
    from . import asset_resources
    from .machine import PLUGIN_ROOT

    local = Path(PLUGIN_ROOT) / "canonical"
    return local if local.is_dir() else asset_resources.resource("canonical")


def _dir(root, base, sub):
    return base.joinpath(sub) if base is not None else Path(root) / "canonical" / sub


def load_agents(root=None, base=None):
    d = _dir(root, base, "agents")
    if not d.is_dir():
        return []
    out = []
    for p in sorted((p for p in d.iterdir() if p.name.endswith(".md") and p.is_file()), key=lambda p: p.name):
        src = _load(p, p.name[: -len(".md")])
        out.append(Agent(src.path, src.id, src.front, src.body, src.text, src.front_lines, src.dupes,
                         _contract(src.front)))
    return out


def _contract(front):
    """Contract values: JSON lists parsed. Without the schema (an installed package, never validated there), a value
    that starts with `[` is a list and `commands: any` stays a string (0037 plan, S2)."""
    schema, out = agent_schema(), {}
    for key, val in front.items():
        if schema is not None:
            is_list = key in schema["lists"] or (key == "commands" and val != "any")
        else:
            is_list = isinstance(val, str) and val.lstrip().startswith("[")
        if is_list:
            try:
                out[key] = json.loads(val) if val is not None else None
            except ValueError:
                out[key] = None
        else:
            out[key] = val
    return out


def load_skills(root=None, base=None):
    d = _dir(root, base, "skills")
    if not d.is_dir():
        return []
    dirs = sorted((p for p in d.iterdir() if p.is_dir()), key=lambda p: p.name)
    return [_load(p.joinpath("SKILL.md"), p.name) for p in dirs if p.joinpath("SKILL.md").is_file()]


def load_mapping(root=None, harness="claude-code", base=None):
    p = _dir(root, base, "harnesses").joinpath(f"{harness}.json")
    return json.loads(p.read_text()) if p.is_file() else {}


def scan_tokens(src):
    """R-5: every forbidden harness token, with its line."""
    out = []
    for rx in FORBIDDEN:
        for m in rx.finditer(src.text):
            n = src.text.count("\n", 0, m.start()) + 1
            out.append(Problem(src.path, n, " ".join(m.group(0).split()), "forbidden harness token", FIX_SOURCE))
    return sorted(out, key=lambda p: p.line)


def placeholders(text):
    """[(line, name, arg, problem reason or None)] for every `{{sdlc:` in text (R-7)."""
    out = []
    for n, line in enumerate(text.split("\n"), start=1):
        pos = line.find(PLACEHOLDER_START)
        while pos != -1:
            m = PLACEHOLDER_RE.match(line, pos)
            if not m:
                out.append((n, line[pos : pos + 40], None, "malformed placeholder (expected `{{sdlc:<name>}}` or "
                            "`{{sdlc:<name>:<arg>}}`)"))
                pos = line.find(PLACEHOLDER_START, pos + len(PLACEHOLDER_START))
                continue
            name, arg = m.group(1), m.group(2)
            if name not in PLACEHOLDERS:
                out.append((n, m.group(0), arg, f"unknown placeholder `{m.group(0)}`"))
            elif PLACEHOLDERS[name] == 0 and arg is not None:
                out.append((n, m.group(0), arg, f"`{{{{sdlc:{name}}}}}` takes no argument"))
            elif PLACEHOLDERS[name] == 1 and not arg:
                out.append((n, m.group(0), arg, f"`{{{{sdlc:{name}:<id>}}}}` needs an argument"))
            else:
                out.append((n, name, arg, None))
            pos = line.find(PLACEHOLDER_START, m.end())
    return out


def _check_placeholders(src, known_skills):
    out = []
    for n, name, arg, reason in placeholders(src.text):
        if reason:
            out.append(Problem(src.path, n, name, reason, FIX_SOURCE))
        elif name == "command" and arg not in known_skills:
            out.append(Problem(src.path, n, f"{{{{sdlc:command:{arg}}}}}", f"names no known skill `{arg}`",
                               FIX_SOURCE))
    return out


def _check_id(src, expected, kind):
    sid = src.front.get("id", "")
    out = []
    if not sid:
        return out  # reported as a missing key
    if not ID_RE.match(sid):
        out.append(Problem(src.path, src.front_lines.get("id", 0), "id", f"`{sid}` is not a kebab-case id", FIX_FRONT))
    elif sid.startswith("sdlc-"):
        out.append(Problem(src.path, src.front_lines.get("id", 0), "id",
                           f"`{sid}` must not start with `sdlc-` (a projection adds it)", FIX_FRONT))
    elif sid != expected:
        out.append(Problem(src.path, src.front_lines.get("id", 0), "id",
                           f"`{sid}` differs from its {kind} `{expected}`", FIX_FRONT))
    return out


def _check_keys(src, allowed, required):
    out = []
    if not src.front and not FM_RE.match(src.text):
        if "\r\n" in src.text:
            return [Problem(src.path, 1, "", "uses CRLF line endings (canonical sources are LF only)",
                            "convert the file to LF line endings, then run `make canonical`")]
        return [Problem(src.path, 1, "", "has no front matter", FIX_FRONT)]
    for key in src.front:
        if key not in allowed:
            label = key if key else "(a line that isn't `key: value`)"
            out.append(Problem(src.path, src.front_lines.get(key, 0), label, f"unknown front-matter key `{label}`",
                               FIX_FRONT))
    for key in required:
        if not src.front.get(key):
            out.append(Problem(src.path, 0, key, f"missing front-matter key `{key}`", FIX_FRONT))
    return out


# C0 and C1 controls and the Unicode line and paragraph separators: YAML 1.1 reads U+0085, U+2028 and U+2029 as line
# breaks, so any of them could start a new front-matter line in a harness's parser (0036 review round 2, N-2).
CONTROL_RE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
# A command pattern is a command-line glob: an allow-list, so nothing in it can close a tools entry or open another
# (`(`, `)`, `,`), quote, escape or run a shell construct (N-2).
PATTERN_OK_RE = re.compile(r"[A-Za-z0-9 *._/:=@+-]+")
FIX_VALUE = "write the value on one line, without control characters or line breaks, then run `make canonical`"


def _check_values(src):
    """No front-matter value or list item can carry a control character (a newline would add a front-matter line
    to the rendered file), and `arguments`, rendered in double quotes, can't hold one (0036 R3-3)."""
    out = []
    values = src.contract if isinstance(src, Agent) else src.front
    for key, v in values.items():
        for item in v if isinstance(v, list) else [v]:
            if isinstance(item, str) and CONTROL_RE.search(item):
                out.append(Problem(src.path, src.front_lines.get(key, 0), key,
                                   f"`{key}` holds a control character or line break", FIX_VALUE))
                break
    args = values.get("arguments")
    if isinstance(args, str) and ('"' in args or "\\" in args):
        out.append(Problem(src.path, src.front_lines.get("arguments", 0), "arguments",
                           "`arguments` can't contain `\"` or `\\` (it is rendered in double quotes, where `\\` "
                           "escapes)", FIX_VALUE))
    for key in src.dupes:
        out.append(Problem(src.path, src.front_lines.get(key, 0), key, f"front-matter key `{key}` is given twice",
                           FIX_FRONT))
    return out


def validate_skill(src, known_skills):
    out = _check_keys(src, SKILL_KEYS, SKILL_REQUIRED) + _check_values(src)
    out += _check_id(src, src.path.parent.name, "folder")
    inv = src.front.get("invocation")
    if inv is not None and inv not in INVOCATIONS:
        out.append(Problem(src.path, src.front_lines.get("invocation", 0), "invocation",
                           f"`invocation` must be one of {', '.join(INVOCATIONS)} (or absent, for both), not `{inv}`",
                           FIX_FRONT))
    return out + scan_tokens(src) + _check_placeholders(src, known_skills)


def _list_of_strings(v, nonempty):
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v) and (bool(v) or not nonempty)


SCRIPT_PATH_RE = re.compile(r"[A-Za-z0-9_.][A-Za-z0-9_.-]*(/[A-Za-z0-9_.-]+)+\*?")


def _runs_anything(pat, heads, schema):
    """0037 R-13: a pattern that lets any command run: only wildcards, a runner (`env`, `xargs`) first, or an
    interpreter first whose next word isn't one repository script (`python3 scripts/x.py*` names a script)."""
    words = pat.split()
    if not pat.replace("*", "").strip():
        return True
    if "*" in words[0]:  # 0038 R-6 (0037 N-1): `sh*`, `python3*`, `s*` stand for an interpreter or a runner
        return True
    if any(_exec_word(w) for w in words):  # review round 1, L-2: find runs a command; 0038 R-6: as a glob too
        return True
    head = _head(words[0])
    if head == "find" and "*" in pat:  # 0038 R-6: `find *` also matches `find . -exec sh …`
        return True
    if head in {_head(w) for w in schema.get("runners") or []}:
        return True
    if head not in {_head(w) for w in heads}:
        return False
    script = words[1] if len(words) >= 2 else ""
    return not (SCRIPT_PATH_RE.fullmatch(script) and ".." not in script.split("/"))


EXEC_WORDS = ("-exec", "-execdir", "-ok", "-okdir")


def _exec_word(word):
    """0038 R-6: a word that holds one of find's command options, or that can match one as a glob (`*-exec`,
    `-ex*`; `PATTERN_OK_RE` admits no `?` or `[`, so `*` is the only wildcard). A word of wildcards alone (`ls *`)
    names no option of its own: under `find` the rule for a `find` with a wildcard refuses it."""
    if not word.replace("*", ""):
        return False
    return any(e in word or fnmatch.fnmatchcase(e, word) for e in EXEC_WORDS)


def _head(word):
    """A command word as R-13 compares it (review round 1, L-2): its basename, lower case, without a version
    suffix, so `/usr/bin/python3.12` and `python3` are both `python`."""
    return re.sub(r"[0-9][0-9.]*$", "", word.rsplit("/", 1)[-1].lower())


def validate_agent(src, known_skills):
    schema = agent_schema()
    out = _check_keys(src, schema["front"], schema["front"])
    out += _check_id(src, src.path.stem, "file name")
    out += [p for p in _check_values(src) if p.key != "commands"]  # commands: the pattern check below names them
    c, line = src.contract, src.front_lines.get

    def bad(key, reason):
        out.append(Problem(src.path, line(key, 0), key, reason, FIX_FRONT))

    for key in schema["lists"]:
        if key in c and not _list_of_strings(c[key], key in schema["nonempty"]):
            what = "non-empty JSON list" if key in schema["nonempty"] else "JSON list"
            bad(key, f"`{key}` must be a {what} of strings, such as [\"a\", \"b\"]")
    scope = c.get("scope")
    if scope and scope not in schema["scopes"]:
        bad("scope", f"`scope` must be one of {', '.join(schema['scopes'])}, not `{scope}`")
    caps = c.get("capabilities") if isinstance(c.get("capabilities"), list) else []
    for cap in caps:
        if cap not in schema["capabilities"]:
            bad("capabilities", f"unknown capability `{cap}` (one of {', '.join(schema['capabilities'])})")
    if len(set(caps)) != len(caps):
        bad("capabilities", "a capability is listed twice")
    if scope == "read-only":
        for cap in ("write", "edit"):
            if cap in caps:
                bad("capabilities", f"a `read-only` role can't `{cap}`")
    cmds = c.get("commands")
    if "commands" in c:
        if cmds == "any":
            if scope != "implementer":
                bad("commands", "only an `implementer` may have `commands: any`")
        elif not _list_of_strings(cmds, False):
            bad("commands", "`commands` must be `any` or a JSON list of command-line glob patterns, such as "
                            "[\"git diff*\"]")
        else:
            heads = {w.lower() for w in schema.get("interpreters") or []}
            for pat in cmds:
                if not PATTERN_OK_RE.fullmatch(pat):
                    bad("commands", f"command pattern `{pat!r}` may hold only letters, digits, spaces and `*._/:=@+-` "
                                    "(anything else could widen the rendered tools)")
                elif ": " in pat:  # 0037 R-14: a YAML mapping inside the rendered tools line
                    bad("commands", f"command pattern `{pat!r}` can't contain `: `")
                elif scope != "implementer" and _runs_anything(pat, heads, schema):
                    bad("commands", f"command pattern `{pat!r}` runs any command (all wildcards, a "
                                    "wildcard in the command word, a `find -exec` or a `find` with a wildcard, or led "
                                    "by a wrapper, a shell or an interpreter without a repository script path); write "
                                    "the command word in full, or only an `implementer` may, with `commands: any`")
    for sid in c.get("skills") if isinstance(c.get("skills"), list) else []:
        if sid not in known_skills:
            bad("skills", f"names no known skill `{sid}`")
    return out + scan_tokens(src) + _check_placeholders(src, known_skills)


def validate(root, mapping=None):
    """Every problem in the canonical tree under root, sorted by file and line; [] when there is none."""
    root = Path(root)
    mapping = load_mapping(root) if mapping is None else mapping
    skills = load_skills(root)
    known = {s.path.parent.name for s in skills} | set(mapping.get("adapter_skills") or [])
    out = []
    for src in skills:
        out += validate_skill(src, known)
    for src in load_agents(root):
        out += validate_agent(src, known)
    return sorted(out, key=lambda p: (str(p.path), p.line))


# ---------------------------------------------------------------- rendering (R-8)

FIX_MAPPING = "add it to canonical/harnesses/<harness>.json (ADR 0009), then run `make canonical`"


class RenderError(ValueError):
    """The canonical tree or the mapping can't be rendered; the message names each problem and the procedure."""


def _fill(text, mapping, path):
    table = mapping.get("placeholders") or {}

    def sub(m):
        name, arg = m.group(1), m.group(2)
        if name not in table:
            raise RenderError(f"{path}: the harness mapping has no placeholder `{name}`. Procedure: {FIX_MAPPING}.")
        value = table[name]
        if isinstance(value, dict):  # per argument, `*` for the rest (0037: `setup` is adapter-side)
            value = value.get(arg or "", value.get("*"))
            if value is None:
                raise RenderError(f"{path}: the harness mapping has no `{name}` value for `{arg}`. "
                                  f"Procedure: {FIX_MAPPING}.")
        return value.replace("{arg}", arg or "")

    return PLACEHOLDER_RE.sub(sub, text)


def _document(lines, body):
    return "---\n" + "\n".join(lines) + "\n---\n" + body


FIELD_RE = re.compile(r"\{([a-z]+)\}")


def _front(spec, fields):
    """The front-matter lines a mapping's `front` list asks for: [key, template] pairs, each `{field}` of a template
    filled from fields in one pass, so a value is never read as a template (0036 review round 2, N-5); a pair whose
    field is absent (None) is left out (R-8: the mapping holds the keys and their order)."""
    lines = []
    for key, template in spec:
        names = FIELD_RE.findall(template)
        if any(fields.get(n) is None for n in names if n in fields):
            continue
        value = FIELD_RE.sub(lambda m: fields[m.group(1)] if m.group(1) in fields else m.group(0), template)
        lines.append(f"{key}: {value}")
    return lines


def _expected_keys(spec, fields):
    """The keys _front writes, from the mapping and which fields are present, never from the rendered values."""
    return [k for k, t in spec if not any(fields.get(n) is None for n in FIELD_RE.findall(t) if n in fields)]


def _recheck(text, keys, path, tools=None):
    """Defense in depth (0036 R3-3, N-3): the rendered front matter has exactly the keys asked for, in order, no
    control character or line break, and the tools entry, split on every comma, is exactly the tools rendered, each one
    a known tool or a command entry of an allow-listed pattern; anything else means a value broke out of its place."""
    fail = RenderError(f"{path}: a value broke out of its front-matter line or tools entry. Procedure: {FIX_VALUE}.")
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        raise fail
    lines = text[4 : text.index("\n---\n", 3)].split("\n")
    if [ln.split(":", 1)[0] for ln in lines] != keys or any(CONTROL_RE.search(ln) for ln in lines):
        raise fail
    if tools is not None:
        tkey, want, allowed = tools
        got = [ln.split(":", 1)[1].strip() for ln in lines if ln.split(":", 1)[0] == tkey]
        if len(got) != 1 or [t.strip() for t in got[0].split(",")] != want or not set(want) <= allowed:
            raise fail


def render_skill(src, mapping):
    """A canonical skill in the harness's format: the mapping's `skill.front` keys, then its invocation line,
    placeholders filled."""
    f, m = src.front, mapping["skill"]
    fields = {"id": f["id"], "description": f["description"], "arguments": f.get("arguments")}
    lines, keys = _front(m["front"], fields), _expected_keys(m["front"], fields)
    inv = f.get("invocation")
    if inv and m.get("invocation"):  # a harness with no invocation control writes none (0037: agents.json)
        lines.append(m["invocation"][inv])
        keys.append(m["invocation"][inv].split(":", 1)[0])
    text = _fill(_document(lines, src.body), mapping, src.path)
    _recheck(text, keys, src.path)
    return text.encode("utf-8")


def _permissions(src, agent):
    """0040 R-11: the OpenCode `permissions` block for the contract's scope, as YAML lines. A `restricted` scope denies
    every tool first (`*`, as OpenCode v2.6.6's own `explore` agent does; review round 1, R1-6), then allows the
    actions its capabilities map to (`agent.actions`), then `shell` for each command pattern (the last matching rule
    wins). An implementer (None) gets no block. A scope the mapping doesn't name, a capability with no action, a
    pattern outside PATTERN_OK_RE, or a read-only scope that would be allowed to edit is a RenderError (0036's scope
    check, at render time)."""
    c, table, actions = src.contract, agent["permissions"], agent["actions"]
    scope = c.get("scope")
    if scope not in table or table[scope] not in (None, "restricted"):
        raise RenderError(f"{src.path}: the harness mapping has no permissions for scope `{scope}`. "
                          f"Procedure: {FIX_MAPPING}.")
    if table[scope] is None:
        return []
    if any(cap not in actions for cap in c["capabilities"]):
        raise RenderError(f"{src.path}: the harness mapping has no action for a capability. Procedure: {FIX_MAPPING}.")
    allowed = list(dict.fromkeys(actions[cap] for cap in c["capabilities"]))
    if scope == "read-only" and ("edit" in allowed or "*" in allowed):
        raise RenderError(f"{src.path}: a read-only contract would be allowed to edit. Procedure: {FIX_MAPPING}.")
    if "shell" in allowed or "*" in allowed:  # review round 2, R2-7: only the command patterns may allow shell
        raise RenderError(f"{src.path}: a capability would allow every command or every tool. "
                          f"Procedure: {FIX_MAPPING}.")
    commands = [] if c["commands"] == "any" else c["commands"]
    if any(not PATTERN_OK_RE.fullmatch(p) for p in commands):
        raise RenderError(f"{src.path}: a command pattern can't be rendered as a permission. Procedure: {FIX_VALUE}.")
    items = [("*", "*", "deny")] + [(a, "*", "allow") for a in allowed] + [("shell", p, "allow") for p in commands]
    lines = ["permissions:"]
    for action, resource, effect in items:
        lines += [f"  - action: {json.dumps(action) if action == '*' else action}", f"    resource: {json.dumps(resource)}",
                  f"    effect: {effect}"]
    return lines


def _render_opencode_agent(src, mapping):
    """0040 R-11: a role contract as an OpenCode agent: the mapping's front keys (`{qdescription}` is the description
    as a JSON string, which YAML reads as a double-quoted scalar), then the scope's permissions block."""
    a, c = mapping["agent"], src.contract
    fields = {"id": c["id"], "qdescription": json.dumps(c["description"])}
    lines = _front(a["front"], fields)
    _recheck(_fill(_document(lines, ""), mapping, src.path), _expected_keys(a["front"], fields), src.path)
    text = _fill(_document(lines + _permissions(src, a), src.body), mapping, src.path)
    return text.encode("utf-8")


def render_agent(src, mapping):
    """A role contract in the harness's format: the mapping's `agent.front` keys, `{tools}` being the capabilities in
    the contract's order, then its command patterns. mission, inputs, outputs, scope and skills aren't rendered for a
    harness that has no field for them. A mapping with `agent.permissions` renders OpenCode's agents (0040)."""
    if "permissions" in mapping["agent"]:
        return _render_opencode_agent(src, mapping)
    a, c = mapping["agent"], src.contract
    tools = [a["capabilities"][cap] for cap in c["capabilities"]]
    tools += [a["any"]] if c["commands"] == "any" else [a["command"].replace("{pattern}", p) for p in c["commands"]]
    fields = {"id": c["id"], "description": c["description"], "tools": ", ".join(tools)}
    lines = _front(a["front"], fields)
    text = _fill(_document(lines, src.body), mapping, src.path)
    tkey = next((k for k, t in a["front"] if "{tools}" in t), None)
    allowed = set(a["capabilities"].values()) | {a["any"]} | {
        a["command"].replace("{pattern}", p) for p in (c["commands"] if c["commands"] != "any" else [])
        if PATTERN_OK_RE.fullmatch(p)}
    _recheck(text, _expected_keys(a["front"], fields), src.path, (tkey, tools, allowed) if tkey else None)
    return text.encode("utf-8")


PLUGIN_ROOT_RE = re.compile(r"\{\{sdlc:plugin-root\}\}/([A-Za-z0-9_./-]*)")


def _plugin_root(src, mapping, version, assets):
    """A projection has no plugin root (0037 R-5): each `{{sdlc:plugin-root}}/<path>` becomes the mapping's prefix
    rendering, `{assets}` its asset directory and `{version}` the engine's; a `templates/` path is collected as an
    asset to project beside it. A path no prefix matches is a RenderError."""
    import dataclasses

    table = mapping.get("plugin_root") or {}

    def sub(m):
        rest = m.group(1)
        for prefix, value in table.items():
            if rest.startswith(prefix):
                if prefix == "templates/":
                    assets.add(rest)
                return (value.replace("{assets}", mapping["assets"]).replace("{version}", version)
                        + rest[len(prefix):])
        raise RenderError(f"{src.path}: the harness mapping has no `plugin_root` prefix for `{rest}`. "
                          f"Procedure: {FIX_MAPPING}.")

    body = PLUGIN_ROOT_RE.sub(sub, src.body)
    return dataclasses.replace(src, body=body)


def render_projection(mapping, base, version):
    """{repo-relative path: bytes} a projection mapping renders (0037 R-3 to R-5): every skill, every agent when the
    mapping has an `agent` section, and the packaged templates they reference, under the mapping's `assets`. Run
    time: the sources aren't validated here (the parity test pins validated ones); the render recheck runs."""
    from . import asset_resources
    from .machine import PLUGIN_ROOT

    out, assets = {}, set()
    for src in load_skills(base=base) if mapping.get("skill") else []:  # 0040: an agents-only mapping
        src = _plugin_root(src, mapping, version, assets)
        out[mapping["skill"]["path"].replace("{id}", src.id)] = render_skill(src, mapping)
    if mapping.get("agent"):
        for src in load_agents(base=base):
            src = _plugin_root(src, mapping, version, assets)
            out[mapping["agent"]["path"].replace("{id}", src.id)] = render_agent(src, mapping)
    for rel in sorted(assets):
        out[f"{mapping['assets']}/{rel}"] = asset_resources.read_bytes(rel, plugin_root=PLUGIN_ROOT)
    return dict(sorted(out.items()))


def generated(root, mapping):
    """{relative path: bytes} for every canonical source rendered with mapping. Raises RenderError, naming every
    problem, if the tree doesn't validate."""
    problems = validate(root, mapping)
    if problems:
        raise RenderError("the canonical sources don't validate:\n" + "\n".join(f"  {p}" for p in problems))
    out = {}
    for src in load_skills(root):
        out[mapping["skill"]["path"].replace("{id}", src.id)] = render_skill(src, mapping)
    for src in load_agents(root):
        out[mapping["agent"]["path"].replace("{id}", src.id)] = render_agent(src, mapping)
    return dict(sorted(out.items()))
