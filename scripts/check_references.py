#!/usr/bin/env python3
"""Check up to 15 public citation identifiers with the hosted VetEvidence service."""

import argparse
import csv
import json
import re
import sys
from collections import defaultdict, deque
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://vetevidence.com/vecs/batch"
PMID = re.compile(r"(?:https?://(?:pubmed\.ncbi\.nlm\.nih\.gov|(?:www\.)?ncbi\.nlm\.nih\.gov/pubmed)/)?"
                  r"([1-9][0-9]{0,7})/?", re.I | re.ASCII)
PMCID = re.compile(r"(?:https?://(?:pmc\.ncbi\.nlm\.nih\.gov|(?:www\.)?ncbi\.nlm\.nih\.gov/pmc)/articles/)?"
                   r"(PMC[1-9][0-9]{0,7})/?", re.I | re.ASCII)
DOI = re.compile(r"10\.[0-9]{4,9}/[A-Za-z0-9._;()/+:-]+")
# Legacy serial article DOIs use paired delimiters around a page and code.
# Only accept those delimiters inside this complete bibliographic format.
SICI_DOI = re.compile(r"10\.[0-9]{4,9}/[0-9]{4}-[0-9]{3}[0-9X]\([0-9]{4}\)[0-9]+"
                      r"(?:<[0-9]+:[a-z0-9]+>|\[[0-9]+:[a-z0-9]+\])2\.0\.co;2", re.I | re.ASCII)
TIERS = {"A": "I", "B": "II", "C": "III", "D": "IV", "E": "V"}
MIXED_INDEX = "Mixed human and animal indexing"


def _identifier(value):
    # Accept only a whole identifier or an exact public resolver link. Never
    # forward the input URL, query parameters, fragments, or surrounding text.
    if isinstance(value, str):
        for pattern in (PMID, PMCID):
            match = pattern.fullmatch(value)
            if match:
                return match[1].upper()
        doi = unquote(re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value, flags=re.I | re.ASCII))
        if SICI_DOI.fullmatch(doi):
            return doi
        if (DOI.fullmatch(doi) and not doi.endswith("/") and
                not re.search(r";(?:PMID|PMCID|DOI):", doi, re.I)):
            return doi
    raise ValueError("Use one public PMID, PMCID or DOI per entry without query strings or fragments.")


def validate(identifiers):
    if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 15:
        raise ValueError("Supply 1–15 identifiers per request.")
    return [_identifier(value) for value in identifiers]


def assess(identifiers):
    ids = validate(identifiers)
    request = Request(ENDPOINT, data=json.dumps({"ids": ids}).encode(),
                      headers={"Content-Type": "application/json", "Accept": "application/json",
                               "User-Agent": "AnimalMeridian-reference-checker/1.0"})
    # VetEvidence checks sources sequentially and reconciles aliases across the
    # whole list. Match the published-record check's six-minute batch timeout.
    with urlopen(request, timeout=360 if len(ids) > 1 else 120) as response:
        return json.load(response)


def assessment_link(identifier):
    if identifier.isdigit():
        field = "pmid"
    elif identifier.upper().startswith("PMC"):
        field = "pmcid"
    else:
        field = "doi"
    return "https://vetevidence.com/?" + urlencode({field: identifier})


def _group_rows(rows):
    """Connect confirmed aliases transitively, even if a bridging row arrives last."""
    groups = []
    for row in rows:
        # A failed duplicate or linked alias can veto a stale positive result.
        # Keep the original error on its own row for reporting.
        keys = row.pop("_aliases")
        members = [row]
        for group in groups[:]:
            if keys.intersection(group[0]):
                keys.update(group[0])
                members.extend(group[1])
                groups.remove(group)
        groups.append((keys, members))
    return groups


