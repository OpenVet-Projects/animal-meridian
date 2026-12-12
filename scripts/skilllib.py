"""Shared helpers for Animal Meridian skill tooling (dependency-free, stdlib only).

Used by validate_skills.py and generate_index.py. Deliberately avoids PyYAML so
the tooling runs anywhere with a bare Python 3 interpreter.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = REPO_ROOT / "skills"


def _string(value):
    """Accept the skill format's plain or quoted strings, not YAML structures."""
    if value.startswith('"'):
        return json.loads(value)
    if re.fullmatch(r"'(?:[^']|'')*'", value):
        return value[1:-1].replace("''", "'")
    if (not value or value[0] in "'[{}]!&*|>%" or ": " in value or
            re.fullmatch(r"true|false|null|~|[-+]?\d+(?:\.\d+)?", value, re.I)):
        raise ValueError("expected a string (quote numeric or reserved values)")
    return value


def parse_frontmatter(text):
    """Parse a minimal YAML frontmatter block (``--- ... ---``) into a dict.

    Supports one-line strings and lists of strings in skill headers.
    Returns ``(frontmatter_dict, body_str)``; frontmatter is ``{}`` if absent.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return {}, text
    fm = {}
    pending = None
    for line in lines[1:end]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if pending and stripped.startswith("- "):
            fm[pending].append(_string(stripped[2:].strip()))
            continue
        if pending and not fm[pending]:
            raise ValueError(f"missing value for {pending}")
        pending = None
        key, _, value = line.partition(":")
        if not re.fullmatch(r"[A-Za-z_][\w-]*", key) or ":" not in line or key in fm:
            raise ValueError(f"malformed or duplicate field {key!r}")
        value = value.strip()
        if not value:
            pending = key
            fm[key] = []
        elif value.startswith("[") and value.endswith("]"):
            # Use JSON syntax for strings containing commas.
            try:
                fm[key] = json.loads(value)
            except json.JSONDecodeError:
                fm[key] = [_string(part.strip()) for part in value[1:-1].split(",")]
        else:
            fm[key] = _string(value)
    if pending and not fm[pending]:
        raise ValueError(f"missing value for {pending}")
    body = "\n".join(lines[end + 1:])
    return fm, body


def iter_skills():
    """Yield ``(path, category, frontmatter, body)`` for each ``skills/*/*/SKILL.md``."""
    for skill_file in sorted(SKILLS_DIR.glob("*/*/SKILL.md")):
        category = skill_file.parent.parent.name
        text = skill_file.read_text(encoding="utf-8")
        try:
            fm, body = parse_frontmatter(text)
        except ValueError as exc:
            raise ValueError(f"{skill_file}: {exc}") from exc
        yield skill_file, category, fm, body
