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

    def test_requires_one_string_bucket_key(self):
        self.reply.status_code = 200
        for bucket in [{"term": None}, {"term": {}}, {"term": "Dog", "time": "20260101"}]:
            self.reply.json.return_value = {"results": [{**bucket, "count": 1}]}
            with self.assertRaises(OpenFDAVetError):
                self.client.count("animal.species")
        self.reply.json.return_value = {"results": [{"term": "", "count": 2}]}
        self.assertEqual(self.client.count("animal.species")[0]["count"], 2)

    def test_rejects_inconsistent_search_pages(self):
        self.reply.status_code = 200
        event = {"unique_aer_id_number": "a"}
        for rows, total, offset, skip in [
            ([], 4, 0, 0), ([None], 1, 0, 0), ([[]], 1, 0, 0),
            ([event], 4, 0, 2), ([event], 2, 2, 2), ([event, event], 2, 0, 0),
        ]:
            self.reply.json.return_value = {
                "meta": {"results": {"total": total, "skip": offset}}, "results": rows,
            }
            with self.subTest(rows=rows, skip=skip), self.assertRaises(OpenFDAVetError):
                self.client.search(skip=skip, limit=1)

    def test_pagination_cannot_silently_truncate_after_a_short_page(self):
        self.reply.status_code = 200
        first = {"meta": {"results": {"total": 3}}, "results": [{"unique_aer_id_number": "a"}]}
        for total in [0, 3]:
            self.reply.json.side_effect = [first, {"meta": {"results": {"total": total}}, "results": []}]
            pages = self.client.paginate(page_size=2, delay=0)
            self.assertEqual(next(pages), first["results"])
            with self.assertRaises(OpenFDAVetError):
                next(pages)

    def test_invalid_search_windows_fail_before_transport(self):
        for kwargs in [{"limit": 0}, {"skip": -1}, {"skip": 1.5}, {"limit": False}]:
            with self.assertRaises(OpenFDAVetError):
                self.client.search(**kwargs)
        self.session.get.assert_not_called()

    def test_blank_filters_cannot_turn_into_an_unfiltered_request(self):
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": []}
        for name in ("drug", "breed", "reaction", "raw_query"):
            for value in ("", "  "):
                with self.subTest(name=name, value=value), self.assertRaises(OpenFDAVetError):
                    self.client.count("animal.species", **{name: value})
        self.session.get.assert_not_called()

    def test_required_species_cannot_be_omitted_by_helpers(self):
        self.reply.status_code = 200
        self.reply.json.return_value = {"results": []}
        for method in (self.client.top_drugs, self.client.top_breeds, self.client.top_reactions):
            with self.subTest(method=method.__name__), self.assertRaises(OpenFDAVetError):
                method(None)
        self.session.get.assert_not_called()

    def test_total_change_fails_before_yielding_a_mixed_page(self):
        self.reply.status_code = 200
        for total in (2, 4):
            self.reply.json.side_effect = [
                {"meta": {"results": {"total": 3}}, "results": [{"unique_aer_id_number": "first"}]},
                {"meta": {"results": {"total": total}}, "results": [{"unique_aer_id_number": "second"}]},
            ]
            pages = self.client.paginate(page_size=1, delay=0)
            self.assertEqual(next(pages)[0]["unique_aer_id_number"], "first")
            with self.subTest(total=total), self.assertRaises(OpenFDAVetError):
                next(pages)

    def test_contradictory_no_match_response_fails(self):
        self.reply.status_code = 404
        for extra in ({"results": [{"unique_aer_id_number": "a"}]}, {"meta": {"results": {"total": 1}}}):
            self.reply.json.return_value = {
                "error": {"code": "NOT_FOUND", "message": "No matches found!"}, **extra,
            }
            with self.subTest(extra=extra), self.assertRaises(OpenFDAVetError):
                self.client.get_total()

    def test_consuming_a_page_cannot_rewind_the_offset(self):
        self.reply.status_code = 200
        self.reply.json.side_effect = [
            {"meta": {"results": {"total": 2}}, "results": [{"unique_aer_id_number": key}]}
            for key in ("first", "second")
        ]
        pages = self.client.paginate(page_size=1, delay=0)
        self.assertEqual(next(pages).pop()["unique_aer_id_number"], "first")
        self.assertEqual(next(pages)[0]["unique_aer_id_number"], "second")
        self.assertEqual(self.session.get.call_args.kwargs["params"].get("skip", 0), 1)
        self.assertEqual(list(pages), [])
