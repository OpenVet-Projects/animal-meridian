---
name: animal-disease-atlas
description: Query the Animal Disease Atlas for cross-species veterinary disease concepts (MONDO), US/EU/UK regulatory approvals, MUMS designations, WSAVA essential medicines, and treatment gaps.
species:
  - dog
  - cat
  - horse
  - cattle
  - pig
  - sheep
  - goat
  - poultry
  - rabbit
  - fish
  - bee
  - exotic
evidence_tier: peer-reviewed
sources:
  - MONDO Disease Ontology (CC BY 4.0)
  - FDA CVM / NLM DailyMed Animal Drug Labels & MUMS Lists
  - USDA APHIS CVB Licensed Veterinary Biologics
  - European Medicines Agency (EMA) Veterinary Medicines Report
  - UK Veterinary Medicines Directorate (VMD) Product Information Database
  - WSAVA List of Essential Medicines for Cats and Dogs
  - WOAH Listed Terrestrial & Aquatic Animal Diseases
---

# Animal Disease Atlas

## Overview

The Animal Disease Atlas (`atlas/`) is an open, cross-species treatment-gap and regulatory-evidence map covering 23 canonical animal species (companion, equine, livestock, backyard, exotics, aquatic, pollinators, and wildlife). It joins MONDO nonhuman animal disease concepts and comparative clinical diseases with US (FDA CVM / DailyMed / MUMS / USDA CVB / 21 CFR §530 / openFDA), EU (EMA), and UK (VMD) regulatory registries alongside structured references to WSAVA Essential Medicines, WHO/WOAH antimicrobial stewardship classes, WOAH-listed diseases, and specialty consensus guidelines.

## When to Use

- User asks which veterinary drugs or vaccines are approved across US, EU, and UK authorities for a specific species or condition
- User wants to identify treatment gaps ("what's left to solve"), MUMS minor-species opportunities, or transatlantic approval asymmetries
- User needs to verify whether a drug is on the WSAVA Essential Medicines List, carries a WHO/WOAH HP-CIA stewardship classification, or is restricted under US 21 CFR §530 in food-producing animals
- User wants comparative/One Health links between spontaneous animal diseases (MONDO/OMIA) and human MONDO counterparts
- Keywords: disease atlas, treatment gaps, veterinary approvals, FDA Green Book, DailyMed animal, EMA veterinary, UK VMD, USDA CVB, MUMS, WSAVA essential medicines, MONDO, OMIA, WOAH, 21 CFR 530

## Workflow

1. Identify the target species (using canonical OpenVet / NCBI Taxonomy keys such as `Canine`, `Feline`, `Equine`, `Bovine`, `Porcine`, `Poultry`, `Fish`, `Bee`) and jurisdiction scope (`US`, `EU`, `UK`, or all).
2. Query the compiled Atlas locally via `python3 scripts/query_atlas.py` or inspect the interactive explorer at `atlas/index.html` (`https://openvet-projects.github.io/animal-meridian/atlas/`).
3. Distinguish **regulatory approval status** (`approval_linked`, `mums_or_conditional`, `no_approval_link`) from **clinical support review** (`guideline_reviewed` vs `not_assessed`). Missing regulatory approval does not mean no treatment exists—extralabel therapy (AMDUCA / Cascade) is routine in veterinary practice.
4. Check species-specific flags before drawing conclusions:
   - Food-producing species: check for `21 CFR §530` extralabel prohibitions and antimicrobial stewardship (`HP-CIA`, `CIA`, `HIA`).
   - Companion species: check WSAVA Essential Medicine status (`Core` vs `Complementary`) and US vs EU/UK approval differences.
5. Follow outbound links back to primary regulatory labels (DailyMed SPL, EMA EPAR, UK VMD SPC, USDA APHIS) and verify clinical literature via [VetEvidence](https://vetevidence.com/).

## CLI Reference

```sh
python3 scripts/query_atlas.py --summary
python3 scripts/query_atlas.py --species Canine --gaps --limit 20
python3 scripts/query_atlas.py --disease "osteoarthritis"
python3 scripts/query_atlas.py --drug "pimobendan"
python3 scripts/query_atlas.py --essential --species Feline
```

## Limitations

- **Evidence map only — not a prescribing guide.** The Animal Disease Atlas intentionally omits dosage regimens (`mg/kg`), compounding formulas, fluid calculations, and food-animal withdrawal interval estimates.
- Regulatory coverage reflects the dated snapshot recorded in `atlas/manifest.json`. Always verify current product labeling (SPC / SPL) and national regulations before clinical use.
- openFDA adverse-event counts represent unadjusted reporting volume, not incidence rates or comparative drug safety.
- Clinical decisions require a licensed veterinarian's assessment of the individual patient.
