import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations" / "hermes"))
import vetclaw_hermes as hermes


class TransportTests(unittest.TestCase):
    def test_redacts_failed_requests(self):
        for name, inputs, target in [
            ("check_veterinary_references", {"identifiers": ["12345"]}, "check_references"),
            ("top_adverse_reactions", {"species": "Dog"}, "_openfda_client"),
            ("search_veterinary_adverse_events", {}, "_openfda_client"),
        ]:
            with self.subTest(tool=name), patch.object(hermes, target, side_effect=OSError("SYNTHETIC_KEY")):
                result = hermes.dispatch(name, inputs)
                self.assertIn("error", result)
                self.assertNotIn("SYNTHETIC_KEY", str(result))
