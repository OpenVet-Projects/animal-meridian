"""Unit tests for the Animal Disease Atlas pipeline and compiled public artifacts."""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_atlas
import validate_atlas


class TestAnimalDiseaseAtlas(unittest.TestCase):
    def test_species_extraction_compound_guards(self):
        self.assertEqual(build_atlas.extract_species("guinea pig"), ["Rodent"])
        self.assertNotIn("Porcine", build_atlas.extract_species("guinea pig"))
        self.assertEqual(build_atlas.extract_species("channel catfish"), ["Fish"])
        self.assertNotIn("Feline", build_atlas.extract_species("channel catfish"))
        self.assertEqual(build_atlas.extract_species("freshwater reared salmonids"), ["Fish"])
        self.assertIn("Canine", build_atlas.extract_species("indicated for dogs and cats"))
        self.assertIn("Feline", build_atlas.extract_species("indicated for dogs and cats"))
        self.assertEqual(build_atlas.extract_species("honey bees"), ["Bee"])

    def test_substance_normalization_uk_us(self):
        self.assertEqual(build_atlas.normalize_substance("Amoxycillin Trihydrate"), "amoxicillin")
        self.assertEqual(build_atlas.normalize_substance("Ciclosporin"), "cyclosporine")
        self.assertEqual(build_atlas.normalize_substance("Frusemide Sodium 50 mg"), "furosemide")
        self.assertEqual(build_atlas.normalize_substance("Cefalexin Monohydrate"), "cephalexin")

    def test_safety_scrubber_strips_dosing(self):
        cleaned = build_atlas.scrub_safety("Administer 0.2 mg/kg q24h PO for osteoarthritis.")
        self.assertNotIn("0.2 mg/kg", cleaned)
        self.assertNotIn("q24h PO", cleaned)
        self.assertIn("osteoarthritis", cleaned)

    def test_compiled_atlas_passes_validation(self):
        self.assertEqual(validate_atlas.main(), 0)


if __name__ == "__main__":
    unittest.main()
