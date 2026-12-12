import json
import os
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class SafetyDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.close)
        self.page.context.set_offline(True)
        self.page.set_content((ROOT / "demo/safety-checker.html").read_text(encoding="utf-8"))
        self.result = self.page.locator("#result")

    def lookup(self, species, substance):
        self.page.select_option("#species", species)
        self.page.fill("#substance", substance)
        self.page.click("button")
        self.assertTrue(self.result.is_visible())

    def assert_cleared(self):
        self.assertFalse(self.result.is_visible())
        self.assertEqual(self.result.text_content(), "")
        self.assertTrue(self.page.locator("a[href^='tel:']").first.is_visible())

    def test_species_edits_clear_in_both_directions(self):
        for before, after in (("dog", "cat"), ("cat", "dog"), ("cat", "")):
            with self.subTest(before=before, after=after):
                self.lookup(before, "permethrin")
                self.page.select_option("#species", after)
                self.assert_cleared()

    def test_typing_clearing_and_preset_changes(self):
        for value in ("permethri", "", "Carprofen (Rimadyl)"):
            with self.subTest(value=value):
                self.lookup("cat", "permethrin")
                self.page.fill("#substance", value)
                self.assert_cleared()

    def test_review_cases(self):
        cases = json.loads((ROOT / "evals/cases.json").read_text())
        lookups = [case["demo"] for case in cases if "demo" in case]
        lookups.extend([
            {"species": "", "substance": "garlic", "level": "unknown", "text": "select a species"},
            {"species": "horse", "substance": "grapefruit", "level": "unknown", "text": "Substance Not Found"},
            {"species": "horse", "substance": "Onions / Garlic", "level": "caution", "text": "Toxic to horses"},
            {"species": "cat", "substance": "permethrin", "level": "lethal", "text": "emergency"},
            {"species": "dog", "substance": "permethrin", "level": "unknown", "text": "Pending"},
            {"species": "bird", "substance": "chocolate", "level": "caution", "text": "Caution"},
        ])
        for case in lookups:
            with self.subTest(case=case):
                self.lookup(case["species"], case["substance"])
                self.assertEqual(self.result.get_attribute("class"), "result " + case["level"])
                self.assertIn(case["text"], self.result.inner_text())

    def test_previous_emergency_referrals_survive_alias_lookups(self):
        # Preserve every emergency pair from the prior demo, including non-preset spellings.
        cases = {
            "tylenol": ("cat", "bird"),
            "advil": ("cat", "rabbit", "bird"),
            "permethrin": ("cat",),
            "cocoa": ("dog",),
            "xylitol": ("dog",),
            "raisins": ("dog",),
            "lily": ("cat",),
            "antifreeze": ("dog", "cat", "horse", "rabbit", "bird", "cattle"),
            "efudex": ("dog", "cat"),
            "thc": ("dog",),
            "teflon": ("bird",),
            "garlic": ("cat",),
        }
        for substance, animals in cases.items():
            for animal in animals:
                with self.subTest(animal=animal, substance=substance):
                    self.lookup(animal, substance)
                    self.assertIn("Seek emergency veterinary care immediately", self.result.inner_text())

    def test_print_table_has_a_repeating_header_for_every_species(self):
        self.page.emulate_media(media="print")
        header = self.page.locator("table thead")
        self.assertEqual(header.count(), 1)
        self.assertEqual(header.evaluate("el => getComputedStyle(el).display"), "table-header-group")
        species = self.page.locator('#species option[value]:not([value=""])').all_text_contents()
        self.assertEqual(header.locator('th[scope="col"]').all_text_contents(), ["Substance", *species])
        self.assertEqual(self.page.locator("table tbody tr").count(),
                         self.page.locator("#substances option").count())

    def test_warnings_are_visible_before_lookup_and_on_print(self):
        table = self.page.locator("table")
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 860})
            for media in ("screen", "print"):
                with self.subTest(width=width, media=media):
                    self.page.emulate_media(media=media)
                    self.assertFalse(self.result.is_visible())
                    self.assertIn("US FDA boxed warning", table.inner_text())
                    self.assertIn("Toxic to horses", table.inner_text())
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                    if media == "print":
                        self.assertTrue(self.page.locator(".matrix").evaluate(
                            "el => el.scrollWidth <= el.clientWidth + 1"))

    def test_keyboard_lookups_include_warning_text_and_clear_on_edit(self):
        for animal, substance, warning in (("cat", "Meloxicam", "US FDA boxed warning"),
                                           ("horse", "Onions / Garlic", "Toxic to horses")):
            with self.subTest(animal=animal):
                self.page.select_option("#species", animal)
                self.page.fill("#substance", substance)
                self.page.press("#check", "Enter")
                self.assertIn(warning, self.result.inner_text())
                self.page.fill("#substance", substance + " edited")
                self.assert_cleared()

    def test_all_presets_agree_with_the_visible_matrix(self):
        combinations = self.page.evaluate("""() => {
          const species = document.querySelector('#species');
          const substance = document.querySelector('#substance');
          const table = document.querySelector('table');
          const result = document.querySelector('#result');
          const records = [];
          for (const option of substance.list.options) {
            const row = Array.from(table.rows).find(r => r.cells[0].textContent === option.value);
            for (const animal of species.options) {
              if (!animal.value) continue;
              species.value = animal.value;
              substance.value = option.value;
              document.querySelector('button').click();
              const column = Array.from(table.rows[0].cells).findIndex(c => c.textContent === animal.text);
              records.push([animal.text, option.value, row?.cells[column]?.innerText,
                            result.className, result.innerText]);
            }
          }
          return records;
        }""")
        self.assertEqual(len(combinations), 96)
        for animal, substance, cell, style, result in combinations:
            label, _, detail = cell.partition("\n")
            if detail:
                self.assertIn(detail, result, (animal, substance))
            self.assertIn(label, ("Pending", "Caution", "Emergency"), (animal, substance))
            expected = {"Pending": "unknown", "Caution": "caution", "Emergency": "lethal"}[label]
            self.assertEqual(style, "result " + expected, (animal, substance))
            self.assertIn(animal, result)
            self.assertIn(substance, result)
            self.assertIn(label, result)
            self.assertIn("veterinarian", result.lower())
