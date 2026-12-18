"""Canonical, harness-neutral skills and agent role contracts (intent 0036, ADR 0009).

`canonical/skills/<id>/SKILL.md` and `canonical/agents/<id>.md` are the source; `canonical/harnesses/<harness>.json`
renders them for one harness, the only place harness syntax lives. Claude Code's `skills/` and `agents/` are generated
from them by `scripts/canonical.py` (`make canonical`). Development-time only: no hook and no `sdlc` command imports
this module. Stdlib only, Python >= 3.9.
"""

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

# R-5: harness syntax that may appear only in canonical/harnesses/<harness>.json.
FORBIDDEN = [
    re.compile(r"\$ARGUMENTS\b"),
    re.compile(r"/zouj-ai-sdlc:[a-z0-9-]*"),
    re.compile(r"\$\{?CLAUDE_[A-Z0-9_]+\}?|\bCLAUDE_[A-Z0-9_]+"),
    re.compile(r"\bCLAUDE\.md\b"),
    re.compile(r"\.claude/[\w./-]*"),
    re.compile(r"\b(?:AskUserQuestion|TodoWrite|WebFetch|WebSearch|NotebookEdit)\b"),
    re.compile(r"\bClaude Code\b"),
    re.compile(r"\bsubagents?\b"),
    re.compile(r"\bEdit and Write\b"),
]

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


def read_front(text):
    """(front, body, {key: line}) with every value kept verbatim: the text after `key: `, unquoted, `#` included.
    `artifacts.parse` drops a ` #…` suffix and strips quotes (plan deviation, S2). None if there is no block."""
    m = FM_RE.match(text)
    if not m:
        return None
    front, lines = {}, {}
    for n, line in enumerate(m.group(1).split("\n"), start=2):
        key, sep, val = line.partition(":")
        if not sep or not key.strip() or key != key.strip():
            front.setdefault("", None)
            lines.setdefault("", n)
            continue
        front[key] = val[1:] if val.startswith(" ") else val
        lines[key] = n
    return front, text[m.end() :], lines


def _load(path, sid):
    text = path.read_bytes().decode("utf-8")
    parsed = read_front(text)
    if parsed is None:
        return Source(path, sid, {}, text, text)
    front, body, lines = parsed
    return Source(path, front.get("id", ""), front, body, text, lines)


@dataclass
class Agent(Source):
    """A role contract: `contract` holds the parsed values (lists as lists, `commands` as a list or "any")."""

    contract: dict = field(default_factory=dict)


def agent_schema():
    return json.loads(SCHEMA.read_text())


def load_agents(root):
    base = Path(root) / AGENTS
    if not base.is_dir():
        return []
    out = []
    for p in sorted(base.glob("*.md")):
        src = _load(p, p.stem)
        out.append(Agent(src.path, src.id, src.front, src.body, src.text, src.front_lines, _contract(src.front)))
    return out


def _contract(front):
    schema, out = agent_schema(), {}
    for key, val in front.items():
        if key in schema["lists"] or (key == "commands" and val != "any"):
            try:
                out[key] = json.loads(val) if val is not None else None
            except ValueError:
                out[key] = None
        else:
            out[key] = val
    return out


def load_skills(root):
    base = Path(root) / SKILLS
    if not base.is_dir():
        return []
    return [_load(p / "SKILL.md", p.name) for p in sorted(base.iterdir()) if (p / "SKILL.md").is_file()]


def load_mapping(root, harness="claude-code"):
    p = Path(root) / HARNESSES / f"{harness}.json"
    return json.loads(p.read_text()) if p.is_file() else {}


def scan_tokens(src):
    """R-5: every forbidden harness token, with its line."""
    out = []
    for n, line in enumerate(src.text.split("\n"), start=1):
        for rx in FORBIDDEN:
            for m in rx.finditer(line):
                out.append(Problem(src.path, n, m.group(0), "forbidden harness token", FIX_SOURCE))
    return out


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


def validate_skill(src, known_skills):
    out = _check_keys(src, SKILL_KEYS, SKILL_REQUIRED)
    out += _check_id(src, src.path.parent.name, "folder")
    inv = src.front.get("invocation")
    if inv is not None and inv not in INVOCATIONS:
        out.append(Problem(src.path, src.front_lines.get("invocation", 0), "invocation",
                           f"`invocation` must be one of {', '.join(INVOCATIONS)} (or absent, for both), not `{inv}`",
                           FIX_FRONT))
    return out + scan_tokens(src) + _check_placeholders(src, known_skills)


def _list_of_strings(v, nonempty):
    return isinstance(v, list) and all(isinstance(x, str) and x for x in v) and (bool(v) or not nonempty)


def validate_agent(src, known_skills):
    schema = agent_schema()
    out = _check_keys(src, schema["front"], schema["front"])
    out += _check_id(src, src.path.stem, "file name")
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
        return table[name].replace("{arg}", arg or "")

    return PLACEHOLDER_RE.sub(sub, text)


def _document(lines, body):
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def render_skill(src, mapping):
    """A canonical skill in the harness's format (Claude Code: name, description, argument-hint, then the
    invocation line), placeholders filled."""
    f = src.front
    lines = [f"name: {f['id']}", f"description: {f['description']}"]
    if f.get("arguments") is not None:
        lines.append(f'argument-hint: "{f["arguments"]}"')
    inv = f.get("invocation")
    if inv:
        lines.append(mapping["skill"]["invocation"][inv])
    return _fill(_document(lines, src.body), mapping, src.path).encode("utf-8")


def render_agent(src, mapping):
    """A role contract in the harness's format (Claude Code: name, description, tools in the contract's order,
    model). mission, inputs, outputs, scope and skills aren't rendered for a harness that has no field for them."""
    a, c = mapping["agent"], src.contract
    tools = [a["capabilities"][cap] for cap in c["capabilities"]]
    tools += [a["any"]] if c["commands"] == "any" else [a["command"].replace("{pattern}", p) for p in c["commands"]]
    lines = [f"name: {c['id']}", f"description: {c['description']}", f"tools: {', '.join(tools)}",
             f"model: {a['model']}"]
    return _fill(_document(lines, src.body), mapping, src.path).encode("utf-8")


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
