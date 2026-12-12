---
name: evidence-grading
description: Grade the quality and strength of veterinary evidence using a veterinary-specific evidence hierarchy. Textbooks carry more weight in veterinary medicine than in human medicine. Use when evaluating the reliability of clinical information.
---

# Veterinary Evidence Grading

## Overview

Evaluate and grade the quality of evidence supporting veterinary clinical recommendations. The evidence hierarchy in veterinary medicine differs from human medicine in important ways. Due to the relative scarcity of large-scale RCTs, board-certified specialist textbooks carry significantly more clinical weight in veterinary practice than their equivalents do in human medicine.

## When to Use

- User asks how strong the evidence is for a treatment or recommendation
- User asks whether a clinical claim is well-supported
- User wants to compare the evidence behind different treatment options
- When synthesizing information from multiple sources of varying quality
- Keywords: evidence, evidence-based, strength, quality, level of evidence, recommendation grade, how strong, how reliable

## Assess an individual source with VetEvidence

For a paper, guideline, or label with an identifier, submit the PMID, PMCID, or DOI to [VetEvidence](https://vetevidence.com/#batch). In a tool-enabled session, call `check_veterinary_references` with the identifiers. For each source, record its identifier, returned VECS tier, verification status, and species applicability. Identify the patient's species separately. When the service cannot assess a source, record the reason and leave its VECS tier blank. Never infer a VECS tier from this skill's hierarchy.

## Veterinary Evidence Hierarchy for Recommendations

### Level I: Strongest Evidence
- Systematic reviews and meta-analyses of veterinary RCTs
- Large multi-center RCTs in the target species
- ACVIM/AAHA/RECOVER consensus statements based on systematic evidence review

### Level II: Strong Evidence
- Single-center RCTs in the target species
- Well-designed prospective cohort studies with adequate sample sizes
- Board-certified specialist textbooks (Ettinger's, Plumb's, Nelson & Couto, Fossum's, Tilley's)

### Level III: Moderate Evidence
- Retrospective case series (n>20)
- Cross-sectional studies
- Case-control studies
- Evidence extrapolated from closely related species

### Level IV: Weak Evidence
- Small case series (n<20)
- Single case reports
- Extrapolation from human medicine without species-specific validation
- Expert opinion without systematic evidence review

### Level V: Lowest Evidence
- In vitro studies only
- Anecdotal reports
- Manufacturer-sponsored data without independent validation
- Social media or forum consensus

## Important: Why Textbooks Rank Higher in Veterinary Medicine

In human medicine, clinical guidelines based on systematic reviews supersede textbooks. In veterinary medicine, textbooks authored by board-certified specialists remain the most comprehensive, curated synthesis of clinical knowledge for many conditions. This is because:

1. Veterinary RCTs are scarce for many conditions.
2. Textbook authors are typically the leading specialists who synthesize decades of clinical experience alongside available evidence.
3. Textbooks are updated on regular cycles and reviewed by peers.
4. For many clinical questions, a specialist textbook chapter is the best available evidence.

This does NOT mean textbooks are infallible. When high-quality RCTs or systematic reviews exist, they should take precedence.

## Workflow

1. State the clinical claim and the target species and population.
2. Record supporting evidence, opposing results and unresolved evidence gaps. Keep a source with an unverified or excluded status out of the supporting evidence. Explain any exclusion.
3. Group reports by study population. Compare trial identifiers, recruitment sites, dates and authors. Follow-up papers from the same cohort count as one population when assessing independent replication. Flag uncertain overlap.
4. Explain how species, design, recency and limitations affect applicability. Include the publication year and account for later corrections or superseding evidence.
5. Assign a local level only where the evidence and the hierarchy support it. For a series of exactly 20 cases, the size categories above leave the boundary undefined. If the decision depends on that boundary, leave the level unassigned and request methodological review.
6. Report any unresolved conflict alongside the conclusion. A source tier alone cannot determine the recommendation.

## Output Format

Repeat the source fields for every relevant publication, including conflicting reports.

```
Claim and target species — [claim, species, population]
Source — [citation, identifier and year]
Verification — [status, VECS tier if available, or reason withheld]
Study population — [species, cohort, related publications and overlap]
Result — [supports, opposes or inconclusive, with limitations]
Evidence gaps — [missing data, disagreement and uncertainty]
Local recommendation evidence level — [I–V or unassigned, with rationale]
Conclusion — [what the evidence supports and what remains unresolved]
```

## Limitations

- Evidence grading is a framework for comparing relative evidence quality, not an absolute measure of truth.
- Absence of evidence is not evidence of absence. Many effective veterinary treatments lack formal RCT validation.
- Clinical experience and local practice patterns legitimately influence treatment decisions alongside formal evidence.
