import csv
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_references as client


class ReferenceChecker(unittest.TestCase):
    def test_slow_reference_lists_keep_one_request_for_alias_review(self):
        ids = ["27678080", "10.1111/jvim.14586", "PMC5787203", "29214723",
               "32200574", "18638016", "24010489", "23404346", "25639484",
               "26551272", "29021322"]
        with patch.object(client, "urlopen", return_value=io.BytesIO(b'{"results":[]}')) as post:
            client.assess(ids)
        post.assert_called_once()
        self.assertEqual(json.loads(post.call_args.args[0].data), {"ids": ids})
        self.assertEqual(post.call_args.kwargs["timeout"], 360)

    def test_single_reference_preserves_short_timeout(self):
        with patch.object(client, "urlopen", return_value=io.BytesIO(b'{"results":[]}')) as post:
            client.assess(["123"])
        self.assertEqual(post.call_args.kwargs["timeout"], 120)

    def test_batch_with_failure_and_rate_limit(self):
        payload = {"results": [
            {"id": "123", "eligible": True, "effective_tier": "C", "source": {"title": "=Test title"},
             "verifiability": "verified",
             "dimension_signals": [{"name": "Species applicability", "detail": "Study in dogs"}]},
            {"id": "PMC456", "error": "rate limited"},
        ], "notes": ["Limit reached"]}
        out, err = io.StringIO(), io.StringIO()
        with patch.object(client, "urlopen", return_value=io.BytesIO(json.dumps(payload).encode())) as post:
            with redirect_stdout(out), redirect_stderr(err):
                status = client.main(["123", "PMC456", "10.1234/a+b"])
        request = post.call_args.args[0]
        self.assertEqual(request.full_url, "https://vetevidence.com/vecs/batch")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {"ids": ["123", "PMC456", "10.1234/a+b"]})
        rows = list(csv.DictReader(io.StringIO(out.getvalue()), delimiter="\t"))
        self.assertEqual(rows[0]["VECS tier"], "III")
        self.assertEqual(rows[0]["Title"], "'=Test title")
        self.assertEqual(rows[0]["Species applicability"], "Study in dogs")
        self.assertEqual(rows[1]["Status"], "rate limited")
        self.assertEqual(rows[2]["Status"], "No result returned")
        self.assertEqual(rows[2]["VetEvidence"], "https://vetevidence.com/?doi=10.1234%2Fa%2Bb")
        self.assertIn("Limit reached", err.getvalue())
        self.assertEqual(status, 1)

    def test_retracted_source_has_no_usable_tier(self):
        out = io.StringIO()
        result = client.summarize(["123"], {"results": [{"id": "123", "effective_tier": None,
                                   "verifiability": "retracted"}]})
        status = client.report(result, out, io.StringIO())
        self.assertIn("—\tretracted", out.getvalue())
        self.assertIn("No usable tier", out.getvalue())
        self.assertEqual(status, 0)

    def test_invalid_input_never_posts(self):
        for args in [["text about a patient"], ["123"] * 16]:
            with self.subTest(args=args), patch.object(client, "assess") as post:
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    client.main(args)
                post.assert_not_called()


    def test_existing_tool_names_still_resolve(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        for current, previous, args in [
            ("list_veterinary_skills", "list_vetclaw_skills", {"category": "literature"}),
            ("get_veterinary_skill", "get_vetclaw_skill", {"name": "evidence-grading"}),
        ]:
            result = hermes.dispatch(current, args)
            self.assertTrue(result)
            self.assertNotIn("error", result)
            self.assertEqual(result, hermes.dispatch(previous, args))

    def test_hermes_discovery_and_dispatch(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        name = "check_veterinary_references"
        self.assertIn(name, [t["function"]["name"] for t in hermes.tool_schemas()])
        with patch.object(client, "assess", return_value={"results": [{"id": "123", "eligible": True, "effective_tier": "D",
                "verifiability": "verified", "source": {"pmid": "123"}}]}):
            result = hermes.dispatch(name, {"identifiers": ["123"]})
        self.assertEqual(result["results"][0]["tier"], "IV")
        self.assertIn("error", hermes.dispatch(name, {"identifiers": ["patient details"]}))

    def test_alias_exclusions_and_conflicts_survive_hermes_and_tsv(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        source = {"pmid": "111", "pmcid": "PMC333", "doi": "10.1000/shared"}
        for reverse in (False, True):
            for reason in ("retracted", "unverified", "unknown", None, "veto", "conflict"):
                with self.subTest(reverse=reverse, reason=reason):
                    ids = list(source.values())
                    if reverse:
                        ids.reverse()
                    rows = [{"id": i, "source": source, "eligible": True, "effective_tier": "B", "verifiability": "verified"}
                            for i in ids]
                    if reason == "veto":
                        rows[-1].update(eligible=False, eligibility_reason="Requires review")
                    elif reason == "conflict":
                        rows[-1]["source"] = dict(source, pmid="222")
                    else:
                        rows[-1]["verifiability"] = reason
                    with patch.object(client, "assess", return_value={"results": rows}):
                        result = hermes.dispatch("check_veterinary_references", {"identifiers": ids})
                    self.assertEqual([r["identifier"] for r in result["results"]], ids)
                    self.assertTrue(all(r["tier"] is None for r in result["results"]))
                    out = io.StringIO()
                    status = client.report(result, out, io.StringIO())
                    self.assertEqual(status, int(reason == "conflict"))
                    self.assertNotIn("\tII\t", out.getvalue())
                    if reason == "veto":
                        self.assertIn("Requires review", out.getvalue())

    def test_provisional_preprint_and_title_only_species_are_qualified(self):
        row = {"id": "123", "eligible": True, "effective_tier": "C", "clinical_use_tier": "D",
               "verifiability": "preprint", "provisional": True, "assessment_basis": "abstract",
               "source": {"pmid": "123", "species": "canine", "species_evidence": ["Title: Dogs"]}}
        result = client.summarize(["123"], {"results": [row]})
        item = result["results"][0]
        self.assertEqual(item["tier"], "III")
        self.assertEqual(item["clinical_use_tier"], "IV")
        self.assertIn("Suggested by title", item["species_applicability"])
        out = io.StringIO()
        self.assertEqual(client.report(result, out, io.StringIO()), 0)
        self.assertIn("Provisional", out.getvalue())

    def test_duplicate_ids_keep_failed_rows_and_do_not_hide_a_retraction(self):
        items = [{"id": "123", "source": {"pmid": "123"}, "verifiability": status,
                  "eligible": True, "effective_tier": "D"} for status in ("verified", "retracted")]
        items.insert(1, {"id": "123", "error": "rate limited"})
        rows = client.summarize(["123"] * 3, {"results": items})["results"]
        self.assertEqual([r["tier"] for r in rows], [None, None, None])
        self.assertEqual(rows[1]["error"], "rate limited")

    def test_missing_status_cannot_be_treated_as_verified(self):
        row = {"id": "123", "eligible": True, "effective_tier": "D"}
        self.assertIsNone(client.summarize(["123"], {"results": [row]})["results"][0]["tier"])

    def test_population_overrides_animal_indexing_even_on_a_cached_alias(self):
        legacy = {"pmid": "111", "doi": "10.1000/test", "species": "canine",
                  "species_evidence": ["PubMed indexing: Dogs"]}
        for population, label in (("mixed", "Mixed human and animal population"),
                                  ("human", "Human study population"),
                                  ("undetermined", "Species unclear"),
                                  ("animal", "Indexed species: canine")):
            for basis in ("Title:", "Abstract:"):
                with self.subTest(population=population, basis=basis):
                    source = dict(legacy, population=population,
                                  species_evidence=["PubMed indexing: Dogs", basis + " Study population"])
                    rows = [{"id": i, "source": value, "eligible": True, "effective_tier": "C", "verifiability": "verified"}
                            for i, value in (("111", legacy), (legacy["doi"], source))]
                    rows[0].update(clinical_use_tier="C", provisional=True)
                    if population == "human":
                        rows[1]["clinical_use_tier"] = "D"
                    result = client.summarize([row["id"] for row in rows], {"results": rows})
                    if population != "animal":
                        expected = "IV" if population == "human" else None
                        self.assertEqual([r["clinical_use_tier"] for r in result["results"]], [expected, expected])
                    self.assertEqual([r["species_applicability"] for r in result["results"]], [label, label])
                    out = io.StringIO()
                    client.report(result, out, io.StringIO())
                    self.assertEqual(out.getvalue().count(label), 2)
        self.assertEqual(client._species(legacy, []), "Indexed species: canine")
        self.assertEqual(client._species(dict(legacy, species_evidence=["Abstract: Dogs"]), []),
                         "Suggested by abstract: canine")

    def test_missing_or_malformed_eligibility_never_authorizes_a_tier(self):
        row = {"id": "123", "effective_tier": "D", "clinical_use_tier": "D",
               "source": {"pmid": "123"}, "verifiability": "verified"}
        for flags in ({}, {"eligible": None}, {"eligible": 1}, {"eligible": "true"}):
            result = client.summarize(["123"], {"results": [dict(row, **flags)]})
            item = result["results"][0]
            self.assertFalse(item["eligible"])
            self.assertIsNone(item["tier"])
            self.assertIsNone(item["clinical_use_tier"])
            self.assertIn("eligibility", item["eligibility_reason"].lower())

    def test_error_on_duplicate_or_linked_alias_blocks_the_grade(self):
        for other in ("123", "10.1000/test"):
            for reverse in (False, True):
                rows = [
                    {"id": "123", "eligible": True, "verifiability": "verified", "effective_tier": "B",
                     "clinical_use_tier": "B", "source": {"pmid": "123", "doi": "10.1000/test"}},
                    {"id": other, "error": "Conflicting source identifiers", "eligible": False},
                ]
                if reverse:
                    rows.reverse()
                ids = [row["id"] for row in rows]
                assessment = client.summarize(ids, {"results": rows})
                result = assessment["results"]
                self.assertEqual([r["identifier"] for r in result], ids)
                self.assertEqual(result[0 if reverse else 1]["error"], "Conflicting source identifiers")
                self.assertTrue(all(not r["eligible"] and not r["tier"] and not r["clinical_use_tier"]
                                    for r in result))
                out = io.StringIO()
                self.assertEqual(client.report(assessment, out, io.StringIO()), 1)
                self.assertNotIn("Assessed", out.getvalue())

    def test_indexing_alone_does_not_establish_a_mixed_population(self):
        evidence = ["PubMed indexing: Cats", "PubMed indexing: Dogs", "PubMed indexing: Humans"]
        for population in ("mixed", "undetermined", "animal", "human", None):
            source = {"pmid": "123", "species_evidence": evidence}
            if population:
                source["population"] = population
            row = {"id": "123", "source": source, "eligible": True, "verifiability": "verified",
                   "effective_tier": "C", "clinical_use_tier": "C"}
            result = client.summarize(["123"], {"results": [row]})["results"][0]
            self.assertEqual(result["species_applicability"], "Mixed human and animal indexing")
            self.assertEqual(result["population"], "undetermined")
            self.assertIsNone(result["clinical_use_tier"])
            self.assertEqual(result["tier"], "III")

    def test_conflicting_species_do_not_select_a_patient_by_row_order(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        source = {"pmid": "111", "doi": "10.1000/test", "population": "animal"}
        for population in ("animal", None):
            items = [{"id": source[k], "eligible": True, "effective_tier": "C", "clinical_use_tier": "C",
                      "verifiability": "verified", "source": dict(source, species=sp,
                            species_evidence=["PubMed indexing: " + term])}
                     for k, sp, term in (("pmid", "canine", "Dogs"), ("doi", "feline", "Cats"))]
            if not population:
                items[0]["source"].pop("population")
            for rows in (items, items[::-1]):
                ids = [r["id"] for r in rows]
                with self.subTest(ids=ids, population=population):
                    with patch.object(client, "assess", return_value={"results": rows}):
                        result = hermes.dispatch("check_veterinary_references", {"identifiers": ids})
                    for row in result["results"]:
                        self.assertEqual(row["tier"], "III")
                        self.assertEqual(row["population"], "undetermined")
                        self.assertEqual(row["species_applicability"], "Species unclear")
                        self.assertIsNone(row["clinical_use_tier"])
                    out = io.StringIO()
                    client.report(result, out, io.StringIO())
                    tsv = list(csv.DictReader(io.StringIO(out.getvalue()), delimiter="\t"))
                    self.assertEqual([r["Species applicability"] for r in tsv], ["Species unclear"] * 2)
                    self.assertEqual([r["Clinical-use tier"] for r in tsv], ["—", "—"])

    def test_alias_species_use_the_same_signal_fallback_as_the_display(self):
        source = {"pmid": "111", "doi": "10.1000/test", "population": "animal"}
        base = {"eligible": True, "effective_tier": "C", "clinical_use_tier": "C",
                "verifiability": "verified"}
        for first_explicit in (False, True):
            for label, term in (("canine", "Dogs"), ("canine. No target patient species was supplied.", "Dogs"),
                                ("feline", "Cats"), (None, "Cats")):
                rows = [dict(base, id=source[key],
                             source=dict(source, species_evidence=["PubMed indexing: " + mesh]),
                             dimension_signals=[{"name": "Species applicability", "detail": detail}])
                        for key, detail, mesh in (("pmid", "canine", "Dogs"), ("doi", label, term))]
                if first_explicit:
                    rows[0]["source"]["species"] = "canine"
                for order in (rows, rows[::-1]):
                    ids = [row["id"] for row in order]
                    with self.subTest(ids=ids, explicit=first_explicit, label=label):
                        result = client.summarize(ids, {"results": order})
                        agree = term == "Dogs"
                        for row in result["results"]:
                            self.assertEqual(row["tier"], "III")
                            self.assertEqual(row["clinical_use_tier"], "III" if agree else None)
                            self.assertEqual(row["population"], "animal" if agree else "undetermined")
                            self.assertEqual(row["species_applicability"],
                                             f"Indexed species: {label}" if agree else "Species unclear")

    def test_only_public_identifiers_reach_transport(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        for value in ("10.1000/submitted?tracking=PRIVATE_MARKER", "10.1000/test#PRIVATE_MARKER",
                      "10.1000/test%3Ftracking%3DPRIVATE_MARKER", "10.1000/test%2520PRIVATE_MARKER",
                      "10.1000/a%0Atext", "12345678912345", "PMC12345678912345", "PMC1/extra",
                      "https://doi.org/10.1000/test?tracking=PRIVATE_MARKER",
                      "https://pubmed.ncbi.nlm.nih.gov/111/#extra", "https://other.invalid/123"):
            with self.subTest(value=value), patch.object(
                    client, "urlopen", return_value=io.BytesIO(b'{"results":[]}')) as post:
                ids = ["111", value]
                result = hermes.dispatch("check_veterinary_references", {"identifiers": ids})
                post.assert_not_called()
                self.assertIn("error", result)
                self.assertNotIn("PRIVATE_MARKER", result["error"])
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                    client.main(ids)
                with self.assertRaises(ValueError):
                    client.assess(ids)
                post.assert_not_called()

    def test_canonical_links_are_normalized_before_posting(self):
        entries = ["https://doi.org/10.1234/a+b_(test);x:y.z-2", "https://pubmed.ncbi.nlm.nih.gov/111/",
                   "https://www.ncbi.nlm.nih.gov/pubmed/222", "https://pmc.ncbi.nlm.nih.gov/articles/PMC333/",
                   "10.1234/PMC98765", "https://dx.doi.org/10.1234/a%2Bb"]
        expected = ["10.1234/a+b_(test);x:y.z-2", "111", "222", "PMC333", "10.1234/PMC98765", "10.1234/a+b"]
        with patch.object(client, "urlopen", return_value=io.BytesIO(b'{"results":[]}')) as post:
            rows = client.check_references(entries)["results"]
        self.assertEqual(json.loads(post.call_args.args[0].data)["ids"], expected)
        self.assertEqual([r["identifier"] for r in rows], expected)

    def test_cli_does_not_echo_raw_transport_exception(self):
        err = io.StringIO()
        with patch.object(client, "urlopen", side_effect=OSError("PRIVATE_MARKER")), redirect_stderr(err):
            self.assertEqual(client.main(["111"]), 1)
        self.assertNotIn("PRIVATE_MARKER", err.getvalue())

    def test_incomplete_positive_results_block_aliases_and_fail_the_lookup(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integrations/hermes"))
        import vetclaw_hermes as hermes
        ids = ["111", "10.1000/test", "222"]
        positive = {"eligible": True, "verifiability": "verified",
                    "effective_tier": "C", "clinical_use_tier": "C"}
        linked = dict(positive, id=ids[0], source={"pmid": ids[0], "doi": ids[1]})
        control = dict(positive, id=ids[2], source={"pmid": ids[2]})
        for fields in ({}, {"source": None}, {"source": {}},
                       {"source": {"pmid": None, "doi": None, "pmcid": None, "title": "No identity"}},
                       {"source": {"title": " "}}, {"source": {"pmid": None}},
                       {"source": {"doi": ids[1]}, "effective_tier": None}):
            for reverse in (False, True):
                order = ids[::-1] if reverse else ids
                batch = {"results": [control, dict(positive, id=ids[1], **fields), linked]}
                with self.subTest(fields=fields, reverse=reverse), patch.object(client, "assess", return_value=batch):
                    result = hermes.dispatch("check_veterinary_references", {"identifiers": order})
                    rows = {r["identifier"]: r for r in result["results"]}
                    self.assertTrue(rows[ids[1]]["error"])
                    for key in ids[:2]:
                        self.assertFalse(rows[key]["eligible"])
                        self.assertIsNone(rows[key]["tier"])
                        self.assertIsNone(rows[key]["clinical_use_tier"])
                    self.assertEqual(rows[ids[2]]["tier"], "III")
                    out = io.StringIO()
                    with redirect_stdout(out), redirect_stderr(io.StringIO()):
                        self.assertEqual(client.main(order), 1)
                    records = list(csv.DictReader(io.StringIO(out.getvalue()), delimiter="\t"))
                    self.assertEqual([r["Identifier"] for r in records], order)
                    self.assertEqual([r["VECS tier"] for r in records if r["Identifier"] != ids[2]], ["—", "—"])

    def test_legacy_serial_article_codes_round_trip_as_complete_identifiers(self):
        from urllib.parse import quote
        for doi in ("10.1234/1234-567X(2006)20[131:abcd]2.0.CO;2",
                    "10.1234/1234-5678(2004)18<673:abcd>2.0.co;2"):
            with self.subTest(doi=doi):
                entries = [doi, "https://doi.org/" + quote(doi, safe="/"),
                           "https://dx.doi.org/" + quote(doi, safe="")]
                with patch.object(client, "urlopen", return_value=io.BytesIO(b'{"results":[]}')) as post:
                    client.check_references(entries)
                self.assertEqual(json.loads(post.call_args.args[0].data)["ids"], [doi] * len(entries))

    def test_incomplete_or_annotated_serial_article_codes_never_post(self):
        from urllib.parse import quote
        code = "10.1234/1234-5678(2004)18<673:abcd>2.0.co;2"
        for text in (code + " extra", code + "suffix", code + "?x=marker", code + "#marker",
                     code + ";PMID:123", code[:-1], code.replace(">", "]"),
                     code.replace("abcd", "abc d"), code.replace("673:", ""),
                     code.replace("<", "["), "10.1234/study[12:note]2.0.co;2"):
            for value in (text, "https://doi.org/" + quote(text, safe="/")):
                with self.subTest(value=value), patch.object(client, "urlopen") as post:
                    with self.assertRaises(ValueError):
                        client.assess(["123", value])
                    post.assert_not_called()
