#!/usr/bin/env python3
"""query_atlas.py — Fast CLI query interface for the Animal Disease Atlas.

Reads compiled JSON shards in atlas/data/ (zero network, zero external dependencies).

Examples:
  python3 scripts/query_atlas.py --summary
  python3 scripts/query_atlas.py --species Canine --gaps --limit 15
  python3 scripts/query_atlas.py --disease osteoarthritis
  python3 scripts/query_atlas.py --drug meloxicam
  python3 scripts/query_atlas.py --essential --species Feline
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "atlas" / "data"


def load(name: str) -> dict:
    p = DATA_DIR / name
    if not p.exists():
        raise SystemExit(f"Missing {p}. Run: python3 atlas/pipeline/build_atlas.py")
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Query the Animal Disease Atlas (US/EU/UK + MONDO).")
    parser.add_argument("--summary", action="store_true", help="Print Atlas KPIs and treatment-gap summary.")
    parser.add_argument("--species", help="Filter by canonical species key (e.g., Canine, Feline, Equine, Bovine, Bee).")
    parser.add_argument("--disease", help="Search disease concepts by name, synonym, MONDO ID, or OMIA ID.")
    parser.add_argument("--drug", help="Search therapeutic entities by name, brand, UNII, or ATCvet.")
    parser.add_argument("--gaps", action="store_true", help="Show diseases with no linked regulatory approval.")
    parser.add_argument("--essential", action="store_true", help="List WSAVA Essential Medicines with US/EU/UK status.")
    parser.add_argument("--limit", type=int, default=15, help="Max rows to display (default 15).")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    args = parser.parse_args()

    if args.summary or not any((args.disease, args.drug, args.gaps, args.essential)):
        summary = load("summary.json")
        if args.json:
            print(json.dumps(summary["kpis"] | {"treatment_gaps": summary["treatment_gaps"], "jurisdictions": summary["jurisdictions"]}, indent=2))
            return 0
        k = summary["kpis"]
        g = summary["treatment_gaps"]
        print(f"Animal Disease Atlas v{summary['version']} (built {summary['built_at'][:10]})")
        print(f"  Disease concepts:             {k['disease_concepts']:,}")
        print(f"  Species covered:              {k['species_covered']}")
        print(f"  Therapeutic entities:         {k['therapeutic_entities']:,}")
        print(f"  Drug-condition-species links: {k['drug_condition_species_links']:,}")
        print(f"  Regulatory records (US/EU/UK):{k['regulatory_records']:,}")
        print(f"  Treatment gaps:               {g['approval_linked']:,} approval linked | {g['mums_or_conditional_only']:,} MUMS/cond | {g['no_approval_link']:,} unlinked")
        return 0

    sp_filter = args.species.lower() if args.species else None

    if args.disease or args.gaps:
        rows = load("diseases.json")["diseases"]
        if sp_filter:
            rows = [r for r in rows if any(s.lower() == sp_filter for s in r["species"])]
        if args.gaps:
            rows = [r for r in rows if r["approval_status"] == "no_approval_link"]
        if args.disease:
            q = args.disease.lower()
            rows = [r for r in rows if q in f"{r['name']} {r['id']} {' '.join(r.get('synonyms', []))} {' '.join(r.get('omia_ids', []))}".lower()]
        out = rows[: args.limit]
        if args.json:
            print(json.dumps(out, indent=2))
            return 0
        print(f"Matched {len(rows):,} diseases (showing {len(out)}):")
        for r in out:
            print(f"  [{r['id']}] {r['name']} | {r['approval_status']} | species={','.join(r['species'][:4])} | linked_drugs={r['therapeutic_count']}")
        return 0

    if args.drug:
        rows = load("therapeutics.json")["therapeutics"]
        if sp_filter:
            rows = [r for r in rows if any(s.lower() == sp_filter for s in r["species"])]
        q = args.drug.lower()
        rows = [r for r in rows if q in f"{r['name']} {r['id']} {r.get('unii') or ''} {' '.join(r.get('brands', []))} {' '.join(r.get('atcvet_codes', []))}".lower()]
        out = rows[: args.limit]
        if args.json:
            print(json.dumps(out, indent=2))
            return 0
        print(f"Matched {len(rows):,} therapeutics (showing {len(out)}):")
        for r in out:
            jurs = ",".join(r["active_jurisdictions"]) or "none-vet"
            extra = []
            if r.get("wsava_tier"):
                extra.append(f"WSAVA:{r['wsava_tier']}")
            if r.get("antimicrobial_class"):
                extra.append(r["antimicrobial_class"])
            if r.get("us_food_animal_prohibition"):
                extra.append("21CFR530")
            print(f"  [{r['id']}] {r['name']} ({r['modality']}) | auth={jurs} | products={r['active_record_count']} | {' '.join(extra)}")
        return 0

    if args.essential:
        rows = load("essential_medicines.json")["entries"]
        if sp_filter:
            rows = [r for r in rows if any(s.lower() == sp_filter for s in r["species"])]
        out = rows[: args.limit]
        if args.json:
            print(json.dumps(out, indent=2))
            return 0
        print(f"WSAVA Essential Medicines ({len(rows)} matched, showing {len(out)}):")
        for r in out:
            jurs = ",".join(r["active_jurisdictions"]) or "Extralabel/Human"
            print(f"  {r['name']:28s} | {r['tier']:13s} | {r['category']:28s} | auth={jurs}")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
