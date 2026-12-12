---
name: veterinary-drug-lookup
description: Species-specific veterinary drug information, contraindications and warnings. NSAID regimens and food-animal withdrawal estimates are withheld pending veterinary review.
---

# Veterinary Drug Lookup

## Overview

Retrieve species-specific drug information for veterinary clinical use. Unlike human pharmacology, veterinary drug safety varies dramatically across species. This skill enforces mandatory species identification before returning any drug information and flags known lethal variance situations.

## When to Use

- User asks about a drug dose for an animal
- User asks whether a drug is safe for a specific species
- User asks about veterinary drug formulations or routes of administration
- User mentions a brand name or generic drug in a veterinary context
- User asks about off-label drug use in animals
- Keywords: drug, dose, dosage, medication, prescribe, administer, mg/kg, PO, IV, IM, SC

## Key Capabilities

- Species-specific dosing (canine, feline, equine, bovine, avian, exotic)
- Route of administration guidance (PO, IV, IM, SC, topical, ophthalmic)
- Frequency and duration recommendations
- Contraindication identification
- Breed-specific warnings (e.g., MDR1 mutation in herding breeds)
- Food-animal label verification for the veterinarian
- Pregnancy and pediatric safety categories

## Databases and Sources

- **FDA Green Book** (https://www.fda.gov/animal-veterinary/products/approved-animal-drug-products-green-book): Approved animal drug products
- **openFDA Animal & Veterinary** (https://open.fda.gov/apis/animalandveterinary/): Adverse event reports for animal drugs
- **Plumb's Veterinary Drug Handbook**: Industry-standard drug reference (cite edition)
- **FARAD** (Food Animal Residue Avoidance Databank): Withdrawal times for food animals

## Workflow

1. **Screen for urgent exposure first.** For suspected poisoning, contact a veterinarian or poison control immediately. Do not wait for drug identification. Otherwise confirm the active ingredient, brand, formulation and jurisdiction.

2. **Require species.** MANDATORY. Never return drug information without confirming the target species. If the user says "my patient" without specifying species, ask: "What species is the patient? Drug safety varies significantly between species."

3. **Check species and breed warnings.** Keep warnings about acetaminophen and permethrin exposure in cats, ivermectin sensitivity in MDR1-mutant dogs, and 5-fluorouracil exposure in dogs and cats. Do not clear use in another species by comparison.

   - **NSAID regimens are withheld pending veterinary review.** Do not give a dose or suggest an alternative. Ask the veterinarian to check the exact local product label, contraindications and interactions with other NSAIDs or corticosteroids.
   - **Withdrawal estimates are withheld pending veterinary review.** Do not give a release date or interval. Ask the veterinarian to verify the exact product, route, jurisdiction, production class and commodity against a matching label or documented case-specific determination.

4. **Return structured drug information.** For held topics, stop at warnings, missing information and veterinary referral. Omit the regimen fields below.

   - Generic name and common brand names
   - Approved indication(s) vs. off-label use
   - Dose range (mg/kg), route, frequency
   - Duration if applicable
   - Key contraindications for this species
   - Breed-specific warnings if relevant
   - Monitoring recommendations
   - For food animals, record any missing label or case-specific evidence

5. **Cite sources.** Every dose and safety claim must reference a specific source (textbook + edition, FDA Green Book listing, or peer-reviewed publication).

## Output Format

```
## [Drug Name] - [Species]

**Status:** [Verify the exact local label or report uncertainty]
**Indication:** [What it treats]
**Dose:** [X-Y mg/kg] [route] [frequency]
**Duration:** [If applicable]
**Key Warnings:**
- [Species-specific warnings]
- [Breed-specific warnings if any]
**Contraindications:** [List]
**Monitoring:** [What to monitor]
**Source:** [Textbook/edition or FDA listing]
```

## Limitations

- This skill provides reference information, not clinical recommendations. All drug decisions require veterinary professional judgment.
- Compounding pharmacy formulations may differ from standard preparations.
- Regional availability varies (some drugs approved in US may not be available in UK/EU/Australia and vice versa).
- This skill does not replace checking current formulary references for the most up-to-date information.
- Exotic species (reptiles, birds, small mammals) have limited pharmacokinetic data for many drugs.
