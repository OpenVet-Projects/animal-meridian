---
name: openfda-animal
description: Search public openFDA animal adverse event reports and count reported species, active ingredients and reactions using the FDA event API or the Animal Meridian SDKs.
---

# openFDA animal adverse event reports

## Overview

Use the [FDA animal and veterinary adverse events API](https://open.fda.gov/apis/animalandveterinary/event/) to explore public reports. A matching report documents a reported event. It cannot establish causation, estimate an individual animal’s risk or confirm a product’s approval status.

## When to Use

- Find reports that mention a species and a product or active ingredient.
- Describe which terms appear in the matching reports.
- Check the reporting window and query before comparing results.

## Query workflow

1. Use the event endpoint below. Keep patient identifiers, case notes and credentials out of search terms.
2. Look up the field names in the [FDA veterinary event field reference](https://open.fda.gov/fields/animalandveterinaryevent_reference.pdf). Start with a species count to check the spelling and capitalization in the data.
3. Add one filter at a time. Save the exact filters, date range and retrieval date alongside any result.
4. Report unavailable or malformed responses separately from a successful query with no matches. A failed lookup cannot establish zero reports.

```text
https://api.fda.gov/animalandveterinary/event.json
```

### Query parameters

Each line below is a separate example, shown before URL encoding. Pass the parameter name and value separately to an HTTP client. Use the species label as returned, including capitalization and spaces, for example `Dog`, `Cat` or `Guinea Pig`.

```text
count=animal.species
search=animal.species:"Guinea Pig"
count=drug.active_ingredients.name.exact
search=animal.species:"Dog" AND (drug.brand_name:"EXAMPLE" OR drug.active_ingredients.name:"EXAMPLE")
search=animal.species:"Cat" AND original_receive_date:[20200101 TO 20241231]
```

Replace `EXAMPLE` with the same search term in both fields. A product name may be masked as `MSK`. Treat this as missing identifying information. Ingredient counts describe reported ingredients and cannot identify a unique brand. Multiple ingredients or reactions can occur in one report.

### Field guide

| Field | Meaning |
| --- | --- |
| `animal.species` | Species label. Count the base field directly. |
| `animal.breed.breed_component` | Reported breed component |
| `drug.brand_name` | Reported product name, when available |
| `drug.active_ingredients.name` | Reported ingredient name |
| `reaction.veddra_term_name` | VeDDRA term for a reported reaction |
| `outcome.medical_status` | Reported outcome |
| `serious_ae` | Seriousness indicator for the report |
| `original_receive_date` | Original receipt date, distinct from the event onset date |
| `unique_aer_id_number` | Report identifier |

## Animal Meridian SDK examples

The [Python and TypeScript clients](../../../sdk/README.md) accept the field name and filters separately. Use the base field for species counts and the whole ingredient name for ingredient counts.

### Python

```python
from openfda_vet import OpenFDAVet

client = OpenFDAVet()
species = client.count("animal.species", exact=False)
ingredients = client.count("drug.active_ingredients.name", species="Dog", exact=True)
reports = client.search(species="Cat", drug="EXAMPLE", limit=10)
```

### TypeScript

```typescript
import { OpenFDAVet } from "./openfda-vet";

const client = new OpenFDAVet();
const species = await client.count("animal.species", { exact: false });
const ingredients = await client.count("drug.active_ingredients.name", { species: "Dog", exact: true });
const reports = await client.search({ species: "Cat", drug: "EXAMPLE", limit: 10 });
```

## Limitations

Reports can be incomplete, delayed or missing. Differences in reporting practices and exposure can change counts. Avoid inferring incidence, comparative safety or breed predisposition from these counts. The FDA cautions against using openFDA for medical care decisions.

### Food-animal drug reports

Do not infer a withdrawal interval from adverse-event reports or recovery time. **Withdrawal estimates are withheld pending veterinary review.** Do not give a release date or interval. Ask the veterinarian to verify the exact product, route, jurisdiction, production class and commodity against a matching label or documented case-specific determination.

## Sources

- [FDA veterinary event field reference](https://open.fda.gov/fields/animalandveterinaryevent_reference.pdf)
- [FDA veterinary event overview and responsible use](https://open.fda.gov/apis/animalandveterinary/event/)
- [FDA veterinary event query examples](https://open.fda.gov/apis/animalandveterinary/event/example-api-queries/)
