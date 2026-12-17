"""Deterministic parsing and rendering for engine-managed harness guidance regions."""

import difflib
import json
import os
import re
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import asset_resources
from .machine import PLUGIN_ROOT


BEGIN = "<!-- zouj-ai-sdlc:begin v1 -->"
END = "<!-- zouj-ai-sdlc:end v1 -->"
SUPPORTED_HARNESSES = ("claude", "codex", "gemini", "opencode")
_RESERVED = re.compile(r"<!--\s*zouj-ai-sdlc\b")
_HARNESS_META = re.compile(r"<!--\s*harnesses\b")
_SECTION = re.compile(r"^### Harness: ([a-z]+)\s*$")
_ANY_SECTION = re.compile(r"^### Harness:")


class BindingFormatError(ValueError):
    """The target contains ambiguous or unsupported engine-managed marker state."""


@dataclass(frozen=True)
class ManagedRegion:
    prefix: str
    harnesses: tuple
    sections: dict
    suffix: str


def parse_region(text):
    """Parse one complete managed region, returning None when no reserved marker exists.

    The parser validates the complete input before returning, so callers can safely defer writes until parsing has
    succeeded. Prefix and suffix are retained byte-for-byte at the text level.
    """
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == BEGIN]
    ends = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == END]
    reserved = list(_RESERVED.finditer(text))
    metadata_tokens = list(_HARNESS_META.finditer(text))
    if not begins and not ends and not reserved and not metadata_tokens:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
        raise BindingFormatError("malformed, unmatched, duplicate, nested, or reversed zouj-ai-sdlc markers")
    begin, end = begins[0], ends[0]
    # Exact marker lines cannot contain additional text; every namespace token must be one of the two outer markers.
    exact_tokens = text.count(BEGIN) + text.count(END)
    if exact_tokens != len(reserved):
        raise BindingFormatError("unknown or malformed reserved marker")
    opening = lines[begin]
    closing = lines[end]
    if opening not in (BEGIN + "\n", BEGIN + "\r\n", BEGIN) or closing.rstrip("\r\n") != END:
        raise BindingFormatError("managed markers must occupy their own exact lines")
    prefix = "".join(lines[:begin])
    suffix = "".join(lines[end + 1 :])
    body_lines = lines[begin + 1 : end]
    if not body_lines:
        raise BindingFormatError("managed region is missing harness metadata")
    metadata = body_lines[0].rstrip("\r\n")
    if not metadata.startswith("<!-- harnesses: ") or not metadata.endswith(" -->"):
        raise BindingFormatError("managed region must start with harness metadata")
    if len(metadata_tokens) != 1 or text.count(metadata) != 1:
        raise BindingFormatError("duplicate or malformed harness metadata")
    ids_text = metadata[len("<!-- harnesses: ") : -len(" -->")]
    harnesses = tuple(ids_text.split(",")) if ids_text else ()
    if (
        not harnesses
        or tuple(sorted(set(harnesses))) != harnesses
        or any(harness not in SUPPORTED_HARNESSES for harness in harnesses)
        or any(not item for item in harnesses)
    ):
        raise BindingFormatError("harness metadata must list supported unique ids in sorted order")

    sections = {}
    current = None
    section_lines = []
    for line in body_lines[1:]:
        plain = line.rstrip("\r\n")
        if _ANY_SECTION.match(plain):
            match = _SECTION.fullmatch(plain)
            if match is None:
                raise BindingFormatError("malformed harness section heading")
            if current is not None:
                sections[current] = "".join(section_lines)
            current = match.group(1)
            if current in sections or current not in SUPPORTED_HARNESSES:
                raise BindingFormatError("duplicate or unsupported harness section")
            section_lines = []
        else:
            if current is None:
                if plain.strip():
                    raise BindingFormatError("unexpected text before first harness section")
            else:
                section_lines.append(line)
    if current is not None:
        sections[current] = "".join(section_lines)
    if tuple(sections) != harnesses:
        raise BindingFormatError("harness metadata and generated sections do not match")
    return ManagedRegion(prefix, harnesses, sections, suffix)


