# Animal Meridian clinical review status

**December 2026 update.** The original July 2026 report examined 14 topics. The entries marked **Pending veterinary review** below supersede the earlier conclusions and examples. Do not rely on older copies. Other entries preserve the historical notes and have not been rechecked in this update. No catalog entry, automated test or source link certifies a skill for clinical use.

For suspected poisoning or another emergency, contact a veterinarian immediately. Please report documentation errors through the Clinical Correction issue template.

## What changed

- The fluid therapy and NSAID safety skills now collect information for a veterinarian. Related anesthesia, pain, species and drug lookup guidance also withholds the affected instructions.
- The withdrawal and FARAD skills now prepare inquiries. The related drug, species and database workflows defer clearance to the responsible veterinarian.
- The [warning matrix](../assets/species-drug-safety-matrix.md) supplies the [standalone checker](../demo/safety-checker.html). It cannot determine that a product or exposure poses no risk.

## Status by topic

| # | Topic | Status |
|---|---|---|
| 1 | Potassium supplementation | **Pending veterinary review** |
| 2 | Sodium correction | **Pending veterinary review** |
| 3 | Maintenance fluids | **Pending veterinary review** |
| 4 | Meloxicam and NSAID label checks | **Pending veterinary review** |
| 5 | Equine NSAIDs | **Pending veterinary review** |
| 6 | Carprofen | **Pending veterinary review** |
| 7 | Feline morphine and gabapentin dosing | Historical record |
| 8 | Sighthound anesthesia and atropine dose | Historical record |
| 9 | Ivermectin and MDR1 | **Pending veterinary review** |
| 10 | Food-animal withdrawal | **Pending veterinary review** |
| 11 | Feline blood pressure, IRIS hypertension, and propylthiouracil | Historical record |
| 12 | Psittacosis (Chlamydia psittaci) doxycycline regimen | Historical record |
| 13 | Exposure warnings | **Pending veterinary review** |
| 14 | Canine BRAF V595E (not human V600E/melanoma) | Historical record |

---

## Item 1 — Potassium supplementation

**Pending veterinary review**. The table failed its stated maximum at both ends of one range and omitted a boundary. The table and worked example have been withdrawn. A veterinarian needs to reconcile all bands, allowable precision, units, carrier contributions, delivery routes and examples before reuse.

