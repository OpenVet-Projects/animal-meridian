import unittest
from unittest.mock import MagicMock

from openfda_vet import OpenFDAVet, OpenFDAVetError


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.session = MagicMock()
        self.reply = self.session.get.return_value
        self.client = OpenFDAVet(api_key="SYNTHETIC_KEY", session=self.session)

    def test_only_documented_404_means_no_results(self):
        self.reply.status_code = 404
        self.reply.json.return_value = {"error": {"code": "NOT_FOUND", "message": "No matches found!"}}
        self.assertEqual(self.client.get_total(), 0)
        self.assertEqual(self.client.top_drugs("Dog"), [])
        for status, payload in [(404, {"error": {"code": "NOT_FOUND"}}), (200, {}),
                                (200, {"meta": {"results": {"total": -1}}, "results": []})]:
            self.reply.status_code, self.reply.json.return_value = status, payload
            with self.assertRaises(OpenFDAVetError):
                self.client.get_total()
        self.reply.json.return_value = {"results": [{}]}
        with self.assertRaises(OpenFDAVetError):
            self.client.top_drugs("Dog")

    def test_errors_are_redacted(self):
        self.reply.text = "SYNTHETIC_KEY"
        self.reply.json.side_effect = ValueError("SYNTHETIC_KEY")
        for status in [404, 500, 200, None]:
            self.reply.status_code = status
            if status is None:
                self.session.get.side_effect = OSError("SYNTHETIC_KEY")
            with self.assertRaises(OpenFDAVetError) as caught:
                self.client.search()
            self.assertNotIn("SYNTHETIC_KEY", str(caught.exception))

    def test_dates_and_product_fields(self):
        for filters in [{"date_to": "2024-02-30"}, {"date_from": "2025-01-01", "date_to": "2024-01-01"}]:
            with self.assertRaises(OpenFDAVetError):
                self.client.search(**filters)
        self.session.get.assert_not_called()
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": [], "meta": {"results": {"total": 0}}}
        self.client.search(drug="Example", date_to="2000-12-31")
        self.assertEqual(self.session.get.call_args.kwargs["params"]["search"],
                         '(drug.brand_name:"EXAMPLE" OR drug.active_ingredients.name:"EXAMPLE") '
                         'AND original_receive_date:[* TO 20001231]')
        self.reply.json.return_value = {"results": [{"term": "Example", "count": 1}]}
        self.assertEqual(self.client.top_drugs("Dog"), [{"term": "Example", "count": 1}])
        self.assertEqual(self.session.get.call_args.kwargs["params"]["count"], "drug.active_ingredients.name.exact")

    def test_date_counts_preserve_time_buckets(self):
        buckets = [{"time": "20251201", "count": 42}]
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": buckets}
        self.assertEqual(self.client.count("original_receive_date", exact=False), buckets)

    def test_species_case_and_keyword_counts(self):
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": [{"term":"Example", "count":2}]}
        for value, expected in [("DOG", "Dog"), ("cat", "Cat")]:
            self.client.count("animal.species", species=value)
            params = self.session.get.call_args.kwargs["params"]
            self.assertEqual(params["count"], "animal.species")
            self.assertEqual(params["search"], f'animal.species:"{expected}"')
        self.client.count("original_receive_date")
        self.assertEqual(self.session.get.call_args.kwargs["params"]["count"],"original_receive_date")

    def test_multiword_species_use_both_observed_capitalizations(self):
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": []}
        for value, first, second in [
            (" guinea pig ", "Guinea Pig", "Guinea pig"),
            ("White tailed deer", "White Tailed Deer", "White tailed deer"),
            ("TURTLE DOVE", "Turtle Dove", "Turtle dove"),
        ]:
            self.client.count("animal.species", species=value, reaction="Example")
            params = self.session.get.call_args.kwargs["params"]
            self.assertEqual(params["search"],
                             f'(animal.species:"{first}" OR animal.species:"{second}") '
                             'AND reaction.veddra_term_name:"Example"')

    def test_empty_species_never_broadens_the_query(self):
        for species in ("", "   "):
            with self.assertRaises(OpenFDAVetError):
                self.client.top_drugs(species)
        self.session.get.assert_not_called()
