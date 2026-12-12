"""Check the distributed skill examples against the veterinary event field reference."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = (ROOT / "skills/databases/openfda-animal/SKILL.md").read_text(encoding="utf-8")


class OpenFDAExamples(unittest.TestCase):
    def test_examples_use_the_veterinary_event_endpoint_and_fields(self):
        endpoints = re.findall(r"https://api\.fda\.gov/animalandveterinary/[\w.]+", SKILL)
        self.assertEqual(set(endpoints), {"https://api.fda.gov/animalandveterinary/event.json"})
        self.assertIn("https://open.fda.gov/fields/animalandveterinaryevent_reference.pdf", SKILL)
        self.assertNotRegex(SKILL, r"\b(?:drug\.name|reaction\.(?:outcome|severity)|animal\.species\.exact)\b")
        self.assertIn("outcome.medical_status", SKILL)
        self.assertIn("animal.breed.breed_component", SKILL)

    def test_query_parameters_preserve_case_and_match_both_product_fields(self):
        self.assertIn("count=animal.species\n", SKILL)
        self.assertIn("count=drug.active_ingredients.name.exact", SKILL)
        self.assertIn('animal.species:"Guinea Pig"', SKILL)
        self.assertNotRegex(SKILL, r'animal\.species:"(?:DOG|CAT|GUINEA PIG)"')
        self.assertIn('(drug.brand_name:"EXAMPLE" OR drug.active_ingredients.name:"EXAMPLE")', SKILL)
        self.assertIn("MSK", SKILL)

    def test_sdk_examples_count_whole_species_names_without_a_suffix(self):
        python = re.search(r"```python\n(.*?)```", SKILL, re.S).group(1)
        typescript = re.search(r"```typescript\n(.*?)```", SKILL, re.S).group(1)
        ast.parse(python)
        self.assertIn('count("animal.species", exact=False)', python)
        self.assertIn('count("animal.species", { exact: false })', typescript)
        for example in (python, typescript):
            self.assertIn("drug.active_ingredients.name", example)

    def test_food_animal_hold_is_preserved(self):
        self.assertIn("Withdrawal estimates are withheld pending veterinary review.", SKILL)
        self.assertIn("Do not give a release date or interval.", SKILL)