[AAHA fluid therapy guidelines, section 5](https://www.aaha.org/resources/2024-aaha-fluid-therapy-guidelines-for--dogs-and-cats/section-5-fluid-therapy-in-ill-patients/)

---

## Item 2 — Sodium correction

**Pending veterinary review**. Electrolyte calculations are on hold with the fluid therapy skill. Verify the units, inputs and applicability of any replacement calculation separately.

[AAHA fluid therapy guidelines, section 5](https://www.aaha.org/resources/2024-aaha-fluid-therapy-guidelines-for--dogs-and-cats/section-5-fluid-therapy-in-ill-patients/) · [Burton and Hopper](https://doi.org/10.1111/vec.12881)

---

## Item 3 — Maintenance fluids

**Pending veterinary review**. The feline example mixed a weight-based hourly rate with a flat daily quantity. Formulas and examples are withheld until the units and species-specific assumptions have been checked.

[Merck Veterinary Manual, Maintenance Fluid Plan](https://www.merckvetmanual.com/therapeutics/fluid-therapy/maintenance-fluid-plan-in-animals)

---

## Item 4 — Meloxicam and NSAID label checks

**Pending veterinary review**. The US feline boxed warning remains visible. The guide withholds regimens and product substitutions. Reconcile initial and maintenance phases, indication, formulation, route, duration and jurisdiction. Check contraindications and interactions with other NSAIDs and corticosteroids.

[FDA boxed warning](https://www.fda.gov/animal-veterinary/product-safety-information/information-about-boxed-warning-meloxicam-labels-regarding-safety-risks-cats) · [US oral product label](https://www.dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=ed2227e6-8c69-4057-a8b2-94f74cb11264) · [FDA overview of NSAIDs](https://www.fda.gov/animal-veterinary/resources-you/what-veterinarians-should-advise-clients-about-pain-control-and-nonsteroidal-anti-inflammatory-drugs)

---

## Item 5 — Equine NSAIDs

**Pending veterinary review**. Equine and canine comparison doses are withheld with the NSAID table. Verify the exact species and product before considering any replacement.

[Equioxx label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=3f891a61-ce58-4cc1-97e2-a161907ea8eb)

---

## Item 6 — Carprofen

**Pending veterinary review**. The checker and skill did not agree on the canine regimen. The feline approval statement lacked a jurisdiction. Both are withdrawn pending a product-specific check.

[US carprofen label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=ae09baf6-1d34-44b0-b9c9-aa9766cdab14) · [FDA species and product list](https://www.fda.gov/animal-veterinary/animal-health-literacy/get-facts-about-pain-relievers-pets)

---

## Item 7 — Feline morphine and gabapentin dosing
**File:** `skills/clinical/pain-assessment/SKILL.md`

**Value in repo:** Feline morphine **0.1–0.3 mg/kg** (lower than canine
0.5–1 mg/kg; higher doses risk excitation/hyperthermia); feline gabapentin **~5–10 mg/kg**.

**Verdict: Confirmed** (with a note that 10 mg/kg is the usual feline analgesic gabapentin dose).

- **Feline morphine 0.1–0.3 mg/kg is correct and appropriately lower than the canine
  0.5–1 mg/kg.** The 2022 ISFM Consensus Guidelines on the Management of Acute Pain in Cats
  cite morphine 0.1–0.3 mg/kg and note the low end of the opioid range is the starting point
  in cats (mid-range in dogs).
- **Feline gabapentin:** the repo's 5–10 mg/kg is acceptable. The definitive feline PK study
  dosed 10 mg/kg PO (and 5 mg/kg IV); clinical analgesic dosing is commonly **10 mg/kg PO
  q8–12h, and up to ~20 mg/kg** in refractory chronic pain. The repo's "5–10 mg/kg… start
  low" is conservative and reasonable; consider stating 10 mg/kg as the typical analgesic
  target with an upper bound near 20 mg/kg.

**Sources:**
- Steagall PV, Robertson S, Simon B, et al. *2022 ISFM Consensus Guidelines on the Management of Acute Pain in Cats.* J Feline Med Surg. 2022. **[PubMed]** PMC10845386 — https://pmc.ncbi.nlm.nih.gov/articles/PMC10845386/
- Adrian D, Papich MG, Baynes R, Stafford E, Lascelles BDX. *The pharmacokinetics of gabapentin in cats.* J Vet Intern Med. 2018;32(6):1996–2002. **[PubMed]** DOI: [10.1111/jvim.15313](https://doi.org/10.1111/jvim.15313) — 10 mg/kg PO regimen.

---

## Item 8 — Sighthound anesthesia and atropine dose
**File:** `skills/safety/anesthesia-safety/SKILL.md`

**Value in repo:** Sighthounds tolerate modern inhalants (**isoflurane,
sevoflurane**); the key sensitivity is to **thiopental/barbiturates**, not isoflurane;
atropine for bradycardia **0.02–0.04 mg/kg**.

**Verdict: Confirmed.**

- Greyhounds/sighthounds have markedly **prolonged recovery from thiobarbiturates**
  (thiopental, thiamylal) — recumbency-to-standing 3–4× longer than mixed-breed dogs, some >8
  hours — due to low body fat **and** a deficiency in the hepatic enzyme (CYP2B11) that
  performs the first metabolic step. Thiobarbiturates should be avoided; methohexital,
  propofol, or ketamine/diazepam are alternatives.
- **Isoflurane (and sevoflurane) are appropriate** — isoflurane is minimally metabolized and
  is specifically preferred over halothane in these breeds. The correction is sound.
- **Atropine 0.02–0.04 mg/kg IV** for anesthetic bradycardia is the standard reference dose
  (Plumb's; matches glycopyrrolate 0.005–0.01 mg/kg listed alongside).

**Sources:**
- Robinson EP, Sams RA, Muir WW. *Barbiturate anesthesia in greyhound and mixed-breed dogs: comparative cardiopulmonary effects, anesthetic effects, and recovery rates.* Am J Vet Res. 1986;47(10):2105–12. **[PubMed]** PMID: 3777630.
- WSAVA 2019, *Breed-Specific Anesthesia* (thiobarbiturate avoidance; isoflurane preferred over halothane) — https://www.vin.com/apputil/content/defaultadv1.aspx?pId=24437&id=9382671
- Plumb's Veterinary Drug Handbook (current ed.), atropine — standard reference.

---

## Item 9 — Ivermectin and MDR1

**Pending veterinary review**. The warning remains. Numerical comparisons and blanket safety statements are withdrawn. Check the exact product, animal and intended use.

[Washington State University, MDR1 in dogs](https://waddl.vetmed.wsu.edu/mdr1-in-dogs/) · [Mealey and colleagues](https://doi.org/10.1097/00008571-200111000-00012)

---

## Item 10 — Food-animal withdrawal

**Pending veterinary review**. Generic intervals, multipliers and examples attributed to FARAD are withheld. The veterinarian must check the jurisdiction, exact product, route, class of animal and commodity. Never infer clearance for a restricted or unsupported use.

[NOROCILLIN label](https://dailymed.nlm.nih.gov/dailymed/fda/fdaDrugXsl.cfm?setid=0116d56d-53f8-429e-b0fc-5319af7fe903) · [Ivermectin pour-on label](https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=f5aa53ab-2c44-4652-88fc-11bde79dce8d) · [FARAD](https://www.farad.org/eldu-and-withdrawal-time) · [FDA withdrawal of poultry approval](https://www.fda.gov/animal-veterinary/recalls-withdrawals/withdrawal-enrofloxacin-poultry)

---

## Item 11 — Feline blood pressure, IRIS hypertension, and propylthiouracil
**File:** `skills/species/feline-medicine/SKILL.md`

**Value in repo:** Normal feline systolic BP **~120–140 mmHg** awake; **IRIS
hypertension >160 mmHg** (Doppler preferred; allow for situational/"white-coat" elevation);
**propylthiouracil is NOT used in cats** (methimazole/carbimazole are; PTU causes
immune-mediated hemolytic anemia/thrombocytopenia).

**Verdict: Confirmed.**

- Normal awake feline systolic BP of ~120–140 mmHg is consistent with IRIS substaging, which
  classifies <140 mmHg as normotensive, 140–159 as prehypertensive, **160–179 as hypertensive
  (moderate target-organ-damage risk)**, and ≥180 as severely hypertensive. Treatment is
  generally initiated for systolic pressures consistently **>160 mmHg** (or lower if
  target-organ damage is present). The "white-coat"/situational caveat is appropriate.
- **PTU is contraindicated for routine feline hyperthyroidism:** in the classic case series,
  **9 of 105 PTU-treated hyperthyroid cats** developed serious immune-mediated reactions
  (Coombs'-positive hemolytic anemia, thrombocytopenia, antinuclear antibodies) after 19–37
  days. Methimazole and carbimazole are the thioureylene drugs of choice. Correct.

**Sources:**
- IRIS hypertension guidance / substaging by target-organ-damage risk — https://www.iris-kidney.com/ (see also treatment threshold discussion, Today's Veterinary Practice CKD guidelines).
- Peterson ME, Hurvitz AI, Leib MS, Cavanagh PG, Dutton RE. *Propylthiouracil-associated hemolytic anemia, thrombocytopenia, and antinuclear antibodies in cats with hyperthyroidism.* J Am Vet Med Assoc. 1984;184(7):806–8. **[PubMed]** PMID: 6609915.
- Merck Veterinary Manual, *Hyperthyroidism in Animals* (methimazole/carbimazole first-line; PTU reserved/avoided).

---

## Item 12 — Psittacosis (Chlamydia psittaci) doxycycline regimen
**File:** `skills/species/avian-medicine/SKILL.md`

**Value in repo:** Doxycycline for **45 days**; **oral ~25–50 mg/kg once daily**
(species-dependent) **OR long-acting injectable doxycycline (Vibravenos) ~75–100 mg/kg IM
every 5–7 days** — do **not** give the injectable daily.

**Verdict: Confirmed.**

- The standard treatment for avian chlamydiosis is doxycycline for a **full 45-day course**,
  as oral doxycycline or long-acting injectable, per the NASPHV *Compendium of Measures to
  Control Chlamydia psittaci* (2017) and the Merck Veterinary Manual.
- **Oral doxycycline in the ~25–50 mg/kg once-daily range is correct and species-dependent;**
  a controlled cockatiel study used 35 mg/kg PO q24h and eliminated infection.
- **Vibravenös (the specific EU long-acting doxycycline for IM use) is dosed 75–100 mg/kg IM
  every 5–7 days** (per the Compendium: every 5–7 days for the first 4 weeks, then every 5
  days) — emphatically **not daily.** The correction (dose, route, and interval) is accurate,
  and the "not daily" warning is an important safety point (some other injectable/compounded
  doxycycline formulations cause tissue reactions or sudden death).

**Sources:**
- Balsamo G, et al. *Compendium of Measures to Control Chlamydia psittaci Infection Among Humans (Psittacosis) and Pet Birds (Avian Chlamydiosis), 2017.* J Avian Med Surg. 2017;31(3):217–265 — https://bioone.org/journals/journal-of-avian-medicine-and-surgery/volume-31/issue-3/217-265/
- Merck Veterinary Manual, *Avian Chlamydiosis* — https://www.merckvetmanual.com/poultry/avian-chlamydiosis/avian-chlamydiosis
- Guzman DS-M, et al. *Evaluating 21-day doxycycline and azithromycin treatments for experimental Chlamydophila psittaci infection in cockatiels.* J Avian Med Surg. 2010;24(1):35–45. **[PubMed]** DOI: [10.1647/2009-009R.1](https://doi.org/10.1647/2009-009R.1) — 35 mg/kg PO q24h; 45-day arm.

---

## Item 13 — Exposure warnings

**Pending veterinary review**. The checker retains the equine onion and garlic warning and the feline meloxicam boxed warning in item 4. Its matrix supplies hazard alerts and veterinary referrals only. The earlier report did not cover every substance and species. No entry authorizes use.

[ASPCA Poison Control](https://www.aspca.org/pet-care/aspca-poison-control) · [Pet Poison Helpline](https://www.petpoisonhelpline.com/contact/) · [Acetaminophen in cats](https://www.petpoisonhelpline.com/poison/acetaminophen/) · [Veterinary Medicines Directorate on permethrin exposure](https://assets.publishing.service.gov.uk/government/uploads/system/uploads/attachment_data/file/427802/Permethrin_spot-ons.pdf)

[Equine garlic study](https://pubmed.ncbi.nlm.nih.gov/15822591/) · [Equine wild onion report](https://pubmed.ncbi.nlm.nih.gov/5061884/) · [FDA lily warning](https://www.fda.gov/animal-veterinary/animal-health-literacy/lovely-lilies-and-curious-cats-dangerous-combination) · [FDA fluorouracil warning](https://www.fda.gov/consumers/consumer-updates/fluorouracil-and-pet-safety)

---

## Item 14 — Canine BRAF V595E (not human V600E/melanoma)
**File:** `skills/pharma/precision-medicine-mrna-design/SKILL.md`

**Value in repo:** The canine **BRAF ortholog is V595E** (orthologous to human
V600E), characteristic of **canine urothelial/transitional cell carcinoma (~80%)** and
prostatic carcinoma — **not** the human V600E/melanoma association; canine oral/mucosal
melanoma is generally **not** BRAF-driven.

**Verdict: Confirmed.**

- The activating canine **BRAF V595E** mutation is the ortholog of human **V600E**, and is
  reported in a large majority of canine urothelial (transitional cell) carcinomas: whole-exome
  work cites **85%**, and independent studies cite **up to 80%**; it is also found in canine
  prostatic carcinoma and is used as a diagnostic/therapeutic marker. The repo's "~80%" is
  well within the published range.
- The distinction from human disease is correct: **canine oral/mucosal melanoma is generally
  not BRAF-driven**, so human cutaneous-melanoma BRAF response rates should not be assumed to
  transfer to dogs — exactly the caveat the skill makes (BRAF-pathway inhibitors remain
  investigational in dogs).

**Sources (all [PubMed]):**
- Thomas R, et al. *Whole exome sequencing analysis of canine urothelial carcinomas without BRAF V595E mutation…* PLoS Genet. 2023;19(4):e1010575 ("85% of canine UC harbor an activating BRAF V595E mutation…orthologous to V600E"). DOI: [10.1371/journal.pgen.1010575](https://doi.org/10.1371/journal.pgen.1010575)
- Jung H, et al. *Establishment of Canine Transitional Cell Carcinoma Cell Lines Harboring BRAF V595E…* Int J Mol Sci. 2021;22(17):9151 ("up to 80%…homologous to human V600E"). DOI: [10.3390/ijms22179151](https://doi.org/10.3390/ijms22179151)
- Maeda S, et al. *BRAF Mutation Associates CCL17 Expression and Regulatory T Cell Recruitment in Urothelial Carcinoma of Dogs.* Vet Pathol. 2020;58(5):971–980. DOI: [10.1177/0300985820967449](https://doi.org/10.1177/0300985820967449)
- Aupperle-Lellbach H, et al. *Diagnostic value of the BRAF variant V595E in…canine transitional cell carcinoma.* Tierarztl Prax Ausg K. 2018;46(5):289–295. DOI: [10.15654/TPK-180554](https://doi.org/10.15654/TPK-180554)

## Review limits

The original report was compiled on 2026-07-13. It referenced publications, guidelines, labels and textbooks. The report identifies no individual clinical reviewer. Before restoring withheld material, record the veterinarian's review, date, exact claim, applicable source and content revision. Check every affected copy and repeat the regression tests.