def _reconcile(keys, members):
    # Keep every submitted row. Conflicting identities must not be combined
    # into one assessment, even if the bridge is a shared DOI.
    conflict = any(sum(bool(re.fullmatch(pattern, key)) for key in keys) > 1
                   for pattern in (r"[0-9]+", r"pmc[0-9]+", r"10\..+"))
    if conflict:
        for row in members:
            row["error"] = row["error"] or "Conflicting source identifiers. Check the original record."
            row["eligible"] = False
            row["eligibility_reason"] = row["error"]
            row["tier"] = row["clinical_use_tier"] = None
        return

    # Match the web review's most cautious snapshot. A missing status, a
    # service veto or an invalid grade cannot be rescued by a cached alias.
    order = {"retracted": 0, "predatory": 1, "preprint": 3, "verified": 4}
    def priority(row):
        grade = row["tier"]
        return (row["eligible"], order.get(row["verification"], 2),
                -list(TIERS.values()).index(grade) if grade else 0,
                not row["provisional"], row["identifier"])
    selected = min(members, key=priority)
    # Keep the explicit population even if the selected grade is from an
    # older alias carrying only animal indexing.
    populations = {row["population"] for row in members if row["population"]}
    population = selected["population"]
    species = selected["species_applicability"]
    clinical = selected["clinical_use_tier"]
    if populations:
        population = ("mixed" if "mixed" in populations else
                      next(iter(populations)) if len(populations) == 1 else "undetermined")
        matches = [row for row in members if row["population"] == population]
        species = min(matches, key=priority)["species_applicability"] if matches else "Species unclear"
        clinical = None
        if selected["eligible"] and population in ("human", "animal"):
            grades = [row["clinical_use_tier"] for row in matches]
            if grades and all(grades):
                rank = list(TIERS.values()).index
                weakest = max(grades, key=rank)
                if rank(weakest) >= rank(selected["tier"]):
                    clinical = weakest
    # A valid study tier says nothing about which indexed species to prefer.
    # Compare sets so that different orderings of the same list still agree.
    species_sets = {row["_species_set"] for row in members if row["_species_set"]}
    unidentified = any(row["population"] == "animal" and not row["_species_set"] for row in members)
    if population in (None, "animal") and (len(species_sets) > 1 or unidentified):
        population, species, clinical = "undetermined", "Species unclear", None
    for row in members:
        row["population"] = population
        row["species_applicability"] = species
        row["clinical_use_tier"] = clinical
        for key in ("eligible", "eligibility_reason", "tier", "verification",
                    "provisional", "assessment_basis"):
            row[key] = selected[key]


def _species_detail(source, signals):
    """Legacy assessments may have the species only in the dimension signal."""
    detail = source.get("species") or next((s.get("detail") for s in signals
                  if isinstance(s, dict) and s.get("name") == "Species applicability"), None)
    if detail is not None and not isinstance(detail, str):
        raise ValueError("VetEvidence returned unexpected species metadata.")
    return detail


def _species(source, signals):
    population = source.get("population")
    evidence = source.get("species_evidence") or []
    if not isinstance(evidence, list) or not all(isinstance(e, str) for e in evidence):
        raise ValueError("VetEvidence returned unexpected species metadata.")
    indexed = [e for e in evidence if e.startswith("PubMed indexing:")]
    mixed_index = "PubMed indexing: Humans" in indexed and len(set(indexed)) > 1
    if mixed_index and len(indexed) == len(evidence):
        return MIXED_INDEX
    if population == "mixed":
        return "Mixed human and animal population"
    if population == "human":
        return "Human study population"
    if population and population != "animal":
        return "Species unclear"
    detail = _species_detail(source, signals)
    if mixed_index:
        return MIXED_INDEX
    if indexed:
        return f"Indexed species: {detail}" if detail else "Species unclear"
    if any(e.startswith("Title:") for e in evidence):
        return f"Suggested by title: {detail}" if detail else "Species unclear"
    if any(e.startswith("Abstract:") for e in evidence):
        return f"Suggested by abstract: {detail}" if detail else "Species unclear"
    return "Species unclear" if source.get("species") else detail


