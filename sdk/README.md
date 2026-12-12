# Animal Meridian SDKs

API client libraries for veterinary data sources referenced by Animal Meridian skills.

## openFDA Animal & Veterinary Adverse Events

Query the FDA's adverse event reporting database for veterinary drugs and products. Covers dogs, cats, horses, cattle, and other species.

### Python

```python
from openfda_vet import OpenFDAVet

client = OpenFDAVet(api_key="YOUR_KEY")  # omit for unauthenticated (1K/day)

# Search adverse events
events = client.search(species="Dog", drug="Carprofen", limit=10)

# Count top reactions for a drug
reactions = client.top_reactions("Dog", drug="Ivermectin")

# Count reported active ingredients by species
drugs = client.top_drugs("Cat")

# Read pages up to the requested or API limit
for page in client.paginate(species="Dog", reaction="Seizure", page_size=100):
    for event in page:
        print(event["unique_aer_id_number"], event.get("drug", []))
```

**Requirements:** `pip install requests`

### TypeScript

```typescript
import { OpenFDAVet } from "./openfda-vet";

const client = new OpenFDAVet("YOUR_KEY"); // omit for unauthenticated

// Search adverse events
const events = await client.search({ species: "Dog", drug: "Carprofen", limit: 10 });

// Count top reactions for a drug
const reactions = await client.topReactions("Dog", "Ivermectin");

// Count reported active ingredients by species
const drugs = await client.topDrugs("Cat");

// Read pages up to the requested or API limit
for await (const page of client.paginate({ species: "Dog", reaction: "Seizure" })) {
  for (const event of page) {
    console.log(event.unique_aer_id_number, event.drug);
  }
}
```

**Requirements:** Node 18+ (uses native `fetch`)

### API Details

| Parameter | Value |
| --- | --- |
| Base URL | `https://api.fda.gov/animalandveterinary/event.json` |
| Auth | Free API key from [open.fda.gov](https://open.fda.gov/apis/authentication/) |
| Rate limit (no key) | 240/min, 1,000/day |
| Rate limit (with key) | 240/min, 120,000/day |
| Max results per request | 1,000 |
| Max skip (pagination) | 25,000 |
| Data updated | Quarterly |

### Interpreting results

The drug filter searches both product brands and active ingredients. Top drug counts group by active ingredient because the brand may be masked. Species filters use the API’s capitalization, including both title and sentence case for multiword labels. Omit unused filters. The SDKs reject blank species, breed, drug, reaction and raw query strings to avoid broadening a search. The top reactions, drugs and breeds helpers require a species. Species and report date aggregate directly. A single date bound leaves the other end open. Invalid or reversed dates fail before a request.

Only an explicit no-match response or a valid zero count means no matching reports. If a page contradicts its reported total, omits expected results or repeats an earlier offset, the SDK raises an error. If the reported total changes between pages, restart the search. Treat any rows already received as incomplete. When a request fails, report that results are unavailable. A count of reports cannot establish incidence or causation.

[Veterinary event field definitions](https://open.fda.gov/fields/animalandveterinaryevent_reference.pdf)

### Common Fields

| Field | Description |
| --- | --- |
| `animal.species` | Species (Dog, Cat, Horse, Cattle, etc.) |
| `animal.breed.breed_component` | Breed name |
| `drug.brand_name` | Reported product brand |
| `drug.active_ingredients.name` | Reported active ingredient |
| `reaction.veddra_term_name` | Adverse reaction (VeDDRA standardized) |
| `original_receive_date` | Date FDA received the report |

Full field reference: [open.fda.gov/apis/animalandveterinary/event/searchable-fields](https://open.fda.gov/apis/animalandveterinary/event/searchable-fields/)