def render_region(region, sections):
    """Render a deterministic managed block and preserve the original unowned prefix/suffix."""
    harnesses = tuple(sorted(sections))
    if not harnesses or any(harness not in SUPPORTED_HARNESSES for harness in harnesses):
        raise BindingFormatError("cannot render an empty or unsupported harness set")
    if any("\n### Harness:" in sections[harness] for harness in harnesses):
        raise BindingFormatError("harness section content contains a reserved section heading")
    body = [BEGIN + "\n", "<!-- harnesses: " + ",".join(harnesses) + " -->\n"]
    for harness in harnesses:
        content = sections[harness]
        if content and not content.endswith("\n"):
            content += "\n"
        body.extend((f"### Harness: {harness}\n", content))
    body.append(END + "\n")
    return region.prefix + "".join(body) + region.suffix


def _profiles():
    return json.loads(asset_resources.read_text("defaults/harness-profiles.json", plugin_root=PLUGIN_ROOT))


def _profile_section(harness):
    profiles = _profiles()
    if harness not in profiles:
        raise BindingFormatError(f"unsupported harness {harness!r}; choose one of {', '.join(SUPPORTED_HARNESSES)}")
    profile = profiles[harness]
    template = asset_resources.read_text(profile["template"], plugin_root=PLUGIN_ROOT)
    return profile, template.replace("{{HARNESS_GUIDANCE}}", profile["guidance"]).rstrip() + "\n"


def _target(root, harness):
    profile, content = _profile_section(harness)
    root = Path(root).resolve()
    path = root / profile["target"]
    if path.parent.resolve() != root or path.is_symlink():
        raise BindingFormatError("refusing a symlink or target outside the repository root")
    if path.exists() and not stat.S_ISREG(path.lstat().st_mode):
        raise BindingFormatError("guidance target is not a regular file")
    if path.exists() and path.resolve() != root / profile["target"]:
        raise BindingFormatError("guidance target resolves outside the repository root")
    return root, path, content


def proposed_bind(root, harness):
    """Return (target, old_text, proposed_text), validating target and complete existing marker state."""
    root, path, content = _target(root, harness)
    if path.exists():
        with path.open("r", encoding="utf-8", newline="") as stream:
            old = stream.read()
    else:
        old = ""
    parsed = parse_region(old)
    if parsed is None:
        prefix = old
        if prefix:
            prefix += "\n"
        parsed = ManagedRegion(prefix, (), {}, "")
    sections = dict(parsed.sections)
    sections[harness] = content
    return path, old, render_region(parsed, sections)


def _atomic_write(path, text):
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temporary = tempfile.mkstemp(prefix=".sdlc-bind-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def bind(root, harness, dry_run=False):
    """Bind one harness, returning (target, old, proposed, changed); malformed/unsafe targets raise."""
    path, old, proposed = proposed_bind(root, harness)
    changed = old != proposed
    if dry_run:
        diff = difflib.unified_diff(
            old.splitlines(keepends=True), proposed.splitlines(keepends=True),
            fromfile=str(path) if old else "/dev/null", tofile=str(path),
        )
        return path, old, "".join(diff) if changed else "", changed
    if changed:
        _atomic_write(path, proposed)
    return path, old, proposed, changed


def unbind(root, harness):
    """Remove one harness section; return (target, changed), refusing malformed or unsafe state."""
    _, path, _ = _target(root, harness)
    if not path.exists():
        return path, False
    with path.open("r", encoding="utf-8", newline="") as stream:
        old = stream.read()
    parsed = parse_region(old)
    if parsed is None or harness not in parsed.sections:
        return path, False
    sections = dict(parsed.sections)
    del sections[harness]
    if sections:
        proposed = render_region(parsed, sections)
    else:
        # A nonempty unmanaged prefix is separated from a newly appended region by one generated newline.
        prefix = parsed.prefix[:-1] if parsed.prefix.endswith("\n") else parsed.prefix
        proposed = prefix + parsed.suffix
    if proposed == "":
        path.unlink()
    else:
        _atomic_write(path, proposed)
    return path, True
