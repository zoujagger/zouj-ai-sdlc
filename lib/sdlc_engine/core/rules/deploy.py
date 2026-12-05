"""The production gate (0023 R-4; was hooks/guard-deploy.sh), in every repo.

Bash: the command, normalised as the script's pipeline did, over 65,536 bytes is G-FAIL-05 before any pattern; then
the five patterns, any match G-DEPLOY-01. MCP tools: the arguments, lowercased (ASCII only), matching P are
G-DEPLOY-02. Any other tool is allowed.

The regex texts stay byte for byte as the script's (reference constants, `${P}` as written there), but Python's `re`
is cubic on them (overlapping short tokens between two `[^;&|]*` gaps), so they are evaluated by a linear scanner:
each pattern is literal alternations joined by `[^;&|]*` gaps, so inside one `;&|`-free run the earliest end of each
part decides; a part ending in P's `([^a-z]|$)` also keeps the occurrence that ends exactly at the run's delimiter
(the class consumes it, and the next part continues in the next run). tests/test_core.py::Deploy proves it equal to
bash's `[[ =~ ]]`.
"""

import bisect
import itertools
import re

from ..model import ALLOW, Decision, short

P = "(prod|production|prd|live)([^a-z]|$)"
RE_MAKE = "make [^;&|]*(deploy|rollback|release|promote)[^;&|]*ENV=${P}"
RE_WF = "gh workflow run [^;&|]*deploy[^;&|]*(environment|env)=${P}"
RE_TOOLS = "(kubectl|helm|terraform|pulumi|serverless|vercel|flyctl|fly|gcloud|aws|az|eb|cdk)[^;&|]*(apply|deploy|up|upgrade|install|--prod)[^;&|]*${P}"
RE_TOOLS2 = "(kubectl|helm|terraform|pulumi|vercel|flyctl|fly)[^;&|]*${P}[^;&|]*(apply|deploy|up|upgrade|install)"
RE_VERCEL = "vercel[^;&|]*--prod"

MAX_BYTES = 65536
GAP = "[^;&|]*"
BOUND = "([^a-z]|$)"
DELIMITERS = re.compile("[;&|]")
LOWER_AZ = frozenset("abcdefghijklmnopqrstuvwxyz")
_PIECE = re.compile(r"\(([A-Za-z0-9=|-]+)\)|([A-Za-z0-9 =-]+)")
_SPACE = re.compile("[ \t\n\v\f\r]+")  # tr's [:space:], byte-based
_DROP = str.maketrans("", "", "\"'\\\x00")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")

REASON = "Reason: production is a human gate. The agent stops at staging."
PROCEDURE = (
    "run /zouj-ai-sdlc:deploy to produce the handoff note; a named approver then approves the 'production'\n"
    "environment in the GitHub 'deploy' workflow, or runs 'make deploy ENV=prod' themselves."
)


def pieces(regex):
    """The regex as its parts between `[^;&|]*` gaps: each a list of literal groups (a group lists its alternatives)
    and whether it ends in P's `([^a-z]|$)`. Anything outside that shape raises: the scanner only knows it."""
    out = []
    for text in regex.split(GAP):
        bound = text.endswith(BOUND)
        if bound:
            text = text[: -len(BOUND)]
        groups, at = [], 0
        while at < len(text):
            m = _PIECE.match(text, at)
            if not m or not m.group(0):
                raise ValueError(f"the scanner can't read {regex!r} at {text[at:]!r}")
            groups.append(m.group(1).split("|") if m.group(1) else [m.group(2)])
            at = m.end()
        if not groups:
            raise ValueError(f"an empty part in {regex!r}")
        out.append((groups, bound))
    return out


def compile_parts(regex):
    """Each part as (its literals, every combination of its groups; bound)."""
    return tuple(
        (tuple(sorted({"".join(c) for c in itertools.product(*groups)})), bound) for groups, bound in pieces(regex)
    )


PATTERNS = tuple(
    (regex, compile_parts(regex))
    for regex in (t.replace("${P}", P) for t in (RE_MAKE, RE_WF, RE_TOOLS, RE_TOOLS2, RE_VERCEL))
)
P_PARTS = compile_parts(P)


def scan(parts, s):
    """Whether bash's `[[ s =~ regex ]]` matches, for the regex `parts` was compiled from. Linear in len(s): each
    `;&|`-free run is searched a bounded number of times, with str.find limited to it."""
    n = len(s)
    delims = [m.start() for m in DELIMITERS.finditer(s)]
    last = len(parts) - 1

    def run_end(i):
        k = bisect.bisect_left(delims, i)
        return delims[k] if k < len(delims) else n

    def search(k, a):
        """Whether parts[k:] match with part k starting at or after `a`, inside a's run (or past it by a bridge)."""
        b = run_end(a)
        lits, bound = parts[k]
        best = None  # the earliest position the next gap can start from inside the run
        for lit in lits:
            i = s.find(lit, a, b)
            while i >= 0:
                e = i + len(lit)
                if not bound:
                    best = e if best is None else min(best, e)
                    break
                if e < b and s[e] not in LOWER_AZ:
                    best = e + 1 if best is None else min(best, e + 1)
                    break
                i = s.find(lit, i + 1, b)
        # P's class may consume the run's delimiter (or match the end): an occurrence ending exactly at the run's end
        at_end = bound and any(b - len(lit) >= a and s.startswith(lit, b - len(lit)) for lit in lits)
        if k == last:
            return best is not None or at_end
        if best is not None and search(k + 1, best):
            return True
        return at_end and b < n and search(k + 1, b + 1)

    first = parts[0][0]
    nxt = dict.fromkeys(first, -1)
    x = 0
    while x <= n:
        i = n + 1
        for lit in first:
            if nxt[lit] != n + 1 and nxt[lit] < x:  # each literal's next occurrence moves forward only
                f = s.find(lit, x)
                nxt[lit] = n + 1 if f < 0 else f
            i = min(i, nxt[lit])
        if i > n:
            return False
        k = bisect.bisect_left(delims, i)
        start = delims[k - 1] + 1 if k else 0
        if search(0, start):
            return True
        x = (delims[k] if k < len(delims) else n) + 1
    return False


def normalise(cmd):
    """The command as guard-deploy's pipeline gave it: jq's newline, `tr -s '[:space:]' ' '`, `tr -d "\\"'\\\\"`,
    and bash dropping NULs in `$(…)` (its warning isn't reproduced). The trailing space the pipeline adds stays."""
    return _SPACE.sub(" ", cmd + "\n").translate(_DROP)


def _block(rule, hook, what):
    return Decision.block(rule, hook, f"{what} targets production.\n{REASON}", PROCEDURE)


def decide(call):
    if call.action == "shell":
        c = normalise(call.content)
        if len(c.encode("utf-8", "surrogateescape")) > MAX_BYTES:
            return Decision.block(
                "G-FAIL-05",
                call.hook,
                f"the command is too long to check (over {MAX_BYTES} bytes), so it fails closed.",
                "split the command, or write long content to a file with the Write tool first.",
            )
        for _, parts in PATTERNS:
            if scan(parts, c):
                return _block("G-DEPLOY-01", call.hook, f"'{short(c)}'")
        return ALLOW
    if call.action == "mcp":
        args = call.content.replace("\x00", "").rstrip("\n").translate(_ASCII_LOWER)  # bash's `$(…)`, then tr
        if scan(P_PARTS, args):
            return _block("G-DEPLOY-02", call.hook, f"MCP tool {call.tool}")
        return ALLOW
    if call.action == "other":
        return ALLOW
    raise ValueError(f"guard-deploy has no rule for the action '{call.action}'")
