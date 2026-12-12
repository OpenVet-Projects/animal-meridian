#!/usr/bin/env python3
"""Validate every Animal Meridian SKILL.md against the frontmatter + structure rules.

Errors (exit 1):
  - empty inventory, duplicate names or invalid frontmatter
  - frontmatter `name` missing or != containing folder name
  - `description` missing or outside the schema's length limits
  - missing `## Overview` or `## Limitations` section

Warnings (exit 0):
  - no "When to Use" section
  - no workflow-style section (content may live under an alternate heading such
    as "Diagnostic Ladder" or "The Pipeline" — accepted, but flagged)

Run:  python3 scripts/validate_skills.py
"""
from __future__ import annotations

from datetime import date
import json
import re
import sys

from skilllib import REPO_ROOT, iter_skills

SCHEMA = json.loads((REPO_ROOT / "schema/skill.schema.json").read_text(encoding="utf-8"))

WORKFLOW_HEADING_RE = re.compile(
    r"^##\s+.*\b(workflow|approach|ladder|pipeline|protocol|steps?|process|"
    r"selection|assessment|staging|calculation|framework|algorithm|diagnostic|"
    r"interpretation|tiers?)\b",
    re.IGNORECASE | re.MULTILINE,
)
WHENTOUSE_RE = re.compile(r"^##\s+When to (Use|Consult)\b", re.IGNORECASE | re.MULTILINE)


def has_heading(body, heading):
    """True if the body contains an H2 whose text starts with ``heading``."""
    return re.search(rf"^##\s+{re.escape(heading)}\b", body, re.MULTILINE | re.IGNORECASE) is not None


def metadata_errors(fm):
    """Apply the string and string-list constraints used by skill.schema.json."""
    for field in SCHEMA["required"]:
        if field not in fm:
            yield f"missing {field}"
    for field, rule in SCHEMA["properties"].items():
        if field not in fm:
            continue
        value = fm[field]
        if rule["type"] == "array":
            if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
                yield f"{field} must be a list of strings"
        elif not isinstance(value, str) or not value.strip():
            yield f"{field} must be a nonempty string"
        elif "pattern" in rule and not re.fullmatch(rule["pattern"], value):
            yield f"invalid {field} format"
        elif "enum" in rule and value not in rule["enum"]:
            yield f"invalid {field}"
        elif len(value.strip()) < rule.get("minLength", 0) or len(value) > rule.get("maxLength", len(value)):
            yield f"{field} length outside schema limits"


def is_review_report(record, name):
    """Require a dedicated review heading and an exact skill reference in the report."""
    path = (REPO_ROOT / record).resolve()
    if (record.startswith("/") or REPO_ROOT not in path.parents or not path.is_file()
            or path.suffix != ".md" or path.name.casefold() in {"readme.md", "skill.md"}):
        return False
    title, _, body = path.read_text(encoding="utf-8").lstrip().partition("\n")
    return bool(re.match(r"^#\s+.*\breview\b", title, re.I)
                and re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", body))


def main():
    errors = []
    warnings = []
    seen = set()
    try:
        skills = list(iter_skills())
    except ValueError as exc:
        print(f"ERROR {exc}")
        return 1
    count = len(skills)
    if not count:
        errors.append("empty skill inventory")
    for path, _category, fm, body in skills:
        rel = path.relative_to(REPO_ROOT)
        folder = path.parent.name

        if not fm:
            errors.append(f"{rel}: missing YAML frontmatter")
            continue

        invalid = list(metadata_errors(fm))
        if invalid:
            errors.extend(f"{rel}: {error}" for error in invalid)
            continue
        name = fm["name"]
        if name != folder:
            errors.append(f"{rel}: frontmatter name '{name}' != folder '{folder}'")
        if name in seen:
            errors.append(f"{rel}: duplicate skill name '{name}'")
        seen.add(name)

        record = fm.get("review_record")
        if record and not is_review_report(record, name):
            errors.append(f"{rel}: review_record must link to a Markdown review report naming this skill")
        if "last_reviewed" in fm:
            try:
                reviewed = date.fromisoformat(fm["last_reviewed"])
                if reviewed.isoformat() != fm["last_reviewed"]:
                    raise ValueError
            except ValueError:
                errors.append(f"{rel}: last_reviewed must use YYYY-MM-DD")

        if not has_heading(body, "Overview"):
            errors.append(f"{rel}: missing '## Overview' section")
        if not has_heading(body, "Limitations"):
            errors.append(f"{rel}: missing '## Limitations' section")

        if not WHENTOUSE_RE.search(body):
            warnings.append(f"{rel}: no 'When to Use' section (recommended)")
        if not WORKFLOW_HEADING_RE.search(body):
            warnings.append(f"{rel}: no workflow-style section found (recommended)")

    for w in warnings:
        print(f"WARN  {w}")
    for e in errors:
        print(f"ERROR {e}")
    print(f"\nChecked {count} skills: {len(errors)} error(s), {len(warnings)} warning(s).")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
