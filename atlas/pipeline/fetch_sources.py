#!/usr/bin/env python3
"""fetch_sources.py — Reproducible public data harvester for the Animal Disease Atlas.

Strictly public-allowlist upstream sources ONLY (no copyrighted textbooks, no Papich,
no private operational snapshots, no contract-gated raw VeNom/SNOMED files).

Design principles (anti-silent-truncation):
  - Every upstream source is declared in SOURCES with explicit license and cadence.
  - Every fetched file is SHA-256 hashed and recorded in atlas/manifest.json.
  - Any source that fails or is unavailable is explicitly logged in manifest.json
    under `sources[*].status = "unavailable"` — never silently omitted.

Usage:
  python3 atlas/pipeline/fetch_sources.py            # fetch missing sources
  python3 atlas/pipeline/fetch_sources.py --force    # re-fetch all sources
  python3 atlas/pipeline/fetch_sources.py --only ema # substring filter
  python3 atlas/pipeline/fetch_sources.py --verify   # verify cached hashes vs manifest
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE_DIR = REPO_ROOT / ".atlas_cache"
MANIFEST_PATH = REPO_ROOT / "atlas" / "manifest.json"

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36 "
    "AnimalMeridianAtlas/1.0 (+https://github.com/OpenVet-Projects/animal-meridian)"
)

GREENBOOK_BODY = {
    "basicSearchTerm": None, "applicationNumber": None, "sponsorName": None,
    "activeIngredientName": None, "applicationStatusCode": None,
    "applicationStatusValue": None, "indication": None, "proprietaryName": None,
    "doseFormName": None, "routeName": None, "speciesName": None,
    "isExact": False, "sortField": "applicationNumber",
    "sortDirection": "false", "pageSize": "100", "pageNumber": 1,
}

SOURCES = [
    # --- Ontology ---
    {
        "id": "mondo-obo",
        "name": "MONDO Disease Ontology (OBO)",
        "jurisdiction": "Global",
        "domain": "disease_ontology",
        "kind": "github_release_asset",
        "repo": "monarch-initiative/mondo",
        "asset": "mondo.obo",
        "path": "mondo/mondo.obo",
        "license": "CC BY 4.0",
        "cadence": "monthly",
        "url": "https://github.com/monarch-initiative/mondo/releases/latest/download/mondo.obo",
        "note": "Includes MONDO:0005583 nonhuman animal disease hierarchy, OMIA/VeNom xrefs, and human comparative links.",
    },
    # --- US Regulatory ---
    {
        "id": "fda-greenbook",
        "name": "FDA CVM Green Book (Animal Drugs @ FDA)",
        "jurisdiction": "US",
        "domain": "regulatory_drugs",
        "kind": "post_json",
        "url": "https://animaldrugsatfda.fda.gov/adafda/app/search/public/basicSearchForExcelPdf",
        "body": GREENBOOK_BODY,
        "path": "us/fda_greenbook.json",
        "license": "CC0 1.0 (US Government)",
        "cadence": "monthly",
        "optional_on_5xx": True,
        "note": "All FDA NADA/ANADA/CNADA/EUA animal drug applications. Falls back gracefully if FDA WebLogic returns 5xx.",
    },
    {
        "id": "fda-mums-index",
        "name": "FDA MUMS Index of Legally Marketed Unapproved Minor-Species Drugs",
        "jurisdiction": "US",
        "domain": "regulatory_mums",
        "kind": "get",
        "url": "https://www.fda.gov/animal-veterinary/minor-useminor-species/index-legally-marketed-unapproved-new-animal-drugs-minor-species",
        "path": "us/fda_mums_index.html",
        "license": "CC0 1.0 (US Government)",
        "cadence": "rolling",
        "note": "Separate US legal category for minor-species animal drugs not in Green Book.",
    },
    {
        "id": "fda-mums-designations",
        "name": "FDA MUMS Designations List",
        "jurisdiction": "US",
        "domain": "regulatory_mums",
        "kind": "get",
        "url": "https://www.fda.gov/animal-veterinary/minor-useminor-species/designations-list",
        "path": "us/fda_mums_designations.html",
        "license": "CC0 1.0 (US Government)",
        "cadence": "rolling",
        "note": "Veterinary equivalent of FDA Orphan Drug Designations for minor uses and minor species.",
    },
    {
        "id": "usda-cvb-biologics",
        "name": "USDA APHIS CVB Licensed Veterinary Biologics",
        "jurisdiction": "US",
        "domain": "regulatory_biologics",
        "kind": "get",
        "url": "https://direct.aphis.usda.gov/sites/default/files/product-summaries-list.csv",
        "path": "us/usda_cvb_product_summaries.csv",
        "license": "CC0 1.0 (US Government)",
        "cadence": "weekly",
        "note": "Must use direct.aphis.usda.gov (www host times out). Covers USDA-licensed animal vaccines & biologics.",
    },
    {
        "id": "fda-orangebook",
        "name": "FDA Orange Book (Human Drug Reference for Extralabel & Comparative)",
        "jurisdiction": "US",
        "domain": "comparative_human",
        "kind": "get",
        "url": "https://www.fda.gov/media/76860/download?attachment",
        "path": "us/fda_orangebook.zip",
        "zip_check": True,
        "license": "CC0 1.0 (US Government)",
        "cadence": "monthly",
        "note": "Used to cross-check AMDUCA extralabel availability and human-animal comparative therapies.",
    },
    {
        "id": "ecfr-21-530",
        "name": "FDA 21 CFR Part 530 (AMDUCA Extralabel Drug Use & Food-Animal Prohibitions)",
        "jurisdiction": "US",
        "domain": "regulatory_rules",
        "kind": "ecfr",
        "url": "https://www.ecfr.gov/api/versioner/v1/full/{date}/title-21.xml?part=530",
        "path": "us/ecfr_title21_part530.xml",
        "license": "CC0 1.0 (US Government)",
        "cadence": "as_amended",
        "note": "Authoritative federal list of drugs prohibited from extralabel use in food-producing animals (21 CFR 530.41).",
    },
    {
        "id": "openfda-vet-species",
        "name": "openFDA Animal & Veterinary Adverse Event Species Counts",
        "jurisdiction": "US",
        "domain": "pharmacovigilance",
        "kind": "get",
        "url": "https://api.fda.gov/animalandveterinary/event.json?count=animal.species&limit=100",
        "path": "us/openfda_vet_species.json",
        "license": "CC0 1.0 (US Government)",
        "cadence": "quarterly",
        "note": "Aggregate species reporting counts across >1.3M FDA CVM adverse event reports.",
    },
    {
        "id": "openfda-vet-ingredients",
        "name": "openFDA Animal & Veterinary Top Reported Active Ingredients",
        "jurisdiction": "US",
        "domain": "pharmacovigilance",
        "kind": "get",
        "url": "https://api.fda.gov/animalandveterinary/event.json?count=drug.active_ingredients.name.exact&limit=500",
        "path": "us/openfda_vet_ingredients.json",
        "license": "CC0 1.0 (US Government)",
        "cadence": "quarterly",
        "note": "Aggregate unadjusted reporting counts by active ingredient for pharmacovigilance context.",
    },
    {
        "id": "dailymed-animal-spl-list",
        "name": "NLM DailyMed Animal Drug SPL Catalog (API Pagination)",
        "jurisdiction": "US",
        "domain": "regulatory_labels",
        "kind": "dailymed_animal_api",
        "url": "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json",
        "path": "us/dailymed_animal_spls.json",
        "license": "CC0 1.0 (US Government / NLM)",
        "cadence": "daily",
        "note": "Structured metadata for FDA-labeled veterinary products via NLM DailyMed.",
    },
    {
        "id": "dailymed-animal-rx-details",
        "name": "NLM DailyMed Animal Prescription & VFD SPL Structured Details (NADA/ANADA, UNII, Indications)",
        "jurisdiction": "US",
        "domain": "regulatory_labels",
        "kind": "dailymed_spl_details",
        "url": "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{setid}.xml",
        "path": "us/dailymed_animal_rx_details.json",
        "license": "CC0 1.0 (US Government / NLM)",
        "cadence": "weekly",
        "note": "Extracts FDA NADA/ANADA approval numbers, GSRS UNII active moieties, and LOINC 34067-9 Indications for Use from every Animal Prescription & VFD SPL XML.",
    },
    # --- EU Regulatory ---
    {
        "id": "ema-medicines-json",
        "name": "EMA Centrally Authorised Medicines Report (Veterinary & Human Comparative)",
        "jurisdiction": "EU",
        "domain": "regulatory_drugs",
        "kind": "get",
        "url": "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json",
        "path": "eu/ema_medicines.json",
        "license": "EMA Public Regulatory Data (attribution required)",
        "cadence": "monthly",
        "note": "All EU centrally authorised veterinary medicines (species, ATCvet, active substance, therapeutic indication, status) plus human comparative records.",
    },
    # --- UK Regulatory ---
    {
        "id": "uk-vmd-pid-xml",
        "name": "UK VMD Product Information Database Snapshot (XML)",
        "jurisdiction": "UK",
        "domain": "regulatory_drugs",
        "kind": "get",
        "url": "https://www.vmd.defra.gov.uk/ProductInformationDatabase/downloads/VMD_ProductInformationDatabase.xml",
        "path": "uk/vmd_pid.xml",
        "license": "Open Government Licence v3.0 (UK)",
        "cadence": "weekly",
        "note": "Complete UK GB & NI authorised and expired veterinary medicines with active substances, target species, therapeutic group, and SPC links.",
    },
]

# Explicitly declared sources indexed via structured reference/links or pending Phase 2+ automation
DECLARED_REFERENCE_SOURCES = [
    {
        "id": "wsava-eml",
        "name": "WSAVA List of Essential Medicines for Cats and Dogs",
        "jurisdiction": "Global",
        "domain": "essential_medicines",
        "license": "Structured factual membership + citation/link (JSAP 2020;61:E1-E24)",
        "url": "https://wsava.org/global-guidelines/essential-medicines-list/",
        "status": "structured_reference",
    },
    {
        "id": "who-woah-antimicrobials",
        "name": "WHO Medically Important Antimicrobials (HP-CIA/CIA) & WOAH VCIA",
        "jurisdiction": "Global",
        "domain": "stewardship",
        "license": "Public international stewardship classification",
        "url": "https://www.who.int/publications/i/item/9789240086334",
        "status": "structured_reference",
    },
    {
        "id": "woah-listed-diseases",
        "name": "WOAH Listed Terrestrial & Aquatic Animal Diseases",
        "jurisdiction": "Global",
        "domain": "world_zoonoses",
        "license": "Public WOAH reference list (attribution required)",
        "url": "https://www.woah.org/en/what-we-do/animal-health-and-welfare/animal-diseases/",
        "status": "structured_reference",
    },
    {
        "id": "omia-crossrefs",
        "name": "OMIA (Online Mendelian Inheritance in Animals) via MONDO Cross-References",
        "jurisdiction": "Global",
        "domain": "inherited_disorders",
        "license": "CC BY 4.0 xrefs in MONDO + outbound omia.org deep links",
        "url": "https://omia.org/",
        "status": "integrated_via_mondo",
    },
    {
        "id": "vet-consensus-guidelines",
        "name": "Specialty Veterinary Consensus Guidelines (ACVIM, IRIS, ISFM, AAHA, ICADA, AHS, LeishVet, AABP)",
        "jurisdiction": "Global",
        "domain": "clinical_support_review",
        "license": "Structured citations + PubMed / VetEvidence deep links",
        "url": "https://vetevidence.com/",
        "status": "structured_reference",
    },
]


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def http_fetch(url: str, body: dict | None = None, timeout: int = 90, gzip_ok: bool = False) -> bytes:
    headers = {"User-Agent": UA}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
        headers["Accept"] = "application/json"
    if gzip_ok:
        headers["Accept-Encoding"] = "gzip"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
            raw = gzip.decompress(raw)
        return raw


def fetch_ecfr(url_template: str) -> tuple[bytes, str]:
    today = datetime.date.today()
    for back in range(1, 21):
        d = (today - datetime.timedelta(days=back)).isoformat()
        url = url_template.format(date=d)
        try:
            raw = http_fetch(url, timeout=60, gzip_ok=True)
            if len(raw) > 5000 and b"530" in raw:
                return raw, d
        except Exception:
            continue
    raise RuntimeError("No settled eCFR Title 21 Part 530 XML found in 20-day walk-back")


def fetch_dailymed_animal_spls() -> bytes:
    """Fetch veterinary/animal drug SPL metadata via DailyMed API v2.

    Uses NLM DailyMed SPL search for veterinary label document types
    (Animal Prescription, Animal OTC, Veterinary Feed Directive, Animal Biologic).
    """
    # DailyMed SPL search endpoint supports label_type or drug name queries;
    # query animal drug labels via openFDA/DailyMed animal SPL endpoint.
    # NLM publishes the canonical list of animal SPL ZIPs/setids in dm_spl_release_animal_metadata
    # or via paginated v2/spls with doctype codes for animal drugs:
    # 50578-4 (ANIMAL PRESCRIPTION DRUG), 50577-6 (ANIMAL OTC DRUG),
    # 53409-9 (VETERINARY FEED DIRECTIVE), 69968-6 (LICENSED MINIMALLY MANIPULATED ANIMAL).
    doctypes = [
        ("50578-4", "Animal Prescription"),
        ("50577-6", "Animal OTC"),
        ("53409-9", "Veterinary Feed Directive"),
    ]
    records = {}
    for code, label_type in doctypes:
        page = 1
        while page <= 25:
            url = f"https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json?doctype={code}&pagesize=100&page={page}"
            try:
                payload = json.loads(http_fetch(url, timeout=30))
            except Exception:
                break
            rows = payload.get("data") or []
            if not rows:
                break
            for row in rows:
                sid = row.get("setid")
                if sid and sid not in records:
                    records[sid] = {
                        "setid": sid,
                        "title": row.get("title", ""),
                        "published_date": row.get("published_date", ""),
                        "spl_version": row.get("spl_version"),
                        "label_type": label_type,
                        "doctype": code,
                    }
            meta = payload.get("metadata") or {}
            total_pages = int(meta.get("total_pages") or 1)
            if page >= total_pages:
                break
            page += 1
    return json.dumps(
        {
            "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "count": len(records),
            "records": list(records.values()),
        },
        indent=2,
    ).encode("utf-8")


def fetch_dailymed_spl_details() -> bytes:
    """Concurrently fetch XML details for Animal Prescription & VFD SPLs to extract
    FDA approval numbers (NADA/ANADA), GSRS UNII moieties, and Indications for Use."""
    list_path = CACHE_DIR / "us" / "dailymed_animal_spls.json"
    if not list_path.exists():
        raise RuntimeError("dailymed_animal_spls.json missing — run dailymed-animal-spl-list first")
    rows = json.loads(list_path.read_text(encoding="utf-8")).get("records", [])
    targets = [r for r in rows if r.get("label_type") in {"Animal Prescription", "Veterinary Feed Directive"}]
    ns = {"hl7": "urn:hl7-org:v3"}

    def parse_one(row: dict) -> dict | None:
        sid = row["setid"]
        url = f"https://dailymed.nlm.nih.gov/dailymed/services/v2/spls/{sid}.xml"
        try:
            raw = http_fetch(url, timeout=25)
            root = ET.fromstring(raw)
        except Exception:
            return None
        approvals = sorted({
            el.attrib.get("extension", "").strip()
            for el in root.findall(".//hl7:approval/hl7:id", ns)
            if el.attrib.get("extension")
        })
        moieties = []
        seen_m = set()
        for m in root.findall(".//hl7:activeMoiety/hl7:activeMoiety", ns):
            ce = m.find("hl7:code", ns)
            ne = m.find("hl7:name", ns)
            unii = ce.attrib.get("code", "").strip() if ce is not None else ""
            name = (ne.text or "").strip() if ne is not None else ""
            if name and (unii, name.lower()) not in seen_m:
                seen_m.add((unii, name.lower()))
                moieties.append({"unii": unii, "name": name})
        # Extract Indications section (LOINC 34067-9 or 50745-9 or heading match)
        ind_text = ""
        for sec in root.findall(".//hl7:section", ns):
            c = sec.find("hl7:code", ns)
            title_el = sec.find("hl7:title", ns)
            title_txt = (title_el.text or "").lower() if title_el is not None else ""
            if (c is not None and c.attrib.get("code") in {"34067-9", "50745-9"}) or "indication" in title_txt:
                txt = re.sub(r"\s+", " ", " ".join(sec.itertext())).strip()
                if len(txt) > 15:
                    ind_text = txt[:500]
                    break
        # Fallback: check title or description for species/indication snippet
        if not ind_text:
            for sec in root.findall(".//hl7:section", ns):
                c = sec.find("hl7:code", ns)
                if c is not None and c.attrib.get("code") == "34089-3":
                    ind_text = re.sub(r"\s+", " ", " ".join(sec.itertext())).strip()[:360]
                    break
        return {
            "setid": sid,
            "title": row.get("title", ""),
            "label_type": row.get("label_type", ""),
            "published_date": row.get("published_date", ""),
            "approvals": approvals,
            "moieties": moieties[:6],
            "indication": ind_text,
        }

    print(f"  Extracting structured XML from {len(targets):,} DailyMed Animal Rx & VFD SPLs (16 threads)...", flush=True)
    details = []
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        for i, res in enumerate(pool.map(parse_one, targets), 1):
            if res is not None:
                details.append(res)
            else:
                failed += 1
            if i % 250 == 0 or i == len(targets):
                print(f"    progress: {i}/{len(targets)} ({len(details)} ok, {failed} failed)", flush=True)

    return json.dumps(
        {
            "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "requested": len(targets),
            "count": len(details),
            "failed": failed,
            "records": details,
        },
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def fetch_one(src: dict, force: bool) -> dict:
    out_path = CACHE_DIR / src["path"]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    if out_path.exists() and not force and out_path.stat().st_size > 0:
        return {
            "id": src["id"],
            "name": src["name"],
            "jurisdiction": src["jurisdiction"],
            "domain": src["domain"],
            "license": src["license"],
            "url": src["url"],
            "cache_path": src["path"],
            "bytes": out_path.stat().st_size,
            "sha256": sha256_file(out_path),
            "fetched_at": now,
            "status": "cached",
        }

    print(f"Fetching {src['id']} ({src['jurisdiction']})...", flush=True)
    try:
        kind = src["kind"]
        resolved_note = src.get("note", "")
        if kind == "post_json":
            raw = http_fetch(src["url"], body=src["body"], timeout=60)
            json.loads(raw)
        elif kind == "ecfr":
            raw, settled_date = fetch_ecfr(src["url"])
            resolved_note = f"{resolved_note} (settled eCFR date: {settled_date})"
        elif kind == "dailymed_animal_api":
            raw = fetch_dailymed_animal_spls()
        elif kind == "dailymed_spl_details":
            raw = fetch_dailymed_spl_details()
        elif kind == "github_release_asset":
            rel = json.loads(http_fetch(f"https://api.github.com/repos/{src['repo']}/releases/latest", timeout=30))
            tag = rel.get("tag_name", "latest")
            asset_url = next(
                (a["browser_download_url"] for a in rel.get("assets", []) if a["name"] == src["asset"]),
                src["url"],
            )
            raw = http_fetch(asset_url, timeout=180)
            resolved_note = f"{resolved_note} (release tag: {tag})"
        else:
            raw = http_fetch(src["url"], timeout=120)

        if src.get("zip_check"):
            tmp = out_path.with_suffix(".tmp")
            tmp.write_bytes(raw)
            with zipfile.ZipFile(tmp) as zf:
                bad = zf.testzip()
                if bad:
                    raise RuntimeError(f"Corrupt zip entry: {bad}")
            tmp.replace(out_path)
        else:
            out_path.write_bytes(raw)

        digest = sha256_file(out_path)
        print(f"  [OK] {src['id']}: {len(raw):,} bytes | sha256={digest[:12]}", flush=True)
        return {
            "id": src["id"],
            "name": src["name"],
            "jurisdiction": src["jurisdiction"],
            "domain": src["domain"],
            "license": src["license"],
            "url": src["url"],
            "cache_path": src["path"],
            "bytes": len(raw),
            "sha256": digest,
            "fetched_at": now,
            "status": "ok",
            "note": resolved_note,
        }
    except Exception as exc:
        print(f"  [WARN] {src['id']} unavailable: {exc}", flush=True)
        return {
            "id": src["id"],
            "name": src["name"],
            "jurisdiction": src["jurisdiction"],
            "domain": src["domain"],
            "license": src["license"],
            "url": src["url"],
            "cache_path": src["path"],
            "bytes": 0,
            "sha256": None,
            "fetched_at": now,
            "status": "unavailable",
            "error": str(exc),
            "note": src.get("note", ""),
        }


def verify_manifest() -> int:
    if not MANIFEST_PATH.exists():
        print("ERROR: atlas/manifest.json missing")
        return 1
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    errors = 0
    for entry in manifest.get("sources", []):
        if entry.get("status") not in {"ok", "cached"}:
            print(f"[INFO] {entry['id']}: status={entry.get('status')}")
            continue
        p = CACHE_DIR / entry["cache_path"]
        if not p.exists():
            print(f"[SKIP] {entry['id']}: local cache not present (OK in CI; raw cache is gitignored)")
            continue
        actual = sha256_file(p)
        if actual != entry["sha256"]:
            print(f"[FAIL] {entry['id']}: hash drift! expected={entry['sha256'][:12]} actual={actual[:12]}")
            errors += 1
        else:
            print(f"[OK]   {entry['id']}: sha256 verified ({entry['bytes']:,} bytes)")
    return 1 if errors else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch public upstream sources for Animal Disease Atlas.")
    parser.add_argument("--force", action="store_true", help="Re-download even if cached.")
    parser.add_argument("--only", help="Substring filter on source id.")
    parser.add_argument("--verify", action="store_true", help="Verify cached files against manifest.json.")
    args = parser.parse_args()

    if args.verify:
        return verify_manifest()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    existing = {}
    if MANIFEST_PATH.exists():
        for entry in json.loads(MANIFEST_PATH.read_text(encoding="utf-8")).get("sources", []):
            existing[entry["id"]] = entry

    results = []
    for src in SOURCES:
        if args.only and args.only.lower() not in src["id"].lower():
            if src["id"] in existing:
                results.append(existing[src["id"]])
            continue
        results.append(fetch_one(src, force=args.force))

    manifest = {
        "schema_version": "1.0.0",
        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "policy": "Strict public-allowlist sources only; zero copyrighted prose or private registry snapshots.",
        "sources": results,
        "reference_sources": DECLARED_REFERENCE_SOURCES,
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    ok_n = sum(1 for r in results if r["status"] in {"ok", "cached"})
    unavail = [r for r in results if r["status"] == "unavailable"]
    print(f"\nManifest written to {MANIFEST_PATH.relative_to(REPO_ROOT)}: {ok_n}/{len(results)} fetched.")
    if unavail:
        print("NOT OBTAINED IN THIS RUN (explicitly recorded in manifest.json):")
        for r in unavail:
            print(f"  - {r['id']}: {r.get('error')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
