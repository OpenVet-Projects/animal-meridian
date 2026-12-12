"""Regression checks on the content distributed to human readers and agents."""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations/hermes"))
sys.path.insert(0, str(ROOT / "scripts"))
import vetclaw_hermes as hermes
import sync_safety_warnings as warning_sync

HELD = ("fluid-therapy", "nsaid-safety", "withdrawal-times", "farad-withdrawal", "lethal-variance-detection")
NSAID = r"meloxicam|carprofen|robenacoxib|deracoxib|firocoxib|phenylbutazone|flunixin|NSAIDs?"
REGIMEN = r"\d\s*(?:m(?:c?g|L)|mEq)\b|\b(?:BID|TID|SID|QID|q\d+h)\b"
WITHDRAWAL = r"\d\s*(?:days?|hrs?|hours?|weeks?|[x×])\b"


class ClinicalContainment(unittest.TestCase):
    def test_evidence_synthesis_preserves_disagreement_and_cohort_overlap(self):
        path = ROOT / "skills/literature/evidence-grading/SKILL.md"
        skill = path.read_text()
        self.assertEqual(hermes.dispatch("get_veterinary_skill", {"name": "evidence-grading"})["content"], skill)
        for required in ("opposing results", "same cohort", "exactly 20", "leave the level unassigned",
                         "Verification", "Study population", "Evidence gaps"):
            self.assertIn(required, skill)

    def test_copied_and_agent_loaded_skills_stand_alone(self):
        catalog = {s["name"]: s for s in json.loads((ROOT / "index.json").read_text())["skills"]}
        with tempfile.TemporaryDirectory() as temp:
            for name in HELD:
                with self.subTest(name=name):
                    entry = catalog[name]
                    path = ROOT / entry["path"]
                    copied = shutil.copytree(path.parent, Path(temp) / name)
                    content = (copied / "SKILL.md").read_text()
                    for tool in ("get_veterinary_skill", "get_vetclaw_skill"):
                        self.assertEqual(hermes.dispatch(tool, {"name": name})["content"], content)
                    self.assertIn("pending veterinary review", entry["description"].lower())
                    body = content.split("---", 2)[2]
                    self.assertIn("pending veterinary review", body.lower())
                    self.assertIn("veterinarian", body.lower())
                    self.assertNotRegex(body, r"(?im)^\s*\||" + REGIMEN + "|" + WITHDRAWAL)

    def test_nsaid_hold_includes_mismatches_and_combinations(self):
        content = (ROOT / "skills/safety/nsaid-safety/SKILL.md").read_text().lower()
        for term in ("species", "jurisdiction", "product", "formulation", "route", "indication",
                     "phase", "duration", "contraindications", "other nsaids", "corticosteroids",
                     "missing", "mismatch", "do not"):
            with self.subTest(term=term):
                self.assertIn(term, content)

    def test_withdrawal_does_not_offer_generic_clearance(self):
        for name in ("pharma/withdrawal-times", "databases/farad-withdrawal"):
            content = (ROOT / "skills" / name / "SKILL.md").read_text().lower()
            for term in ("jurisdiction", "product", "route", "production class", "commodity",
                         "verified label", "case-specific", "restricted", "unknown", "do not"):
                with self.subTest(skill=name, term=term):
                    self.assertIn(term, content)

    def test_existing_prohibition_remains_explicit_without_an_interval(self):
        text = (ROOT / "skills/pharma/withdrawal-times/SKILL.md").read_text()
        self.assertRegex(text, r"(?i)enrofloxacin.*poultry.*prohibited")
        self.assertIn("fda.gov/animal-veterinary/antimicrobial-resistance/", text)

    def test_copies_cannot_reintroduce_held_guidance(self):
        for path in (ROOT / "skills").glob("*/*/SKILL.md"):
            text = path.read_text()
            with self.subTest(skill=path.parent.name):
                for line in text.splitlines():
                    if re.search(NSAID, line, re.I):
                        self.assertNotRegex(line, "(?i)" + REGIMEN)
                    if re.search(r"\b(?:meat|slaughter|withdrawal|milk discard)\b", line, re.I):
                        self.assertNotRegex(line, "(?i)" + WITHDRAWAL)
                self.assertNotRegex(text, r"(?i)\b(?:safe in (?:most )?(?:dogs|humans)|safe for dogs|"
                                    r"safe to use with caution|feline-approved drugs|"
                                    r"standard labels used if no explicit withdrawal|feline doses are fraction|"
                                    r"\d\s*mEq/kg/hr|\d+\s*mL/kg/(?:hr|hour))\b")

    def test_review_does_not_republish_withdrawn_material(self):
        doc = (ROOT / "docs/clinical-review-2026.md").read_text()
        self.assertNotIn("all 14 corrections are confirmed", doc.lower())
        for item in (1, 2, 3, 4, 5, 6, 9, 10, 13):
            with self.subTest(item=item):
                summary = next(line for line in doc.splitlines() if line.startswith(f"| {item} |"))
                section = doc.split(f"## Item {item} ", 1)[1].split("\n## ", 1)[0]
                for part in (summary, section):
                    self.assertIn("pending veterinary review", part.lower())
                    self.assertNotRegex(part, r"(?i)confirmed|" + REGIMEN + "|" + WITHDRAWAL)

    def test_matrix_rejects_missing_or_unreviewed_clearance(self):
        matrix, demo = warning_sync.MATRIX.read_text(), warning_sync.DEMO.read_text()
        self.assertEqual(warning_sync.render(matrix, demo), demo)
        self.assertNotRegex(matrix + demo, r"(?i)\bsafe\b|no known risk|" + REGIMEN)
        for invalid in (matrix.replace("| Pending |", "| Safe |", 1),
                        "\n".join(row for row in matrix.splitlines() if "Permethrin" not in row)):
            with self.assertRaises(ValueError):
                warning_sync.render(invalid, demo)
        with self.assertRaises(ValueError):
            warning_sync.render(matrix, "<html></html>")
