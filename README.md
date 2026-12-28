# Animal Meridian

*An open field guide to veterinary evidence*

by [OpenVet](https://openvet.ai)

![Field-guide illustration of a songbird, a sighthound, and a horse against a faint meridian grid](assets/animal-meridian.jpg)

Animal Meridian is a field guide for reading veterinary research across species. Start with a paper, examine which animals were studied, and follow the evidence back to its source.

**Pending veterinary review.** Fluid calculations, NSAID regimens, food-animal withdrawal estimates and safety clearance are withheld. The [checker](demo/safety-checker.html) retains exposure warnings. For suspected poisoning or another emergency, contact a veterinarian immediately. Replace older local copies of affected skills and the checker. See the [review status](docs/clinical-review-2026.md).

## Two papers, one population of dogs

A search about canine heart disease turns up two papers from the EPIC study. One reports time to heart failure or cardiac-related death. The other follows changes in heart size and clinical measurements in the same trial. Counting the papers is easy. Recognizing the shared population changes what you can conclude.

[Read the field note](field-notes/epic.md) · [Open the first paper in VetEvidence](https://vetevidence.com/?pmid=27678080)

## Check a reference list

Paste up to 15 PMIDs, PMCIDs, or DOIs into [VetEvidence’s reference-list checker](https://vetevidence.com/#batch). Each result describes one source and links evidence strength to the material the service could verify.

You can also check a journal club reading list from a checkout with Python 3:

```sh
python3 scripts/check_references.py 27678080 29214723
python3 scripts/check_references.py < references.txt > assessments.tsv
```

Use one public identifier per line. The checker also accepts direct PubMed, PMC and doi.org links. Remove tracking parameters, fragments and surrounding text. The checker validates the entire list locally before sending bare identifiers to VetEvidence.

The checker sends the list in one request so it can detect conflicts between linked citations. It allows up to six minutes of network inactivity for a list and two minutes for a single identifier.

The table includes each source’s VECS tier, verification status, species note and assessment link. A failed lookup stays in its original row. If any citation fails or receives no result, the command exits with status 1. A dash marks a missing value. The reference checker and Hermes require explicit eligibility before showing a tier. A failed lookup or conflicting identifier also withholds the grade for matching identifiers. When linked assessments disagree about the animal species, they keep the eligible study tier and withhold clinical applicability.

## Animal Disease Atlas

Explore [Animal Disease Atlas](https://openvet-projects.github.io/animal-meridian/atlas/) (*"What's left to solve in animal medicine?"*) — an open, cross-species map joining **MONDO** disease concepts with **US** (FDA CVM / DailyMed / MUMS / USDA CVB / 21 CFR §530 / openFDA), **EU** (EMA), and **UK** (VMD) regulatory registries, **WSAVA** essential medicines, **WOAH** listed diseases, and specialty consensus guidelines across 23 species.

Query locally from the CLI without network access:

```sh
python3 scripts/query_atlas.py --summary
python3 scripts/query_atlas.py --species Canine --gaps --limit 20
python3 scripts/query_atlas.py --drug pimobendan
```

See [atlas/METHODOLOGY.md](atlas/METHODOLOGY.md) and [atlas/manifest.json](atlas/manifest.json) for licensing, SHA-256 provenance, and non-prescribing safety boundaries.

## Explore a workflow

| I want to… | Start here |
| --- | --- |
| Map diseases, approvals, and treatment gaps across species | [Animal Disease Atlas](skills/databases/animal-disease-atlas/SKILL.md) · [Interactive Atlas](https://openvet-projects.github.io/animal-meridian/atlas/) |
| Find veterinary studies on a question | [Veterinary PubMed search](skills/literature/veterinary-pubmed-search/SKILL.md) |
| Judge how well sources support a clinical claim | [Evidence grading](skills/literature/evidence-grading/SKILL.md) |
| Examine evidence from another species | [Comparative medicine search](skills/literature/comparative-medicine-search/SKILL.md) |
| Explore animal adverse-event reports | [Python and TypeScript clients for openFDA](sdk/README.md) |
| Evaluate how an assistant handles a species-specific question | [Community review cases](evals/README.md) |

Browse the [skill folders](skills) or use the [machine-readable catalog](index.json) to find a workflow by category. Each skill is a Markdown file that can be read on its own.

## Agent integrations

The [Hermes adapter](integrations/hermes/README.md) lets a function-calling agent discover a workflow, load its text, and check citations with VetEvidence. The earlier VetClaw tool names remain available for existing callers.

For OpenClaw, copy the individual skill folders you want into your workspace. For example, from this checkout:

```sh
mkdir -p ~/.openclaw/workspace/skills
cp -R skills/literature/veterinary-pubmed-search ~/.openclaw/workspace/skills/
```

Start a new session to load the skill.

## Clinical review and contributions

The [clinical review record](docs/clinical-review-2026.md) distinguishes withdrawn guidance from historical notes and links sources for veterinary review. Clinical decisions require a licensed veterinarian’s assessment of the individual animal. Seek veterinary care directly for a suspected poisoning or other emergency.

Clinicians can [submit a correction or review case](CONTRIBUTING.md). Developers can use the [skill template](SKILL-TEMPLATE.md), validate the catalog with `python3 scripts/validate_skills.py`, and check generated files with `python3 scripts/generate_index.py --check`.

Animal Meridian was previously published as VetClaw. The project is available under the [MIT license](LICENSE). Citation details are in [CITATION.cff](CITATION.cff).
