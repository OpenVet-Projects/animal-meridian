# Animal Disease Atlas — Methodology & Scope

*An open, cross-species map of animal diseases, regulatory approvals, and clinical evidence gaps — by [OpenVet](https://openvet.ai) inside [Animal Meridian](../README.md).*

## Purpose

Human medicine has rich public treatment-gap maps built from MONDO, FDA, EMA, and WHO. Animal medicine has historically had no unified, cross-species equivalent — leaving researchers, veterinarians, foundations, and animal-health R&D teams without a single view of **what is approved, what relies on extralabel use, and what still has no established therapy** across species.

The **Animal Disease Atlas** joins open veterinary and comparative-medicine registries into a 3D evidence graph:

$$\text{Species} \times \text{Disease Concept} \longleftrightarrow \text{Therapeutic Entity}$$

## Public Data Universe (Zero Proprietary Prose)

Every record in the Animal Disease Atlas is derived exclusively from public government registries, permissive OBO Foundry ontologies, or structured factual citations with outbound links to the original authority:

- **Disease & Genetic Taxonomy:** MONDO Disease Ontology (`CC BY 4.0`, specifically the `MONDO:0005583` nonhuman animal disease hierarchy, OMIA/VeNom cross-references, and comparative human disease links), aligned to OpenVet's 23-species taxonomy and NCBI Taxonomy (`NCBITaxon`).
- **United States Regulatory Authorities:** FDA CVM Green Book (when available), NLM DailyMed Animal Drug SPL catalog, FDA MUMS Index & MUMS Designations (minor uses and minor species), USDA APHIS CVB Licensed Veterinary Biologics, FDA 21 CFR Part 530 (AMDUCA food-animal extralabel prohibitions), FDA Orange Book (human reference for extralabel & comparative overlap), and openFDA Animal & Veterinary pharmacovigilance aggregate counts.
- **European Union Regulatory Authority:** European Medicines Agency (EMA) Centrally Authorised Veterinary Medicines dataset (including target species, ATCvet codes, active substances, therapeutic indications, status, and human comparative catalogue).
- **United Kingdom Regulatory Authority:** UK Veterinary Medicines Directorate (VMD) Product Information Database XML snapshot (`Open Government Licence v3.0`, covering GB and NI authorised & expired products, active substances, target species, therapeutic groups, and SPC links).
- **Global Reference Overlays:** Structured factual membership & outbound links for the WSAVA List of Essential Medicines for Cats and Dogs, WHO/WOAH Critically Important Antimicrobials (HP-CIA / CIA), WOAH Listed Terrestrial & Aquatic Diseases & Zoonoses, and specialty veterinary consensus guidelines (ACVIM, IRIS, ISFM, AAHA, ICADA, AHS, LeishVet, AABP) linked to PubMed and [VetEvidence](https://vetevidence.com/).

Every automated fetch is recorded with its URL, byte count, retrieval timestamp, license, and SHA-256 hash in [manifest.json](manifest.json). Any upstream source that is temporarily unavailable during a build is explicitly recorded as `unavailable` in the manifest — never silently omitted.

## Separating Regulatory Approval from Clinical Evidence

In veterinary medicine, **absence of a species-specific regulatory approval is not proof that no treatment exists**. Extralabel drug use (ELDU / AMDUCA in the US; the Cascade in the UK/EU) is routine clinical practice, especially in cats, horses, and minor/exotic species.

Accordingly, the Atlas tracks **approval evidence** and **reviewed clinical support** separately across five evidence tiers:

1. **Species-Approved Label:** Active regulatory authorization for the species/indication in at least one tracked jurisdiction (US, EU, UK).
2. **MUMS / Conditional / Indexed:** FDA MUMS Index, FDA MUMS Designation, Conditional Approval (CNADA), or EU Exceptional/Limited Market authorization.
3. **Guideline / Essential Medicine Support:** Listed on WSAVA Essential Medicines or cited in specialty consensus guidelines (often extralabel).
4. **Literature / Pharmacovigilance Signal Only:** Indexed in open literature or pharmacovigilance without regulatory approval or consensus guideline linkage.
5. **Unlinked Treatment Gap:** No linked regulatory authorization or reviewed clinical guideline in the current public snapshot (*"What's left to solve"*).

## Clinical Safety & Non-Prescribing Boundary

Consistent with Animal Meridian's [clinical review policy](../docs/clinical-review-2026.md):

- **No dosing or prescribing regimens:** This Atlas intentionally excludes dosage instructions (`mg/kg`), fluid therapy math, compounding recipes, and food-animal withdrawal interval calculations.
- **No clearance of drug safety:** Presence of a therapeutic in any regulatory list does not clear it for an individual patient or another species. Always verify current labeling and consult a licensed veterinarian.
- **Automated CI enforcement:** `atlas/pipeline/validate_atlas.py` validates every build for schema compliance, provenance integrity, and absence of dosing or private-registry content.