def summarize(identifiers, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("VetEvidence returned an unexpected response.")
    by_id = defaultdict(deque)
    for item in payload["results"]:
        if not isinstance(item, dict) or item.get("id") not in identifiers:
            raise ValueError("VetEvidence returned an unexpected result identifier.")
        by_id[item["id"]].append(item)

    results = []
    for identifier in identifiers:
        queue = by_id[identifier]
        row = queue.popleft() if queue else {"error": "No result returned"}
        error = row.get("error")
        verification = row.get("verifiability")
        signals = row.get("dimension_signals") or []
        source = row.get("source") or {}
        if (not isinstance(source, dict) or not isinstance(signals, list)
                or (verification is not None and not isinstance(verification, str))):
            raise ValueError("VetEvidence returned unexpected source metadata.")
        aliases = {identifier.lower()}
        has_source_id = False
        for kind, pattern in (("pmid", r"[1-9][0-9]*"), ("pmcid", r"pmc[1-9][0-9]*"),
                              ("doi", r"10\.[0-9]{4,9}/\S+")):
            value = source.get(kind)
            if value is None:
                continue
            if not isinstance(value, str) or not re.fullmatch(pattern, value, re.I):
                raise ValueError("VetEvidence returned an invalid source identifier.")
            aliases.add(value.lower())
            has_source_id = True
        tier = TIERS.get(str(row.get("effective_tier")))
        # Older results can have a title but no identifier fields. A modern
        # response explicitly missing every identifier is an incomplete lookup.
        title = source.get("title")
        legacy_title = (not any(key in source for key in ("pmid", "pmcid", "doi"))
                        and isinstance(title, str) and title.strip())
        if (not error and row.get("eligible") is True and verification in ("verified", "preprint")
                and (not tier or not (has_source_id or legacy_title))):
            error = "VetEvidence returned an incomplete source or grade."
        # Keep the service's explanatory suffix in the display, not in the
        # species comparison against an alias with a structured label.
        species = re.sub(r"\. No target patient species was supplied\.$", "",
                         _species_detail(source, signals) or "")
        population = source.get("population") if isinstance(source.get("population"), str) else None
        applicability = _species(source, signals)
        if applicability == MIXED_INDEX:
            population = "undetermined"
        eligible = bool(not error and row.get("eligible") is True and tier and
                        verification in ("verified", "preprint") and source)
        reason = None
        if not eligible:
            reason = error or row.get("eligibility_reason")
            if not reason and verification in ("verified", "preprint") and row.get("eligible") is not True:
                reason = "VetEvidence has not confirmed eligibility for this source."
            reason = reason or f"No usable tier ({verification or 'unknown status'})"
        results.append({
            "identifier": identifier,
            "tier": tier if eligible else None,
            "clinical_use_tier": TIERS.get(str(row.get("clinical_use_tier"))) if eligible else None,
            "verification": verification,
            "eligible": eligible,
            "eligibility_reason": reason,
            "provisional": bool(row.get("provisional")),
            "assessment_basis": row.get("assessment_basis"),
            "population": population,
            "species_applicability": applicability,
            "_species_set": frozenset(s.strip().casefold() for s in species.split("+") if s.strip()),
            "title": source.get("title"),
            "error": error,
            "url": assessment_link(identifier),
            "_aliases": aliases,
        })
    if any(by_id.values()):
        raise ValueError("VetEvidence returned extra results for a submitted identifier.")
    for keys, members in _group_rows(results):
        _reconcile(keys, members)
    for row in results:
        row.pop("_aliases", None)
        row.pop("_species_set")
    return {"results": results, "notes": payload.get("notes", [])}


def check_references(identifiers):
    ids = validate(identifiers)
    return summarize(ids, assess(ids))


def report(assessment, output, errors):
    def spreadsheet_text(value):
        text = str(value or "—")
        if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
            return "'" + text
        return text

    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(("Identifier", "VECS tier", "Source verification", "Species applicability",
                     "Title", "Status", "VetEvidence", "Clinical-use tier", "Assessment basis", "Eligibility reason"))
    for row in assessment["results"]:
        status = row["error"] or ("No usable tier" if not row["eligible"] else
                                  "Provisional" if row["provisional"] else "Assessed")
        writer.writerow((row["identifier"], row["tier"] or "—", spreadsheet_text(row["verification"]),
                         spreadsheet_text(row["species_applicability"]), spreadsheet_text(row["title"]),
                         spreadsheet_text(status), row["url"], row["clinical_use_tier"] or "—",
                         spreadsheet_text(row["assessment_basis"]), spreadsheet_text(row["eligibility_reason"])))
    for note in assessment["notes"]:
        print(note, file=errors)
    return int(any(row["error"] for row in assessment["results"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identifiers", metavar="ID", nargs="*", help="PMID, PMCID or DOI (or pipe one per line)")
    args = parser.parse_args(argv)
    if args.identifiers:
        ids = args.identifiers
    else:
        if sys.stdin.isatty():
            parser.error("supply identifiers as arguments or pipe a list on standard input")
        ids = [line.strip() for line in sys.stdin if line.strip()]
    try:
        ids = validate(ids)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        return report(summarize(ids, assess(ids)), sys.stdout, sys.stderr)
    except HTTPError as exc:
        retry = exc.headers.get("Retry-After")
        hint = f" Retry after {retry} seconds." if retry and retry.isdecimal() else ""
        print(f"VetEvidence returned HTTP {exc.code}.{hint}", file=sys.stderr)
    except (OSError, ValueError, HTTPException):
        print("Could not check this list with VetEvidence. Please retry later.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
