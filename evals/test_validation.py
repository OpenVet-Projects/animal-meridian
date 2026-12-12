"""Check the frontmatter contract against isolated fixture inventories."""
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import skilllib
import validate_skills


class SkillValidation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for module, key, value in ((validate_skills, "REPO_ROOT", self.root),
                                   (skilllib, "SKILLS_DIR", self.root / "skills")):
            mock = patch.object(module, key, value)
            mock.start()
            self.addCleanup(mock.stop)

    def add(self, metadata="", name="test-skill", category="example"):
        folder = self.root / "skills" / category / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: Example skill for testing\n{metadata}\n---\n"
            "## Overview\n## When to Use\n## Workflow\n## Limitations\n", encoding="utf-8")

    def validate(self):
        with redirect_stdout(io.StringIO()):
            return validate_skills.main()

    def test_empty_and_duplicate_catalogs_are_invalid(self):
        self.assertEqual(self.validate(), 1)
        self.add()
        self.assertEqual(self.validate(), 0)
        self.add(category="second")
        self.assertEqual(self.validate(), 1)

    def test_folder_name_must_match_schema(self):
        self.add(name="NotValid")
        self.assertEqual(self.validate(), 1)

    def test_description_length_limit(self):
        self.add()
        header = self.root / "skills/example/test-skill/SKILL.md"
        header.write_text(header.read_text().replace("Example skill for testing", "x" * 401))
        self.assertEqual(self.validate(), 1)

    def test_invalid_frontmatter_fails_validation(self):
        (self.root / "LICENSE").write_text("Unrelated document")
        (self.root / "other.md").write_text("# Review of a different skill")
        for value in ("name: test-skill", "review_record: other.md", "evidence_tier: fabricated",
                      "species: [unterminated", "species: cat", "reviewer: [one, two]",
                      "sources: [one, 2]", "review_record: LICENSE", "last_reviewed: 2026-02-30",
                      "bad line", 'reviewer: "unterminated'):
            with self.subTest(value=value):
                self.add(value)
                self.assertEqual(self.validate(), 1)

    def test_review_record_must_be_a_report_for_this_exact_skill(self):
        for path, content in (("README.md", "# Animal Meridian\n\nSkills include test-skill."),
                              ("catalog.md", "# Skill catalog\n\nSee test-skill for the review."),
                              ("review.md", "# Clinical review\n\nClaims examined in test-skill-beta.")):
            with self.subTest(path=path):
                (self.root / path).write_text(content)
                self.add("review_record: " + path)
                self.assertEqual(self.validate(), 1)

    def test_documented_provenance_and_string_lists(self):
        (self.root / "review.md").write_text("# Review\n\nClaims examined in test-skill.")
        self.add('evidence_tier: emerging\nspecies: [dog, cat]\nsources:\n  - "Example: reference"\n'
                 'last_reviewed: 2026-12-01\nreview_record: review.md')
        self.assertEqual(self.validate(), 0)
