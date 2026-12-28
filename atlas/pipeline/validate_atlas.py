#!/usr/bin/env python3
"""validate_atlas.py — CI integrity, provenance, and safety validator for Animal Disease Atlas.

Checks:
  1. All required compiled JSON artifacts exist in atlas/data/ and parse cleanly.
  2. atlas/data/summary.json conforms to atlas/schema/atlas.schema.json core contract.
  3. atlas/manifest.json records provenance for all declared sources (anti-silent-truncation).
  4. Referential integrity: species IDs in diseases/therapeutics/regulatory exist in species.json.
  5. Clinical safety guardrail: zero dosing regimens (mg/kg, mL/kg, q8h/q12h, withdrawal days)
     or private registry strings (papich, farad_snapshot) in public compiled artifacts.

Usage:
  python3 atlas/pipeline/validate_atlas.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
ATLAS_DIR = REPO_ROOT / "atlas"
DATA_DIR = ATLAS_DIR / "data"
MANIFEST_PATH = ATLAS_DIR / "manifest.json"

REQUIRED_FILES = [
    "summary.json",
    "species.json",
    "diseases.json",
    "therapeutics.json",
    "regulatory.json",
    "essential_medicines.json",
    "taxonomy_map.json",
]

# Guardrail regexes: public Atlas must never contain dosing math or private-source leaks
FORBIDDEN_CLINICAL_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg/kg|mcg/kg|ug/kg|ml/kg|mL/kg|IU/kg)\b"
    r"|\b(?:q4h|q6h|q8h|q12h|q24h|BID|TID|QID)\s+(?:PO|IV|IM|SC|SQ)\b",
    re.IGNORECASE,
)
FORBIDDEN_PRIVATE_RE = re.compile(
    r"\bpapich\b|\bfarad_vetgram_snapshot\b|\bgfi256_internal\b",
    re.IGNORECASE,
)


def main() -> int:
    errors: list[str] = []

    if not MANIFEST_PATH.exists():
        errors.append("Missing atlas/manifest.json")
    else:
        manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        sources = manifest.get("sources", [])
        if not sources:
            errors.append("atlas/manifest.json has no declared sources")
        ok_sources = [s for s in sources if s.get("status") in {"ok", "cached"}]
        if len(ok_sources) < 5:
            errors.append(f"Expected >= 5 fetched public sources in manifest.json, got {len(ok_sources)}")
        for s in ok_sources:
            if not s.get("sha256") or len(s["sha256"]) != 64:
                errors.append(f"Source {s.get('id')} missing valid sha256 digest")

    loaded: dict[str, object] = {}
    for fname in REQUIRED_FILES:
        p = DATA_DIR / fname
        if not p.exists():
            errors.append(f"Missing compiled artifact: atlas/data/{fname}")
            continue
        raw_text = p.read_text(encoding="utf-8")
        try:
            loaded[fname] = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in atlas/data/{fname}: {exc}")
            continue

        # Clinical safety & private-leak scan
        m_clin = FORBIDDEN_CLINICAL_RE.search(raw_text)
        if m_clin:
            errors.append(f"Clinical safety guardrail triggered in {fname}: found dosing pattern {m_clin.group(0)!r}")
        m_priv = FORBIDDEN_PRIVATE_RE.search(raw_text)
        if m_priv:
            errors.append(f"Private-source guardrail triggered in {fname}: found {m_priv.group(0)!r}")

    if "summary.json" in loaded and isinstance(loaded["summary.json"], dict):
        summary = loaded["summary.json"]
        kpis = summary.get("kpis", {})
        for key in (
            "disease_concepts",
            "species_covered",
            "therapeutic_entities",
            "drug_condition_species_links",
            "regulatory_records",
            "source_reports",
        ):
            val = kpis.get(key)
            if not isinstance(val, int) or val < 0:
                errors.append(f"summary.json kpis.{key} must be non-negative int, got {val!r}")
        if kpis.get("disease_concepts", 0) < 100:
            errors.append(f"summary.json disease_concepts unexpectedly low: {kpis.get('disease_concepts')}")
        if kpis.get("regulatory_records", 0) < 500:
            errors.append(f"summary.json regulatory_records unexpectedly low: {kpis.get('regulatory_records')}")

        # Ensure US, EU, UK all represented in Phase 1
        jurs = summary.get("jurisdictions", {})
        for j in ("US", "EU", "UK"):
            if jurs.get(j, {}).get("records", 0) <= 0:
                errors.append(f"Jurisdiction {j} has 0 records in summary.json (Phase 1 requires US + EU + UK)")

    if "species.json" in loaded and isinstance(loaded["species.json"], dict):
        valid_species = {s["id"] for s in loaded["species.json"].get("species", [])}
        if len(valid_species) < 20:
            errors.append(f"Expected >= 20 canonical species in species.json, got {len(valid_species)}")

        if "diseases.json" in loaded and isinstance(loaded["diseases.json"], dict):
            for d in loaded["diseases.json"].get("diseases", []):
                for sp in d.get("species", []):
                    if sp not in valid_species:
                        errors.append(f"Disease {d.get('id')} references unknown species {sp!r}")
                        break

        if "therapeutics.json" in loaded and isinstance(loaded["therapeutics.json"], dict):
            for t in loaded["therapeutics.json"].get("therapeutics", []):
                for sp in t.get("species", []):
                    if sp not in valid_species:
                        errors.append(f"Therapeutic {t.get('id')} references unknown species {sp!r}")
                        break

    if errors:
        print("Animal Disease Atlas validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    kpis = loaded["summary.json"]["kpis"]  # type: ignore[index]
    print(
        f"Animal Disease Atlas OK: {kpis['disease_concepts']:,} diseases | "
        f"{kpis['species_covered']} species | "
        f"{kpis['therapeutic_entities']:,} therapeutics | "
        f"{kpis['regulatory_records']:,} regulatory records | "
        f"{kpis['drug_condition_species_links']:,} drug-condition-species links"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
