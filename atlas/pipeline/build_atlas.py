#!/usr/bin/env python3
"""build_atlas.py — Compile public veterinary ontologies and US/EU/UK regulatory registries
into compact, deterministic JSON shards for the Animal Disease Atlas.

Reads ONLY cached public sources declared in atlas/manifest.json + structured factual
references in atlas/pipeline/reference_data.py. Emits atlas/data/*.json.

Usage:
  python3 atlas/pipeline/build_atlas.py
"""
from __future__ import annotations

import collections
import csv
import datetime
import html
import html.parser
import io
import json
import pathlib
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from reference_data import (
    ANTIMICROBIAL_STEWARDSHIP,
    CLINICAL_GUIDELINE_LINKS,
    SPECIES_CATALOG,
    WOAH_LISTED_DISEASES,
    WSAVA_CITATION,
    WSAVA_ESSENTIAL_MEDICINES,
    WSAVA_URL,
)

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CACHE_DIR = REPO_ROOT / ".atlas_cache"
ATLAS_DIR = REPO_ROOT / "atlas"
DATA_DIR = ATLAS_DIR / "data"
MANIFEST_PATH = ATLAS_DIR / "manifest.json"

# ---------------------------------------------------------------------------
# Species extraction (canonical 23 OpenVet species IDs)
# ---------------------------------------------------------------------------
SPECIES_BY_ID = {s["id"]: s for s in SPECIES_CATALOG}

# Ordered longest-alias-first with special-case guards (e.g., "guinea pig" before "pig")
_ALIAS_RULES: list[tuple[re.Pattern[str], str]] = []
for _sp in SPECIES_CATALOG:
    for _alias in sorted(_sp["aliases"], key=len, reverse=True):
        _ALIAS_RULES.append((re.compile(rf"(?<![a-z]){re.escape(_alias)}(?![a-z])", re.I), _sp["id"]))
_ALIAS_RULES.sort(key=lambda item: -len(item[0].pattern))


def extract_species(text: str | None) -> list[str]:
    if not text:
        return []
    cleaned = text.lower()
    found: list[str] = []
    # Mask compound species names so "guinea pig" doesn't trigger "pig", "catfish" doesn't trigger "cat"
    if "guinea pig" in cleaned:
        found.append("Rodent")
        cleaned = cleaned.replace("guinea pig", " ")
    if "catfish" in cleaned or "dogfish" in cleaned:
        found.append("Fish")
        cleaned = cleaned.replace("catfish", " ").replace("dogfish", " ")
    if "sea lion" in cleaned or "sea turtle" in cleaned:
        found.append("Marine")
        cleaned = cleaned.replace("sea lion", " ").replace("sea turtle", " ")
    if "honey bee" in cleaned or "honeybee" in cleaned:
        found.append("Bee")
        cleaned = cleaned.replace("honey bee", " ").replace("honeybee", " ")
    if "poultry" in cleaned or "chicken" in cleaned or "turkey" in cleaned or "broiler" in cleaned or "layer" in cleaned:
        found.append("Poultry")
    for pat, sp_id in _ALIAS_RULES:
        if sp_id not in found and pat.search(cleaned):
            found.append(sp_id)
    # Remove catch-all "Other" if specific species were resolved
    if len(found) > 1 and "Other" in found:
        found = [s for s in found if s != "Other"]
    return found


# ---------------------------------------------------------------------------
# Substance name normalization
# ---------------------------------------------------------------------------
SALT_SUFFIXES = [
    "dihydrochloride", "hydrochloride", "hydrobromide", "monohydrate", "trihydrate",
    "dihydrate", "hemihydrate", "anhydrous", "sesquihydrate", "disodium", "monosodium",
    "sodium", "potassium", "calcium", "magnesium", "maleate", "fumarate", "tartrate",
    "citrate", "succinate", "phosphate", "sulfate", "sulphate", "mesylate", "mesilate",
    "besylate", "besilate", "tosylate", "acetate", "propionate", "butyrate", "palmitate",
    "stearate", "benzoate", "gluconate", "lactate", "nitrate", "chloride", "bromide",
    "pamoate", "embonate", "oxalate", "valerate", "dipropionate", "acetonide", "furoate",
    "cypionate", "enanthate", "decanoate", "undecylenate", "saccharate", "tromethamine",
    "meglumine", "ethanolate", "hyclate", "base", "solution", "suspension", "injection",
    "tablets", "tablet", "capsules", "capsule", "chewable", "oral", "topical", "ophthalmic",
    "sterile", "powder", "premix", "concentrate", "pour-on", "spot-on",
]
SALT_RE = re.compile(r"\b(?:" + "|".join(re.escape(s) for s in SALT_SUFFIXES) + r")\b", re.I)
DOSE_SCRUB_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:mg/kg|mcg/kg|ug/kg|ml/kg|mL/kg|IU/kg)\b"
    r"|\b(?:q4h|q6h|q8h|q12h|q24h|BID|TID|QID)\s+(?:PO|IV|IM|SC|SQ)\b",
    re.I,
)


def scrub_safety(text: str | None) -> str:
    if not text:
        return ""
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(text)))
    s = DOSE_SCRUB_RE.sub("[see official label]", s)
    return re.sub(r"\s+", " ", s).strip()


def normalize_substance(raw: str) -> str:
    s = html.unescape(str(raw or "")).strip().lower()
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\b\d+(?:\.\d+)?\s*(?:%|mg|mcg|g|iu|ml|w/w|w/v|v/v)\b", " ", s, flags=re.I)
    s = SALT_RE.sub(" ", s)
    s = re.sub(r"[^a-z0-9\-\s/]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -/")
    # Common UK->US spelling unification
    replacements = {
        "amoxycillin": "amoxicillin",
        "cefalexin": "cephalexin",
        "cefadroxyl": "cefadroxil",
        "ciclosporin": "cyclosporine",
        "adrenaline": "epinephrine",
        "lignocaine": "lidocaine",
        "frusemide": "furosemide",
        "paracetamol": "acetaminophen",
        "salbutamol": "albuterol",
        "pethidine": "meperidine",
        "glycopyrronium": "glycopyrrolate",
        "clavulanate": "clavulanic acid",
        "sulphadiazine": "sulfadiazine",
        "sulphamethoxazole": "sulfamethoxazole",
        "sulphadimidine": "sulfamethazine",
        "oestradiol": "estradiol",
        "oestriol": "estriol",
        "phytomenadione": "vitamin k1",
        "phytonadione": "vitamin k1",
        "levothyroxine": "levothyroxine",
    }
    for uk, us in replacements.items():
        s = re.sub(rf"\b{re.escape(uk)}\b", us, s)
    return s


def split_substances(raw: str) -> list[str]:
    if not raw:
        return []
    # Don't split complex vaccine strain descriptions on commas if clearly a vaccine
    low = raw.lower()
    if any(k in low for k in ("vaccine", "inactivated", "live attenuated", "strain ", "virus,", "bacterin", "toxoid", "antiserum")):
        clean = re.sub(r"\s+", " ", html.unescape(raw)).strip()
        return [clean[:140]]
    parts = re.split(r"\s*(?:;|/|\+|\band\b|\|)\s*", raw)
    out = []
    for p in parts:
        # Also split comma-separated short chemical lists
        subparts = p.split(",") if len(p) < 120 and "acid" not in p.lower() else [p]
        for sp in subparts:
            norm = normalize_substance(sp)
            if norm and len(norm) >= 3 and norm not in out:
                out.append(norm)
    return out


def infer_modality(name: str, group: str = "", source_kind: str = "") -> str:
    text = f"{name} {group} {source_kind}".lower()
    if source_kind == "usda_cvb" or any(k in text for k in ("vaccine", "bacterin", "toxoid", "antiserum", "antitoxin", "immunological", "inactivated", "live virus", "recombinant protein")):
        return "Biologic / Vaccine"
    if re.search(r"mab\b", name.lower()) or "monoclonal" in text:
        return "Monoclonal antibody"
    if any(k in text for k in ("anthelmintic", "ectoparasiticide", "endectocide", "antiparasitic", "fluralaner", "afoxolaner", "sarolaner", "lotilaner", "selamectin", "ivermectin", "moxidectin", "fipronil", "imidacloprid", "praziquantel", "fenbendazole", "coccidiostat")):
        return "Antiparasitic"
    if any(k in text for k in ("antibiotic", "antimicrobial", "antibacterial", "penicillin", "cephalosporin", "fluoroquinolone", "tetracycline", "macrolide", "sulfonamide", "aminoglycoside")):
        return "Antimicrobial"
    if any(k in text for k in ("stem cell", "gene therapy", "mesenchymal")):
        return "Cell / Gene therapy"
    return "Small molecule"


# ---------------------------------------------------------------------------
# 1. Parse MONDO Disease Ontology (OBO)
# ---------------------------------------------------------------------------
ORGAN_KEYWORDS = [
    ("Nervous system", ("neurolog", "brain", "epilep", "seizure", "encephal", "myelopath", "ataxia", "neuropath", "mening", "spinal", "cerebell", "cognitive", "deafness", "vestibular")),
    ("Cardiovascular", ("cardiac", "heart", "cardiomyopath", "mitral", "valve", "arrhythm", "vascular", "thrombo", "hypertension", "aortic", "pericard", "endocard", "ductus arteriosus")),
    ("Respiratory", ("respirat", "pulmonary", "pneumon", "asthma", "bronch", "trachea", "rhinitis", "sinusitis", "laryn", "pleural", "influenza", "rhinopneumonitis")),
    ("Gastrointestinal & Hepatic", ("gastro", "intestin", "enteritis", "colitis", "hepat", "liver", "pancrea", "esophag", "stomach", "diarrhe", "parvovir", "panleukopenia", "gastric", "biliary", "dental", "periodont", "stomatitis")),
    ("Renal & Urinary", ("renal", "kidney", "nephro", "nephrit", "glomerul", "urolith", "bladder", "cystitis", "urinary", "polycystic kidney", "fanconi")),
    ("Endocrine & Metabolic", ("endocrin", "diabet", "thyroid", "adrenal", "cushing", "addison", "pituitary", "hyperadrenocortic", "hypoadrenocortic", "metabolic", "lysosomal", "mucopolysaccharid", "glycogen", "porphyria", "lipid")),
    ("Dermatologic", ("dermat", "skin", "alopecia", "pruritus", "atopic", "pyoderma", "ichthyosis", "epidermolysis", "otitis", "ear", "ectodermal", "mange", "ringworm", "flea")),
    ("Musculoskeletal", ("musculo", "skeletal", "bone", "osteo", "arthritis", "dysplasia", "myopath", "muscular dystrophy", "chondro", "patella", "ligament", "joint", "laminitis", "dwarfism")),
    ("Ophthalmic", ("eye", "ocular", "retin", "cataract", "glaucoma", "cornea", "uveitis", "conjunctiv", "optic", "blindness", "coloboma", "microphthalmia")),
    ("Hematologic & Immune", ("hematolog", "blood", "anemia", "anaemia", "coagul", "hemophilia", "thrombocytopen", "leukem", "lymphoma", "immune", "autoimmune", "immunodeficien", "von willebrand", "myeloma")),
    ("Reproductive", ("reproduct", "ovarian", "uterine", "pyometra", "testicular", "prostat", "mastitis", "cryptorchid", "abortion", "fertility", "mammary")),
    ("Neoplastic / Oncology", ("cancer", "carcinoma", "sarcoma", "melanoma", "tumor", "tumour", "neoplasm", "mast cell", "glioma", "adenoma")),
    ("Infectious & Parasitic", ("virus", "viral", "bacteri", "fungal", "mycos", "parasit", "protozo", "helmint", "babesi", "leishmani", "dirofilar", "heartworm", "rabies", "brucell", "leptospir", "anthrax", "tubercul", "foulbrood", "varroa", "chytrid", "coccidio", "distemper", "peritonitis")),
]


def classify_organ_system(name: str, definition: str, ancestor_names: set[str]) -> str:
    blob = f"{name} {definition} {' '.join(ancestor_names)}".lower()
    for system, kws in ORGAN_KEYWORDS:
        if any(kw in blob for kw in kws):
            return system
    return "Other / Multi-system"


def classify_disease_category(name: str, definition: str, ancestor_names: set[str], has_omia: bool) -> str:
    blob = f"{name} {definition} {' '.join(ancestor_names)}".lower()
    if any(k in blob for k in ("neoplasm", "cancer", "carcinoma", "sarcoma", "lymphoma", "leukemia", "melanoma", "tumor", "tumour", "mastocytoma")):
        return "Neoplastic"
    if any(k in blob for k in ("parasit", "helminth", "nematode", "cestode", "protozo", "babesi", "leishmani", "heartworm", "dirofilari", "coccidio", "varroa", "mange", "trypanosom", "toxoplasm", "giardi")):
        return "Parasitic"
    if any(k in blob for k in ("infectious", "viral", "virus", "bacteri", "fungal", "mycos", "rabies", "parvovir", "distemper", "influenza", "brucell", "leptospir", "anthrax", "tubercul", "foulbrood", "prion", "scrapie", "septicemia")):
        return "Infectious"
    if has_omia or any(k in blob for k in ("hereditary", "inherited", "genetic", "autosomal", "x-linked", "mendelian", "congenital", "familial")):
        return "Hereditary / Genetic"
    if any(k in blob for k in ("metabolic", "endocrine", "diabetes", "thyroid", "adrenal", "pituitary", "lysosomal")):
        return "Metabolic / Endocrine"
    if any(k in blob for k in ("autoimmune", "immune-mediated", "allergic", "atopic", "hypersensitivity", "immunodeficiency")):
        return "Immune-Mediated"
    if any(k in blob for k in ("degenerative", "osteoarthritis", "cardiomyopathy", "chronic kidney", "mitral valve")):
        return "Degenerative"
    if any(k in blob for k in ("poison", "toxic", "intoxication")):
        return "Toxicologic"
    return "Other"


# Core veterinary clinical concepts in MONDO's main tree (shared across animals & humans)
# plus standard clinical synonyms found in EMA/FDA/USDA/MUMS veterinary drug labels.
VET_CLINICAL_CONCEPTS: list[tuple[str, list[str], list[str]]] = [
    # (MONDO exact lower name, label trigger phrases, default species if unspecified)
    ("osteoarthritis", ["osteoarthritis", "degenerative joint disease", "musculoskeletal pain", "joint inflammation", "lameness associated with osteoarthritis"], ["Canine", "Feline", "Equine"]),
    ("atopic dermatitis", ["atopic dermatitis", "allergic dermatitis", "pruritus associated with allergic dermatitis", "flea allergy dermatitis"], ["Canine", "Feline"]),
    ("otitis externa", ["otitis externa", "ear infection", "ear canal inflammation"], ["Canine", "Feline"]),
    ("pyoderma", ["pyoderma", "superficial bacterial folliculitis", "skin and soft tissue infection", "skin infection", "bacterial skin infection", "deep pyoderma"], ["Canine", "Feline"]),
    ("diabetes mellitus", ["diabetes mellitus", "hyperglycemia", "diabetic ketoacidosis", "glycemic control"], ["Canine", "Feline"]),
    ("hyperthyroidism", ["hyperthyroidism", "feline hyperthyroidism", "thyrotoxicosis"], ["Feline"]),
    ("hypothyroidism", ["hypothyroidism", "thyroid hormone deficiency"], ["Canine"]),
    ("cushing syndrome", ["hyperadrenocorticism", "pituitary-dependent hyperadrenocorticism", "cushing's disease", "cushing disease"], ["Canine"]),
    ("addison disease", ["hypoadrenocorticism", "addison's disease", "addison disease", "mineralocorticoid deficiency"], ["Canine"]),
    ("heart failure", ["congestive heart failure", "heart failure", "mitral valve disease", "myxomatous mitral valve", "dilated cardiomyopathy"], ["Canine", "Feline"]),
    ("hypertrophic cardiomyopathy", ["hypertrophic cardiomyopathy", "feline cardiomyopathy"], ["Feline"]),
    ("hypertension", ["systemic hypertension", "arterial hypertension", "high blood pressure"], ["Feline", "Canine"]),
    ("chronic kidney disease", ["chronic kidney disease", "chronic renal insufficiency", "proteinuria associated with chronic kidney disease", "renal failure"], ["Feline", "Canine"]),
    ("urinary tract infection", ["urinary tract infection", "bacterial cystitis", "lower urinary tract infection"], ["Canine", "Feline"]),
    ("epilepsy", ["idiopathic epilepsy", "epileptic seizures", "seizure disorder", "status epilepticus", "cluster seizures"], ["Canine", "Feline"]),
    ("glaucoma", ["glaucoma", "intraocular pressure"], ["Canine", "Feline"]),
    ("keratoconjunctivitis sicca", ["keratoconjunctivitis sicca", "dry eye", "chronic superficial keratitis"], ["Canine"]),
    ("conjunctivitis", ["conjunctivitis", "bacterial conjunctivitis", "keratitis", "ocular infection"], ["Canine", "Feline", "Equine"]),
    ("periodontitis", ["periodontal disease", "periodontitis", "gingivitis", "oral infection", "dental infection"], ["Canine", "Feline"]),
    ("gastric ulcer", ["gastric ulcer", "gastroduodenal ulcer", "equine gastric ulcer syndrome", "stomach ulcer"], ["Equine", "Canine"]),
    ("dirofilariasis", ["heartworm", "dirofilaria immitis", "dirofilariasis", "heartworm disease"], ["Canine", "Feline"]),
    ("ectoparasitic infestation", ["flea infestation", "tick infestation", "fleas and ticks", "ctenocephalides", "rhipicephalus", "ixodes", "dermacentor", "amblyomma", "sarcoptic mange", "demodicosis", "demodex", "ear mites", "otodectes", "pediculosis", "lice"], ["Canine", "Feline", "Bovine", "Ovine"]),
    ("helminthiasis", ["roundworm", "hookworm", "whipworm", "tapeworm", "toxocara", "ancylostoma", "trichuris", "dipylidium", "taenia", "echinococcus", "gastrointestinal nematodes", "strongyles", "lungworm", "anthelmintic", "internal parasites"], ["Canine", "Feline", "Equine", "Bovine", "Ovine", "Porcine"]),
    ("coccidiosis", ["coccidiosis", "coccidia", "eimeria", "isospora", "cystoisospora"], ["Poultry", "Bovine", "Porcine", "Canine", "Feline"]),
    ("giardiasis", ["giardia", "giardiasis"], ["Canine", "Feline"]),
    ("babesiosis", ["babesia", "babesiosis", "piroplasmosis"], ["Canine", "Bovine", "Equine"]),
    ("leishmaniasis", ["leishmania", "leishmaniosis", "leishmaniasis"], ["Canine"]),
    ("ehrlichiosis", ["ehrlichia", "ehrlichiosis", "anaplasma", "anaplasmosis"], ["Canine", "Bovine"]),
    ("lyme disease", ["borrelia burgdorferi", "lyme disease", "lyme borreliosis"], ["Canine", "Equine"]),
    ("leptospirosis", ["leptospira", "leptospirosis"], ["Canine", "Bovine", "Porcine"]),
    ("rabies", ["rabies", "rabies virus"], ["Canine", "Feline", "Equine", "Bovine"]),
    ("canine distemper", ["canine distemper", "distemper virus"], ["Canine", "Ferret"]),
    ("parvovirus infection", ["canine parvovirus", "parvovirus", "feline panleukopenia"], ["Canine", "Feline", "Porcine"]),
    ("kennel cough", ["bordetella bronchiseptica", "canine parainfluenza", "infectious tracheobronchitis", "kennel cough"], ["Canine"]),
    ("feline leukemia", ["feline leukemia virus", "felv", "feline leukaemia"], ["Feline"]),
    ("feline immunodeficiency virus infection", ["feline immunodeficiency virus", "fiv"], ["Feline"]),
    ("feline infectious peritonitis", ["feline infectious peritonitis", "feline coronavirus"], ["Feline"]),
    ("feline viral rhinotracheitis", ["feline herpesvirus", "feline rhinotracheitis", "feline calicivirus"], ["Feline"]),
    ("mastitis", ["mastitis", "intramammary infection", "clinical mastitis", "subclinical mastitis"], ["Bovine", "Ovine", "Caprine"]),
    ("bovine respiratory disease", ["bovine respiratory disease", "mannheimia haemolytica", "pasteurella multocida", "histophilus somni", "mycoplasma bovis", "shipping fever"], ["Bovine"]),
    ("bovine viral diarrhea", ["bovine viral diarrhea", "bovine viral diarrhoea", "bvdv"], ["Bovine"]),
    ("infectious bovine rhinotracheitis", ["infectious bovine rhinotracheitis", "bovine herpesvirus", "ibr"], ["Bovine"]),
    ("swine respiratory disease", ["swine respiratory disease", "actinobacillus pleuropneumoniae", "porcine reproductive and respiratory syndrome", "prrs", "mycoplasma hyopneumoniae", "streptococcus suis", "porcine circovirus", "pcv2"], ["Porcine"]),
    ("equine influenza", ["equine influenza"], ["Equine"]),
    ("equine asthma", ["equine asthma", "recurrent airway obstruction", "inflammatory airway disease", "heaves"], ["Equine"]),
    ("tetanus", ["clostridium tetani", "tetanus"], ["Equine", "Ovine", "Bovine"]),
    ("clostridial infection", ["clostridium perfringens", "clostridium chauvoei", "blackleg", "enterotoxemia", "clostridium septicum", "clostridium novyi"], ["Bovine", "Ovine", "Caprine", "Porcine"]),
    ("salmonellosis", ["salmonella", "salmonellosis"], ["Poultry", "Bovine", "Porcine", "Equine"]),
    ("colibacillosis", ["escherichia coli", "colibacillosis", "neonatal diarrhea", "scours"], ["Bovine", "Porcine", "Poultry"]),
    ("avian influenza", ["avian influenza", "bird flu"], ["Poultry", "Avian"]),
    ("newcastle disease", ["newcastle disease"], ["Poultry", "Avian"]),
    ("marek disease", ["marek's disease", "marek disease"], ["Poultry"]),
    ("infectious bursal disease", ["infectious bursal disease", "gumboro"], ["Poultry"]),
    ("infectious bronchitis", ["infectious bronchitis"], ["Poultry"]),
    ("myxomatosis", ["myxomatosis", "myxoma virus"], ["Lagomorph"]),
    ("rabbit hemorrhagic disease", ["rabbit haemorrhagic disease", "rabbit hemorrhagic disease", "rhdv"], ["Lagomorph"]),
    ("lymphoma", ["lymphoma", "canine lymphoma", "feline lymphoma", "lymphosarcoma"], ["Canine", "Feline"]),
    ("mastocytoma", ["mast cell tumor", "mast cell tumour", "mastocytoma"], ["Canine"]),
    ("osteosarcoma", ["osteosarcoma"], ["Canine"]),
    ("melanoma", ["canine melanoma", "oral melanoma"], ["Canine"]),
    ("mammary gland neoplasm", ["mammary tumor", "mammary carcinoma", "mammary gland"], ["Canine", "Feline"]),
    ("pancreatitis", ["pancreatitis", "acute pancreatitis"], ["Canine", "Feline"]),
    ("anxiety disorder", ["separation anxiety", "noise aversion", "situational anxiety", "travel anxiety"], ["Canine", "Feline"]),
    ("ovarian cyst", ["ovarian follicular cysts", "cystic ovaries", "estrus synchronization", "ovulation induction"], ["Bovine", "Equine", "Porcine"]),
    ("foot rot", ["interdigital necrobacillosis", "foot rot", "footrot", "fusobacterium necrophorum"], ["Bovine", "Ovine"]),
    ("pinkeye", ["infectious bovine keratoconjunctivitis", "moraxella bovis", "pinkeye"], ["Bovine"]),
    ("varroosis", ["varroa destructor", "varroosis", "varroa mite"], ["Bee"]),
    ("american foulbrood", ["american foulbrood", "paenibacillus larvae"], ["Bee"]),
    ("furunculosis", ["furunculosis", "aeromonas salmonicida", "enteric septicemia of catfish", "edwardsiella ictaluri", "columnaris", "flavobacterium columnare", "streptococcosis"], ["Fish"]),
]


def parse_mondo_obo(obo_path: pathlib.Path) -> tuple[list[dict], dict[str, str]]:
    """Parse MONDO OBO file, returning nonhuman animal diseases + human disease name index."""
    terms: dict[str, dict] = {}
    cur: dict | None = None

    with obo_path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.rstrip("\n")
            if line == "[Term]":
                cur = {"id": "", "name": "", "def": "", "synonyms": [], "xrefs": [], "is_a": [], "subsets": [], "obsolete": False}
                continue
            if line.startswith("[") and line != "[Term]":
                cur = None
                continue
            if cur is None:
                continue
            if not line:
                if cur["id"].startswith("MONDO:") and not cur["obsolete"]:
                    terms[cur["id"]] = cur
                cur = None
                continue
            if line.startswith("id: "):
                cur["id"] = line[4:].strip()
            elif line.startswith("name: "):
                cur["name"] = line[6:].strip()
            elif line.startswith("def: "):
                m = re.match(r'def: "((?:[^"\\]|\\.)*)"', line)
                if m:
                    cur["def"] = m.group(1).replace('\\"', '"')
            elif line.startswith("synonym: "):
                m = re.match(r'synonym: "((?:[^"\\]|\\.)*)"', line)
                if m:
                    cur["synonyms"].append(m.group(1).replace('\\"', '"'))
            elif line.startswith("xref: "):
                cur["xrefs"].append(line[6:].split()[0].strip())
            elif line.startswith("is_a: "):
                parent = line[6:].split("!")[0].strip()
                if parent.startswith("MONDO:"):
                    cur["is_a"].append(parent)
            elif line.startswith("subset: "):
                cur["subsets"].append(line[8:].strip())
            elif line == "is_obsolete: true":
                cur["obsolete"] = True

    if cur and cur["id"].startswith("MONDO:") and not cur["obsolete"]:
        terms[cur["id"]] = cur

    # Build child adjacency for fast BFS from MONDO:0005583 (nonhuman animal disease)
    children: dict[str, list[str]] = collections.defaultdict(list)
    for tid, t in terms.items():
        for p in t["is_a"]:
            children[p].append(tid)

    nonhuman_ids: set[str] = set()
    queue = collections.deque(["MONDO:0005583"])
    while queue:
        nid = queue.popleft()
        if nid in nonhuman_ids:
            continue
        nonhuman_ids.add(nid)
        for ch in children.get(nid, []):
            queue.append(ch)

    # Also find zoonotic disease subtree if present (MONDO:0005560 or subset/name)
    zoonotic_ids: set[str] = set()
    z_roots = [tid for tid, t in terms.items() if "zoonotic" in t["name"].lower() or "zoonosis" in t["name"].lower()]
    zq = collections.deque(z_roots)
    while zq:
        zid = zq.popleft()
        if zid in zoonotic_ids:
            continue
        zoonotic_ids.add(zid)
        for ch in children.get(zid, []):
            zq.append(ch)

    # Build human disease name index (terms NOT under nonhuman animal disease)
    human_name_to_id: dict[str, str] = {}
    for tid, t in terms.items():
        if tid not in nonhuman_ids and t["name"]:
            human_name_to_id[t["name"].lower()] = tid

    # Collect animal-relevant MONDO terms:
    # 1) All descendants of MONDO:0005583 (excluding the root itself)
    # 2) Any term with an OMIA: xref
    # 3) Any term matching WOAH listed diseases or landmark veterinary guidelines
    woah_names = {w[0].lower(): w for w in WOAH_LISTED_DISEASES}
    guideline_keys = {g["disease_match"].lower() for g in CLINICAL_GUIDELINE_LINKS}
    vet_clinical_names = {c[0].lower(): c for c in VET_CLINICAL_CONCEPTS}

    selected_ids: set[str] = set(nonhuman_ids) - {"MONDO:0005583"}
    for tid, t in terms.items():
        if any(x.startswith("OMIA:") for x in t["xrefs"]):
            selected_ids.add(tid)
        low_name = t["name"].lower()
        if low_name in woah_names or low_name in vet_clinical_names or any(gk in low_name for gk in guideline_keys):
            if low_name in woah_names or low_name in vet_clinical_names or low_name in guideline_keys or any(
                low_name.startswith(pref + " ") for pref in ("canine", "feline", "equine", "bovine", "porcine", "avian", "ovine", "caprine")
            ):
                selected_ids.add(tid)

    # Helper to gather up to 2 levels of ancestor names for classification
    def get_ancestors(tid: str) -> set[str]:
        out = set()
        frontier = list(terms.get(tid, {}).get("is_a", []))
        for _ in range(3):
            nxt = []
            for p in frontier:
                if p in terms and terms[p]["name"] not in out:
                    out.add(terms[p]["name"])
                    nxt.extend(terms[p]["is_a"])
            frontier = nxt
        return out

    species_prefix_re = re.compile(
        r"^(?:canine|feline|equine|bovine|porcine|ovine|caprine|avian|poultry|rabbit|lagomorph|ferret|rodent|fish|bee|honeybee|animal)\s+",
        re.I,
    )

    diseases = []
    for tid in sorted(selected_ids):
        t = terms.get(tid)
        if not t or not t["name"]:
            continue
        name = t["name"]
        definition = scrub_safety(t["def"])
        omia_ids = sorted({x for x in t["xrefs"] if x.startswith("OMIA:")})
        omim_ids = sorted({x for x in t["xrefs"] if x.startswith("OMIM:")})
        icd_ids = sorted({x for x in t["xrefs"] if x.startswith(("ICD10", "ICD11"))})
        venom_ids = sorted({x for x in t["xrefs"] if x.upper().startswith("VENOM:")})
        anc_names = get_ancestors(tid)

        # Infer species from name + definition + synonyms
        sp_list = extract_species(f"{name} {' '.join(t['synonyms'][:5])} {definition[:250]}")

        # Check WOAH match
        low_name = name.lower()
        woah_info = None
        for wname, (w_key, w_species, w_zoonotic, w_group) in ((w[0], w) for w in WOAH_LISTED_DISEASES):
            if low_name == wname or wname in low_name:
                woah_info = (w_key, w_species, w_zoonotic, w_group)
                for ws in w_species:
                    if ws not in sp_list:
                        sp_list.append(ws)
                break

        # Check clinical concept default species
        if low_name in vet_clinical_names:
            for cs in vet_clinical_names[low_name][2]:
                if cs not in sp_list:
                    sp_list.append(cs)

        if not sp_list:
            sp_list = ["Other"]

        # Comparative human MONDO analogue
        human_analogue = None
        if tid not in nonhuman_ids:
            # Shared disease concept (e.g., rabies, anthrax, canine/human equivalent)
            human_analogue = {"id": tid, "name": name, "relation": "shared_concept"}
        else:
            # Check non-animal parent first
            for p in t["is_a"]:
                if p in terms and p not in nonhuman_ids and p != "MONDO:0000001":
                    human_analogue = {"id": p, "name": terms[p]["name"], "relation": "parent_homolog"}
                    break
            if not human_analogue:
                stripped = species_prefix_re.sub("", low_name).strip()
                if stripped in human_name_to_id:
                    hid = human_name_to_id[stripped]
                    human_analogue = {"id": hid, "name": terms[hid]["name"], "relation": "name_homolog"}

        is_zoonotic = (tid in zoonotic_ids) or bool(woah_info and woah_info[2]) or ("zoono" in definition.lower())
        organ = classify_organ_system(name, definition, anc_names)
        category = classify_disease_category(name, definition, anc_names, bool(omia_ids))

        diseases.append({
            "id": tid,
            "name": name,
            "definition": definition[:360],
            "synonyms": t["synonyms"][:6],
            "organ_system": organ,
            "category": category,
            "species": sp_list,
            "omia_ids": omia_ids,
            "omim_ids": omim_ids,
            "icd_ids": icd_ids[:4],
            "venom_ref_count": len(venom_ids),
            "is_zoonotic": is_zoonotic,
            "woah_listed": bool(woah_info),
            "woah_group": woah_info[3] if woah_info else None,
            "human_analogue": human_analogue,
            "mondo_url": f"https://monarchinitiative.org/{tid}",
        })

    return diseases, human_name_to_id


# ---------------------------------------------------------------------------
# 2. Parse Regulatory Registries (US, EU, UK)
# ---------------------------------------------------------------------------
class SimpleHTMLTableParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._cur_table: list[list[str]] = []
        self._cur_row: list[str] = []
        self._cur_cell: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t == "table":
            self._in_table = True
            self._cur_table = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._cur_row = []
        elif t in ("td", "th") and self._in_row:
            self._in_cell = True
            self._cur_cell = []
        elif t in ("br", "p", "div", "li") and self._in_cell:
            self._cur_cell.append(" | ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("td", "th") and self._in_cell:
            self._in_cell = False
            raw_cell = "".join(self._cur_cell)
            parts = [re.sub(r"\s+", " ", p).strip() for p in raw_cell.split(" | ")]
            self._cur_row.append(" | ".join(p for p in parts if p))
        elif t == "tr" and self._in_row:
            self._in_row = False
            if any(c for c in self._cur_row):
                self._cur_table.append(self._cur_row)
        elif t == "table" and self._in_table:
            self._in_table = False
            if self._cur_table:
                self.tables.append(self._cur_table)

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._cur_cell.append(data)


def parse_ema_veterinary(path: pathlib.Path) -> tuple[list[dict], set[str]]:
    if not path.exists():
        return [], set()
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw.get("data", []) if isinstance(raw, dict) else raw
    records = []
    human_substances: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        cat = str(row.get("category") or "").strip().lower()
        sub = str(row.get("active_substance") or row.get("international_non_proprietary_name_common_name") or "").strip()
        if cat == "human":
            for s in split_substances(sub):
                human_substances.add(s)
            continue
        if cat != "veterinary":
            continue
        sp_raw = str(row.get("species_veterinary") or "")
        ind = scrub_safety(row.get("therapeutic_indication") or "")
        species = extract_species(f"{sp_raw} {ind[:120]}") or ["Other"]
        status = str(row.get("medicine_status") or "Authorised").strip()
        is_cond = str(row.get("conditional_approval") or "").lower() == "yes" or str(row.get("exceptional_circumstances") or "").lower() == "yes"
        records.append({
            "id": str(row.get("ema_product_number") or f"EMA-{len(records)}"),
            "jurisdiction": "EU",
            "authority": "EMA",
            "catalog": "EMA Centrally Authorised",
            "product_name": str(row.get("name_of_medicine") or "").strip(),
            "active_substance_raw": sub,
            "substances": split_substances(sub),
            "species": species,
            "species_raw": sp_raw,
            "status": status,
            "is_active": status.lower() in {"authorised", "opinion"},
            "is_mums_or_conditional": is_cond,
            "atcvet": str(row.get("atcvet_code_veterinary") or "").strip(),
            "therapeutic_group": str(row.get("pharmacotherapeutic_group_veterinary") or "").strip(),
            "indication": ind[:320],
            "sponsor": str(row.get("marketing_authorisation_developer_applicant_holder") or "").strip(),
            "auth_date": str(row.get("marketing_authorisation_date") or "").strip(),
            "updated_date": str(row.get("last_updated_date") or "").strip(),
            "url": str(row.get("medicine_url") or "https://www.ema.europa.eu/en/medicines").strip(),
            "modality": infer_modality(sub or str(row.get("name_of_medicine") or ""), str(row.get("pharmacotherapeutic_group_veterinary") or "")),
        })
    return records, human_substances


def parse_uk_vmd(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    records = []
    tree = ET.parse(path)
    root = tree.getroot()
    for elem in root:
        tag = elem.tag
        if tag not in ("CurrentAuthorisedProducts", "ExpiredProducts", "SuspendedProducts"):
            continue
        def txt(field: str) -> str:
            node = elem.find(field)
            return (node.text or "").strip() if node is not None else ""

        vmd_no = txt("VMDProductNo")
        name = txt("Name")
        sub = txt("ActiveSubstances")
        sp_raw = txt("TargetSpecies")
        group = txt("TherapeuticGroup")
        status = "Authorised" if tag == "CurrentAuthorisedProducts" else ("Suspended" if tag == "SuspendedProducts" else "Expired")
        species = extract_species(f"{sp_raw} {name}") or ["Other"]
        spc_url = txt("SPC_Link") or f"https://www.vmd.defra.gov.uk/ProductInformationDatabase/product/{vmd_no}"
        records.append({
            "id": f"UK-VMD-{vmd_no or len(records)}",
            "jurisdiction": "UK",
            "authority": "UK VMD",
            "catalog": "UK VMD PID",
            "product_name": name,
            "active_substance_raw": sub,
            "substances": split_substances(sub),
            "species": species,
            "species_raw": sp_raw,
            "status": status,
            "is_active": status == "Authorised",
            "is_mums_or_conditional": False,
            "atcvet": "",
            "therapeutic_group": group,
            "indication": scrub_safety(group),
            "sponsor": txt("MAHolder"),
            "auth_date": txt("DateOfIssue"),
            "updated_date": "",
            "dispensing": txt("DistributionCategory"),
            "territory": txt("Territory"),
            "url": spc_url,
            "modality": infer_modality(f"{name} {sub}", group),
        })
    return records


def parse_usda_cvb(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    records = []
    text = path.read_text(encoding="utf-8-sig", errors="ignore")
    reader = csv.DictReader(io.StringIO(text))
    for i, row in enumerate(reader):
        code_html = row.get("Product Code:") or ""
        m_url = re.search(r'href="([^"]+)"', code_html)
        code = re.sub(r"<[^>]+>", "", code_html).strip()
        sp_raw = (row.get("Animal Species") or "").strip()
        true_name = scrub_safety(row.get("Product True Name") or "")
        agents = scrub_safety(row.get("Agent(s):") or "")
        trade = scrub_safety(row.get("Trade Name(s):") or "")
        sponsor = scrub_safety(row.get("Establishment Name") or "")
        species = extract_species(f"{sp_raw} {true_name}") or ["Other"]
        sub_key = normalize_substance(agents or true_name)
        records.append({
            "id": f"USDA-CVB-{code or i}",
            "jurisdiction": "US",
            "authority": "USDA APHIS CVB",
            "catalog": "USDA CVB Biologics",
            "product_name": trade or true_name,
            "active_substance_raw": agents or true_name,
            "substances": [sub_key[:120]] if sub_key else [],
            "species": species,
            "species_raw": sp_raw,
            "status": "Licensed",
            "is_active": True,
            "is_mums_or_conditional": False,
            "atcvet": "",
            "therapeutic_group": "Veterinary Biologic / Vaccine",
            "indication": true_name[:280],
            "sponsor": sponsor,
            "auth_date": "",
            "updated_date": "",
            "url": m_url.group(1) if m_url else "https://www.aphis.usda.gov/veterinary-biologics/licensed-products",
            "modality": "Biologic / Vaccine",
        })
    return records


def parse_fda_mums_html(path: pathlib.Path, catalog: str, prefix: str, default_url: str) -> list[dict]:
    if not path.exists():
        return []
    parser = SimpleHTMLTableParser()
    parser.feed(path.read_text(encoding="utf-8", errors="ignore"))
    records = []
    for table in parser.tables:
        if len(table) < 2:
            continue
        headers = [h.lower() for h in table[0]]
        if not any(k in " ".join(headers) for k in ("drug", "species", "mif", "sponsor", "indication", "use", "established")):
            continue
        for idx, row in enumerate(table[1:]):
            if len(row) < 2:
                continue
            cell_map = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}
            # Find columns heuristically
            def pick(*keys: str) -> str:
                for k in keys:
                    for h, v in cell_map.items():
                        if k in h and v:
                            return v
                return ""

            raw_drug = pick("proprietary", "trade", "established", "drug", "active") or row[0]
            drug_parts = [p.strip() for p in raw_drug.split(" | ") if p.strip()]
            sub = drug_parts[0] if drug_parts else raw_drug
            prod = drug_parts[1] if len(drug_parts) > 1 else sub
            sp_raw = pick("species", "intended", "indication") or " ".join(row)
            ind = scrub_safety(pick("indication", "intended", "use") or "")
            sponsor = pick("sponsor", "holder").split(" | ")[0]
            mif = pick("mif", "index", "number") or f"{prefix}-{len(records) + 1}"
            date_val = pick("date")
            species = extract_species(f"{sp_raw} {ind}") or ["Other"]
            records.append({
                "id": f"US-{prefix}-{re.sub(r'[^A-Za-z0-9_-]', '', mif)[:24] or idx}",
                "jurisdiction": "US",
                "authority": "FDA CVM",
                "catalog": catalog,
                "product_name": scrub_safety(prod),
                "active_substance_raw": scrub_safety(sub),
                "substances": split_substances(sub),
                "species": species,
                "species_raw": scrub_safety(sp_raw)[:140],
                "status": "Indexed" if prefix == "MUMS-IDX" else "MUMS Designated",
                "is_active": True,
                "is_mums_or_conditional": True,
                "atcvet": "",
                "therapeutic_group": catalog,
                "indication": ind[:300],
                "sponsor": scrub_safety(sponsor),
                "auth_date": date_val,
                "updated_date": "",
                "url": default_url,
                "modality": infer_modality(sub, catalog),
            })
    return records


def parse_fda_greenbook(path: pathlib.Path) -> list[dict]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(rows, list):
        return []
    records = []
    for i, row in enumerate(rows):
        app_no = str(row.get("applicationNumber") or i)
        app_type = str(row.get("applicationTypeCode") or "NADA")
        prod = str(row.get("proprietaryName") or "").strip()
        sub = str(row.get("activeIngredientName") or "").strip()
        sp_raw = str(row.get("speciesName") or "")
        ind = scrub_safety(row.get("indication") or "")
        status = str(row.get("applicationStatusValue") or "Approved")
        species = extract_species(f"{sp_raw} {ind}") or ["Other"]
        records.append({
            "id": f"US-FDA-{app_no}",
            "jurisdiction": "US",
            "authority": "FDA CVM",
            "catalog": f"FDA Green Book ({app_type})",
            "product_name": prod or sub,
            "active_substance_raw": sub,
            "substances": split_substances(sub),
            "species": species,
            "species_raw": sp_raw,
            "status": status,
            "is_active": "approved" in status.lower() or "conditional" in status.lower(),
            "is_mums_or_conditional": "cnada" in app_type.lower() or "conditional" in status.lower(),
            "atcvet": "",
            "therapeutic_group": str(row.get("doseFormName") or ""),
            "indication": ind[:320],
            "sponsor": str(row.get("sponsorName") or ""),
            "auth_date": str(row.get("approvalDate") or ""),
            "updated_date": "",
            "url": f"https://animaldrugsatfda.fda.gov/adafda/views/#/home/previewsearch/{app_no}",
            "modality": infer_modality(f"{prod} {sub}"),
        })
    return records


def parse_dailymed_animal_spls(list_path: pathlib.Path, details_path: pathlib.Path) -> tuple[list[dict], dict[str, str]]:
    if not list_path.exists():
        return [], {}
    data = json.loads(list_path.read_text(encoding="utf-8"))
    details_by_setid: dict[str, dict] = {}
    if details_path.exists():
        det_data = json.loads(details_path.read_text(encoding="utf-8"))
        for d in det_data.get("records", []):
            details_by_setid[d["setid"]] = d

    records = []
    unii_by_sub: dict[str, str] = {}
    for row in data.get("records", []):
        title = scrub_safety(row.get("title") or "")
        sid = row.get("setid") or ""
        det = details_by_setid.get(sid)
        sponsor = ""
        m_sp = re.search(r"\[([^\]]+)\]\s*$", title)
        if m_sp:
            sponsor = m_sp.group(1).strip()
            prod = title[: m_sp.start()].strip()
        else:
            prod = title

        approvals = det.get("approvals", []) if det else []
        moieties = det.get("moieties", []) if det else []
        ind_text = scrub_safety(det.get("indication", "")) if det else ""

        if moieties:
            sub_raw = "; ".join(m["name"] for m in moieties if m.get("name"))
            subs = []
            for m in moieties:
                norm = normalize_substance(m.get("name", ""))
                if norm and len(norm) >= 3:
                    if norm not in subs:
                        subs.append(norm)
                    if m.get("unii") and norm not in unii_by_sub:
                        unii_by_sub[norm] = m["unii"]
        else:
            m_par = re.search(r"\(([^)]+)\)", prod)
            sub_raw = m_par.group(1).strip() if m_par else prod
            subs = split_substances(sub_raw)[:4]

        species = extract_species(f"{prod} {ind_text}") or ["Other"]
        app_label = approvals[0] if approvals else f"DM-{sid[:10]}"
        is_cond = any(a.upper().startswith("CNADA") for a in approvals)
        catalog_name = (
            f"FDA NADA/ANADA ({row.get('label_type', 'Animal Rx')})"
            if approvals
            else f"DailyMed {row.get('label_type', 'Animal Drug')}"
        )
        records.append({
            "id": f"US-{app_label}-{sid[:6]}" if approvals else f"US-DM-{sid[:12]}",
            "jurisdiction": "US",
            "authority": "FDA CVM / DailyMed" if approvals else "FDA / NLM DailyMed",
            "catalog": catalog_name,
            "product_name": prod[:140],
            "active_substance_raw": sub_raw[:160],
            "substances": subs,
            "species": species,
            "species_raw": ", ".join(species) if species != ["Other"] else "See SPL label",
            "status": "FDA Approved" if approvals else "Active Label",
            "is_active": True,
            "is_mums_or_conditional": is_cond,
            "atcvet": "",
            "therapeutic_group": row.get("label_type", "Animal Drug"),
            "indication": ind_text[:320],
            "sponsor": sponsor,
            "auth_date": "",
            "updated_date": row.get("published_date", ""),
            "url": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={sid}",
            "modality": infer_modality(f"{prod} {sub_raw} {ind_text[:100]}"),
        })
    return records, unii_by_sub


def parse_orange_book_ingredients(path: pathlib.Path) -> set[str]:
    if not path.exists():
        return set()
    ingredients: set[str] = set()
    with zipfile.ZipFile(path) as zf:
        for name in zf.namelist():
            if name.lower().endswith("products.txt"):
                text = zf.read(name).decode("utf-8", errors="ignore")
                for line in text.splitlines()[1:]:
                    parts = line.split("~")
                    if parts:
                        for sub in split_substances(parts[0]):
                            ingredients.add(sub)
    return ingredients


def parse_ecfr_530_prohibitions(path: pathlib.Path) -> dict[str, str]:
    """Extract substances referenced in 21 CFR §530.41 (Drugs prohibited for extralabel use in food animals)."""
    prohibited: dict[str, str] = {}
    if not path.exists():
        return prohibited
    text = path.read_text(encoding="utf-8", errors="ignore")
    # Isolate §530.41 block
    m = re.search(r"530\.41.*?(?=<DIV8|$)", text, re.S)
    block = re.sub(r"<[^>]+>", " ", m.group(0) if m else text).lower()
    known_530 = [
        ("chloramphenicol", "21 CFR 530.41(a)(1) — Prohibited in all food-producing animals"),
        ("clenbuterol", "21 CFR 530.41(a)(2) — Prohibited in all food-producing animals"),
        ("diethylstilbestrol", "21 CFR 530.41(a)(3) — Prohibited in all food-producing animals"),
        ("dimetridazole", "21 CFR 530.41(a)(4) — Prohibited in all food-producing animals"),
        ("ipronidazole", "21 CFR 530.41(a)(5) — Prohibited in all food-producing animals"),
        ("metronidazole", "21 CFR 530.41(a)(6) — Nitroimidazoles prohibited in all food-producing animals"),
        ("furazolidone", "21 CFR 530.41(a)(7) — Nitrofurans prohibited in all food-producing animals"),
        ("nitrofurazone", "21 CFR 530.41(a)(8) — Nitrofurans prohibited in all food-producing animals"),
        ("enrofloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("marbofloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("danofloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("ciprofloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("orbifloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("pradofloxacin", "21 CFR 530.41(a)(10) — Fluoroquinolones prohibited for extralabel use in food-producing animals"),
        ("vancomycin", "21 CFR 530.41(a)(11) — Glycopeptides prohibited for extralabel use in food-producing animals"),
        ("phenylbutazone", "21 CFR 530.41(a)(12) — Prohibited in female dairy cattle >=20 months of age"),
        ("ceftiofur", "21 CFR 530.41(a)(13) — Cephalosporins restricted for extralabel use in major food species"),
        ("cefovecin", "21 CFR 530.41(a)(13) — Cephalosporins restricted for extralabel use in major food species"),
        ("cefpodoxime", "21 CFR 530.41(a)(13) — Cephalosporins restricted for extralabel use in major food species"),
        ("cephalexin", "21 CFR 530.41(a)(13) — Cephalosporins restricted for extralabel use in major food species"),
        ("sulfamethoxazole", "21 CFR 530.41(a)(9) — Sulfonamides prohibited in lactating dairy cattle (except approved uses)"),
        ("sulfadimethoxine", "21 CFR 530.41(a)(9) — Sulfonamides restricted in lactating dairy cattle"),
        ("amantadine", "21 CFR 530.41(c) — Adamantanes prohibited in poultry"),
        ("oseltamivir", "21 CFR 530.41(c) — Neuraminidase inhibitors prohibited in poultry"),
        ("gentian violet", "21 CFR 530.41(b) — Prohibited in food-producing animals"),
    ]
    for drug, citation in known_530:
        if drug in block or any(cls in block for cls in ("fluoroquinolone", "cephalosporin", "nitroimidazole", "glycopeptide", "sulfonamide")):
            prohibited[drug] = citation
    return prohibited


def parse_openfda_counts(species_path: pathlib.Path, ing_path: pathlib.Path) -> tuple[dict[str, int], dict[str, int]]:
    sp_counts: dict[str, int] = collections.defaultdict(int)
    ing_counts: dict[str, int] = collections.defaultdict(int)
    if species_path.exists():
        data = json.loads(species_path.read_text(encoding="utf-8"))
        for r in data.get("results", []):
            term = r.get("term", "")
            cnt = int(r.get("count", 0))
            if term.lower() == "human":
                continue
            matched = extract_species(term)
            if matched:
                sp_counts[matched[0]] += cnt
            else:
                sp_counts["Other"] += cnt
    if ing_path.exists():
        data = json.loads(ing_path.read_text(encoding="utf-8"))
        for r in data.get("results", []):
            norm = normalize_substance(r.get("term", ""))
            if norm:
                ing_counts[norm] += int(r.get("count", 0))
    return dict(sp_counts), dict(ing_counts)


# ---------------------------------------------------------------------------
# 3. Main Build Orchestrator
# ---------------------------------------------------------------------------
def main() -> int:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    built_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"sources": [], "reference_sources": []}

    print("1. Parsing MONDO Disease Ontology...", flush=True)
    mondo_path = CACHE_DIR / "mondo" / "mondo.obo"
    if not mondo_path.exists():
        print("ERROR: mondo.obo missing — run fetch_sources.py first")
        return 1
    diseases, _human_name_map = parse_mondo_obo(mondo_path)
    print(f"   Parsed {len(diseases):,} animal-relevant MONDO disease concepts.", flush=True)

    print("2. Parsing US, EU, and UK regulatory registries...", flush=True)
    ema_records, ema_human_subs = parse_ema_veterinary(CACHE_DIR / "eu" / "ema_medicines.json")
    vmd_records = parse_uk_vmd(CACHE_DIR / "uk" / "vmd_pid.xml")
    cvb_records = parse_usda_cvb(CACHE_DIR / "us" / "usda_cvb_product_summaries.csv")
    mums_idx_records = parse_fda_mums_html(
        CACHE_DIR / "us" / "fda_mums_index.html",
        "FDA MUMS Index",
        "MUMS-IDX",
        "https://www.fda.gov/animal-veterinary/minor-useminor-species/index-legally-marketed-unapproved-new-animal-drugs-minor-species",
    )
    mums_desig_records = parse_fda_mums_html(
        CACHE_DIR / "us" / "fda_mums_designations.html",
        "FDA MUMS Designations",
        "MUMS-DESIG",
        "https://www.fda.gov/animal-veterinary/minor-useminor-species/designations-list",
    )
    gb_records = parse_fda_greenbook(CACHE_DIR / "us" / "fda_greenbook.json")
    dm_records, unii_by_sub = parse_dailymed_animal_spls(
        CACHE_DIR / "us" / "dailymed_animal_spls.json",
        CACHE_DIR / "us" / "dailymed_animal_rx_details.json",
    )
    orange_human_subs = parse_orange_book_ingredients(CACHE_DIR / "us" / "fda_orangebook.zip")
    human_approved_subs = orange_human_subs | ema_human_subs
    ecfr_530 = parse_ecfr_530_prohibitions(CACHE_DIR / "us" / "ecfr_title21_part530.xml")
    openfda_sp, openfda_ing = parse_openfda_counts(
        CACHE_DIR / "us" / "openfda_vet_species.json",
        CACHE_DIR / "us" / "openfda_vet_ingredients.json",
    )

    all_reg = ema_records + vmd_records + cvb_records + mums_idx_records + mums_desig_records + gb_records + dm_records
    print(
        f"   Regulatory records: EMA={len(ema_records)} | UK VMD={len(vmd_records)} | "
        f"USDA CVB={len(cvb_records)} | FDA MUMS={len(mums_idx_records)+len(mums_desig_records)} | "
        f"FDA GB={len(gb_records)} | DailyMed={len(dm_records)} | Total={len(all_reg):,}",
        flush=True,
    )

    # Ensure key guideline/WOAH diseases exist if MONDO lacked an exact entry
    existing_disease_names = {d["name"].lower(): d for d in diseases}
    for gl in CLINICAL_GUIDELINE_LINKS:
        if not any(gl["disease_match"] in nm for nm in existing_disease_names):
            did = f"OVDA:{re.sub(r'[^A-Z0-9]+', '_', gl['disease_match'].upper()).strip('_')[:28]}"
            entry = {
                "id": did,
                "name": gl["disease_label"],
                "definition": f"Clinical veterinary syndrome indexed via {gl['guideline']}.",
                "synonyms": [gl["disease_match"]],
                "organ_system": classify_organ_system(gl["disease_label"], "", set()),
                "category": classify_disease_category(gl["disease_label"], "", set(), False),
                "species": [gl["species"]],
                "omia_ids": [],
                "omim_ids": [],
                "icd_ids": [],
                "venom_ref_count": 0,
                "is_zoonotic": False,
                "woah_listed": False,
                "woah_group": None,
                "human_analogue": None,
                "mondo_url": gl["url"],
            }
            diseases.append(entry)
            existing_disease_names[entry["name"].lower()] = entry

    print("3. Resolving canonical therapeutic entities & species-jurisdiction matrix...", flush=True)
    wsava_map = {normalize_substance(item[0]): item for item in WSAVA_ESSENTIAL_MEDICINES}
    therapeutics_map: dict[str, dict] = {}

    def ensure_therapeutic(sub_norm: str, display_name: str | None = None, modality: str = "Small molecule") -> dict:
        if sub_norm not in therapeutics_map:
            steward = ANTIMICROBIAL_STEWARDSHIP.get(sub_norm)
            wsava = wsava_map.get(sub_norm)
            therapeutics_map[sub_norm] = {
                "id": f"OVT:{re.sub(r'[^a-z0-9]+', '-', sub_norm).strip('-')[:48]}",
                "name": (display_name or sub_norm).strip(),
                "norm_key": sub_norm,
                "unii": unii_by_sub.get(sub_norm),
                "modality": modality,
                "brands": set(),
                "atcvet_codes": set(),
                "jurisdictions": set(),
                "active_jurisdictions": set(),
                "species_jurisdictions": collections.defaultdict(set),
                "species_active_jurisdictions": collections.defaultdict(set),
                "record_count": 0,
                "active_record_count": 0,
                "has_mums_or_conditional": False,
                "human_approved": sub_norm in human_approved_subs,
                "wsava_tier": wsava[2] if wsava else None,
                "wsava_category": wsava[1] if wsava else None,
                "wsava_species": wsava[3] if wsava else [],
                "antimicrobial_class": steward[0] if steward else None,
                "antimicrobial_note": steward[1] if steward else None,
                "us_food_animal_prohibition": ecfr_530.get(sub_norm),
                "openfda_ae_reports": openfda_ing.get(sub_norm, 0),
                "sample_records": [],
                "linked_diseases": {},
            }
        return therapeutics_map[sub_norm]

    # Seed WSAVA essential medicines & guideline therapeutics so extralabel human drugs appear even if unapproved in vet registries
    for item in WSAVA_ESSENTIAL_MEDICINES:
        norm = normalize_substance(item[0])
        t = ensure_therapeutic(norm, display_name=item[0].title(), modality=infer_modality(item[0], item[1]))
        for sp in item[3]:
            t["species_jurisdictions"][sp].add("WSAVA-Ref")

    for gl in CLINICAL_GUIDELINE_LINKS:
        for drug in gl["therapeutics"]:
            norm = normalize_substance(drug)
            ensure_therapeutic(norm, display_name=drug.title(), modality=infer_modality(drug))

    # Populate from ALL regulatory records
    for rec in all_reg:
        subs = rec.get("substances") or []
        if not subs:
            continue
        for s in subs:
            if len(s) < 3 or s.isdigit():
                continue
            t = ensure_therapeutic(s, display_name=s.title(), modality=rec["modality"])
            if rec["product_name"]:
                t["brands"].add(rec["product_name"])
            if rec.get("atcvet"):
                t["atcvet_codes"].add(rec["atcvet"])
            t["jurisdictions"].add(rec["jurisdiction"])
            if rec["is_active"]:
                t["active_jurisdictions"].add(rec["jurisdiction"])
                t["active_record_count"] += 1
            t["record_count"] += 1
            if rec["is_mums_or_conditional"]:
                t["has_mums_or_conditional"] = True
            for sp in rec["species"]:
                t["species_jurisdictions"][sp].add(rec["jurisdiction"])
                if rec["is_active"]:
                    t["species_active_jurisdictions"][sp].add(rec["jurisdiction"])
            if len(t["sample_records"]) < 8:
                t["sample_records"].append({
                    "id": rec["id"],
                    "product_name": rec["product_name"],
                    "jurisdiction": rec["jurisdiction"],
                    "authority": rec["authority"],
                    "status": rec["status"],
                    "species": rec["species"],
                    "url": rec["url"],
                })

    print(f"   Resolved {len(therapeutics_map):,} canonical therapeutic entities.", flush=True)

    print("4. Linking therapeutics <-> diseases <-> species (high-precision matching)...", flush=True)
    # Build inverted phrase index from MONDO diseases (length >= 6 chars to prevent false positives)
    STOP_PHRASES = {
        "disease", "syndrome", "disorder", "infection", "cancer", "tumor", "pain",
        "injury", "lesion", "inflammation", "allergy", "deficiency", "anomaly",
        "condition", "abnormality", "neoplasm", "animal disease", "canine disease",
        "feline disease", "equine disease", "bovine disease", "viral disease",
        "bacterial disease", "fungal disease", "parasitic disease",
    }
    disease_by_id = {d["id"]: d for d in diseases}
    disease_terms: list[tuple[str, str, set[str]]] = []
    seen_phrases: set[tuple[str, str]] = set()
    for d in diseases:
        cands = [d["name"]] + d.get("synonyms", [])[:3]
        sp_set = set(d["species"])
        for c in cands:
            low = c.lower().strip()
            if len(low) >= 7 and low not in STOP_PHRASES and (low, d["id"]) not in seen_phrases:
                seen_phrases.add((low, d["id"]))
                disease_terms.append((low, d["id"], sp_set))
            # Also index stripped species prefix ("canine atopic dermatitis" -> "atopic dermatitis")
            stripped = re.sub(r"^(?:canine|feline|equine|bovine|porcine|ovine|caprine|avian)\s+", "", low).strip()
            if stripped != low and len(stripped) >= 9 and stripped not in STOP_PHRASES and (stripped, d["id"]) not in seen_phrases:
                seen_phrases.add((stripped, d["id"]))
                disease_terms.append((stripped, d["id"], sp_set))

    # Also seed veterinary clinical trigger phrases -> canonical MONDO IDs
    name_to_did = {d["name"].lower(): d["id"] for d in diseases}
    for mondo_name, triggers, default_sp in VET_CLINICAL_CONCEPTS:
        did = name_to_did.get(mondo_name.lower())
        if not did:
            # Create clean OVDA clinical syndrome entry if MONDO uses a different label
            did = f"OVDA:{re.sub(r'[^A-Z0-9]+', '_', mondo_name.upper()).strip('_')[:28]}"
            entry = {
                "id": did,
                "name": mondo_name.title(),
                "definition": f"Veterinary clinical condition indexed across US, EU, and UK regulatory labels.",
                "synonyms": triggers[:5],
                "organ_system": classify_organ_system(mondo_name, " ".join(triggers), set()),
                "category": classify_disease_category(mondo_name, " ".join(triggers), set(), False),
                "species": list(default_sp),
                "omia_ids": [],
                "omim_ids": [],
                "icd_ids": [],
                "venom_ref_count": 0,
                "is_zoonotic": mondo_name in {"rabies", "leptospirosis", "lyme disease", "giardiasis", "leishmaniasis", "salmonellosis", "avian influenza"},
                "woah_listed": any(w[0] == mondo_name for w in WOAH_LISTED_DISEASES),
                "woah_group": None,
                "human_analogue": None,
                "mondo_url": "https://monarchinitiative.org/",
            }
            diseases.append(entry)
            disease_by_id[did] = entry
            name_to_did[mondo_name.lower()] = did
        sp_set = set(disease_by_id[did]["species"]) | set(default_sp)
        for trig in triggers:
            tl = trig.lower().strip()
            if len(tl) >= 4 and (tl, did) not in seen_phrases:
                seen_phrases.add((tl, did))
                disease_terms.append((tl, did, sp_set))

    # Build fast token-based lookup (index by longest rare word in phrase)
    token_to_phrases: dict[str, list[tuple[str, str, set[str]]]] = collections.defaultdict(list)
    COMMON_WORDS = {"disease", "syndrome", "disorder", "infection", "canine", "feline", "equine", "bovine", "porcine", "chronic", "acute", "primary", "secondary", "congenital", "inherited", "hereditary", "idiopathic", "systemic", "severe", "generalized", "type", "with", "without", "from", "associated"}
    for phrase, did, sp_set in disease_terms:
        words = [w for w in re.findall(r"[a-z]{4,}", phrase) if w not in COMMON_WORDS]
        if not words:
            continue
        anchor = max(words, key=len)
        token_to_phrases[anchor].append((phrase, did, sp_set))

    # Track edges: (disease_id, therapeutic_norm, species) -> link metadata
    links: dict[tuple[str, str, str], dict] = {}
    disease_links: dict[str, list[dict]] = collections.defaultdict(list)

    def add_link(did: str, t_norm: str, sp: str, tier: str, source_label: str, url: str, jurisdiction: str) -> None:
        key = (did, t_norm, sp)
        tier_rank = {"1_approved": 1, "2_mums_conditional": 2, "3_guideline_extralabel": 3, "4_literature": 4}
        if key not in links:
            links[key] = {
                "disease_id": did,
                "therapeutic_key": t_norm,
                "species": sp,
                "evidence_tier": tier,
                "jurisdictions": set(),
                "sources": [],
            }
        cur = links[key]
        if tier_rank.get(tier, 9) < tier_rank.get(cur["evidence_tier"], 9):
            cur["evidence_tier"] = tier
        if jurisdiction:
            cur["jurisdictions"].add(jurisdiction)
        if len(cur["sources"]) < 4 and not any(s["label"] == source_label for s in cur["sources"]):
            cur["sources"].append({"label": source_label, "url": url})

    # A) Match regulatory records with rich indications (EMA, FDA MUMS, USDA CVB, FDA GB)
    for rec in all_reg:
        ind = rec.get("indication", "")
        if len(ind) < 8 or not rec.get("substances"):
            continue
        low_ind = ind.lower()
        ind_tokens = set(re.findall(r"[a-z]{4,}", low_ind))
        matched_dids: set[str] = set()
        for tok in ind_tokens:
            for phrase, did, d_sp in token_to_phrases.get(tok, []):
                if did in matched_dids:
                    continue
                if phrase in low_ind:
                    # Ensure species compatibility if disease is species-specific
                    rec_sp = set(rec["species"])
                    if "Other" in d_sp or "Other" in rec_sp or (d_sp & rec_sp):
                        matched_dids.add(did)
                        if len(matched_dids) >= 6:
                            break
            if len(matched_dids) >= 6:
                break

        tier = "2_mums_conditional" if rec["is_mums_or_conditional"] else "1_approved"
        for did in matched_dids:
            for s in rec["substances"][:3]:
                if s not in therapeutics_map:
                    continue
                for sp in rec["species"]:
                    add_link(did, s, sp, tier, f"{rec['authority']}: {rec['product_name']}", rec["url"], rec["jurisdiction"])

    # B) Attach curated specialty clinical guidelines (Tier 3 clinical support reviews)
    # Strictly respect species compatibility: never attach a Canine guideline to an Avian/Equine-only disease!
    for gl in CLINICAL_GUIDELINE_LINKS:
        gl_sp = gl["species"]
        matched_dids = [
            d["id"] for d in diseases
            if (gl_sp in d["species"] or d["species"] == ["Other"])
            and (
                gl["disease_match"] in d["name"].lower()
                or any(gl["disease_match"] in syn.lower() for syn in d.get("synonyms", []))
            )
        ][:4]
        for did in matched_dids:
            for drug in gl["therapeutics"]:
                t_norm = normalize_substance(drug)
                if t_norm in therapeutics_map:
                    add_link(
                        did,
                        t_norm,
                        gl["species"],
                        "3_guideline_extralabel",
                        gl["guideline"],
                        gl["vetevidence_url"] or gl["url"],
                        "Guideline",
                    )

    # Aggregate links back onto diseases & therapeutics
    disease_therapeutics: dict[str, dict[str, dict]] = collections.defaultdict(dict)
    for (did, t_norm, sp), lk in links.items():
        t_obj = therapeutics_map.get(t_norm)
        d_obj = disease_by_id.get(did)
        if not t_obj or not d_obj:
            continue
        # Ensure species is present on disease if confirmed via regulatory/guideline link
        if sp != "Other" and sp not in d_obj["species"]:
            if d_obj["species"] == ["Other"]:
                d_obj["species"] = [sp]
            else:
                d_obj["species"].append(sp)

        # On disease
        if t_norm not in disease_therapeutics[did]:
            disease_therapeutics[did][t_norm] = {
                "id": t_obj["id"],
                "name": t_obj["name"],
                "modality": t_obj["modality"],
                "evidence_tier": lk["evidence_tier"],
                "species": set(),
                "jurisdictions": set(),
                "sources": [],
            }
        dt = disease_therapeutics[did][t_norm]
        dt["species"].add(sp)
        dt["jurisdictions"].update(lk["jurisdictions"])
        for src in lk["sources"]:
            if len(dt["sources"]) < 3 and not any(x["label"] == src["label"] for x in dt["sources"]):
                dt["sources"].append(src)

        # On therapeutic
        if did not in t_obj["linked_diseases"]:
            t_obj["linked_diseases"][did] = {
                "id": did,
                "name": d_obj["name"],
                "organ_system": d_obj["organ_system"],
                "evidence_tier": lk["evidence_tier"],
                "species": set(),
                "jurisdictions": set(),
            }
        ld = t_obj["linked_diseases"][did]
        ld["species"].add(sp)
        ld["jurisdictions"].update(lk["jurisdictions"])

    # Finalize disease records with treatment-gap status
    approval_linked = 0
    mums_only = 0
    no_approval_link = 0
    guideline_reviewed = 0
    not_assessed = 0

    for d in diseases:
        linked = list(disease_therapeutics.get(d["id"], {}).values())
        for item in linked:
            item["species"] = sorted(item["species"])
            item["jurisdictions"] = sorted(item["jurisdictions"])
        linked.sort(key=lambda x: (x["evidence_tier"], -len(x["jurisdictions"]), x["name"]))
        tiers = {x["evidence_tier"] for x in linked}
        has_approved = "1_approved" in tiers
        has_mums = "2_mums_conditional" in tiers
        has_guideline = "3_guideline_extralabel" in tiers

        if has_approved:
            gap_status = "approval_linked"
            approval_linked += 1
        elif has_mums:
            gap_status = "mums_or_conditional"
            mums_only += 1
        else:
            gap_status = "no_approval_link"
            no_approval_link += 1

        if has_guideline:
            guideline_reviewed += 1
        else:
            not_assessed += 1

        d["approval_status"] = gap_status
        d["clinical_review_status"] = "reviewed" if has_guideline else "not_assessed"
        d["therapeutic_count"] = len(linked)
        d["approved_jurisdictions"] = sorted({j for x in linked for j in x["jurisdictions"] if j in {"US", "EU", "UK"}})
        d["linked_therapeutics"] = linked[:25]

    diseases.sort(key=lambda d: (-d["therapeutic_count"], 0 if d["woah_listed"] else 1, d["name"]))

    # Finalize therapeutic records & compute US vs EU/UK approval asymmetry
    therapeutics_out = []
    us_eu_uk_asymmetries = []
    for t in therapeutics_map.values():
        active_jurs = sorted(t["active_jurisdictions"])
        all_jurs = sorted(t["jurisdictions"])
        sp_matrix = {sp: sorted(jurs) for sp, jurs in sorted(t["species_active_jurisdictions"].items()) if jurs}
        all_sp = sorted(t["species_jurisdictions"].keys())
        linked_d = list(t["linked_diseases"].values())
        for ld in linked_d:
            ld["species"] = sorted(ld["species"])
            ld["jurisdictions"] = sorted(ld["jurisdictions"])
        linked_d.sort(key=lambda x: (x["evidence_tier"], x["name"]))

        rec_out = {
            "id": t["id"],
            "name": t["name"],
            "unii": t.get("unii"),
            "modality": t["modality"],
            "brands": sorted(t["brands"])[:12],
            "atcvet_codes": sorted(t["atcvet_codes"])[:6],
            "jurisdictions": all_jurs,
            "active_jurisdictions": active_jurs,
            "species": all_sp or ["Other"],
            "species_approval_matrix": sp_matrix,
            "record_count": t["record_count"],
            "active_record_count": t["active_record_count"],
            "has_mums_or_conditional": t["has_mums_or_conditional"],
            "human_approved": t["human_approved"],
            "wsava_tier": t["wsava_tier"],
            "wsava_category": t["wsava_category"],
            "antimicrobial_class": t["antimicrobial_class"],
            "antimicrobial_note": t["antimicrobial_note"],
            "us_food_animal_prohibition": t["us_food_animal_prohibition"],
            "openfda_ae_reports": t["openfda_ae_reports"],
            "linked_disease_count": len(linked_d),
            "linked_diseases": linked_d[:20],
            "sample_records": t["sample_records"],
        }
        therapeutics_out.append(rec_out)

        # Track companion-animal US vs EU/UK asymmetry highlights
        # Require zero US active records overall (avoids false positives on US SPLs whose XML lacked species text)
        if ("Canine" in sp_matrix or "Feline" in sp_matrix) and len(active_jurs) > 0:
            dog_j = set(sp_matrix.get("Canine", []))
            cat_j = set(sp_matrix.get("Feline", []))
            eu_uk_only = ((dog_j | cat_j) & {"EU", "UK"}) and ("US" not in active_jurs) and t["modality"] != "Biologic / Vaccine"
            if eu_uk_only and t["active_record_count"] >= 2:
                us_eu_uk_asymmetries.append({
                    "id": rec_out["id"],
                    "name": rec_out["name"],
                    "modality": rec_out["modality"],
                    "approved_in": sorted((dog_j | cat_j) & {"EU", "UK"}),
                    "species": [s for s in ("Canine", "Feline") if s in sp_matrix],
                    "wsava_tier": rec_out["wsava_tier"],
                    "human_approved": rec_out["human_approved"],
                    "active_record_count": rec_out["active_record_count"],
                })

    therapeutics_out.sort(key=lambda t: (-t["active_record_count"], -t["linked_disease_count"], t["name"]))
    us_eu_uk_asymmetries.sort(key=lambda x: (0 if x["wsava_tier"] else 1, -x["active_record_count"], x["name"]))

    # Finalize species summary table (all 23 canonical species)
    species_out = []
    for sp in SPECIES_CATALOG:
        sid = sp["id"]
        sp_diseases = [d for d in diseases if sid in d["species"]]
        sp_approved_d = [d for d in sp_diseases if d["approval_status"] == "approval_linked"]
        sp_mums_d = [d for d in sp_diseases if d["approval_status"] == "mums_or_conditional"]
        sp_gap_d = [d for d in sp_diseases if d["approval_status"] == "no_approval_link"]
        sp_regs = [r for r in all_reg if sid in r["species"]]
        sp_biologics = [r for r in sp_regs if r["modality"] == "Biologic / Vaccine"]
        sp_mums_regs = [r for r in sp_regs if r["is_mums_or_conditional"]]
        sp_theras = [t for t in therapeutics_out if sid in t["species_approval_matrix"]]
        species_out.append({
            "id": sid,
            "label": sp["label"],
            "common_name": sp["common_name"],
            "scientific_name": sp["scientific_name"],
            "ncbi_taxon": sp["ncbi_taxon"],
            "taxon_class": sp["taxon_class"],
            "contexts": sp["contexts"],
            "phase": sp["phase"],
            "food_producing": sp["food_producing"],
            "us_minor_species": sp["us_minor_species"],
            "disease_count": len(sp_diseases),
            "approval_linked_diseases": len(sp_approved_d),
            "mums_diseases": len(sp_mums_d),
            "unlinked_gap_diseases": len(sp_gap_d),
            "approved_therapeutics": len(sp_theras),
            "regulatory_records": len(sp_regs),
            "biologic_records": len(sp_biologics),
            "mums_records": len(sp_mums_regs),
            "zoonotic_diseases": sum(1 for d in sp_diseases if d["is_zoonotic"]),
            "woah_diseases": sum(1 for d in sp_diseases if d["woah_listed"]),
            "openfda_ae_reports": openfda_sp.get(sid, 0),
        })

    # Essential Medicines dataset (WSAVA Cats & Dogs enriched with live US/EU/UK approval status)
    essential_out = []
    for raw_name, cat, tier, sp_list, clinical_role in WSAVA_ESSENTIAL_MEDICINES:
        norm = normalize_substance(raw_name)
        t_obj = next((t for t in therapeutics_out if t["id"] == f"OVT:{re.sub(r'[^a-z0-9]+', '-', norm).strip('-')[:48]}"), None)
        steward = ANTIMICROBIAL_STEWARDSHIP.get(norm)
        essential_out.append({
            "name": raw_name.title(),
            "therapeutic_id": t_obj["id"] if t_obj else None,
            "category": cat,
            "tier": tier,
            "species": sp_list,
            "clinical_role": clinical_role,
            "active_jurisdictions": t_obj["active_jurisdictions"] if t_obj else [],
            "species_approval_matrix": t_obj["species_approval_matrix"] if t_obj else {},
            "human_approved": norm in human_approved_subs,
            "antimicrobial_class": steward[0] if steward else None,
            "antimicrobial_note": steward[1] if steward else None,
            "us_food_animal_prohibition": ecfr_530.get(norm),
            "citation": WSAVA_CITATION,
            "url": WSAVA_URL,
        })

    # Organ system & disease group aggregates for Outlook charts
    organ_counts = collections.Counter(d["organ_system"] for d in diseases)
    organ_systems = [{"name": k, "count": v} for k, v in organ_counts.most_common()]

    group_stats: dict[str, dict] = {}
    for d in diseases:
        g = d["category"]
        if g not in group_stats:
            group_stats[g] = {"name": g, "total": 0, "approval_linked": 0, "mums_or_conditional": 0, "guideline_only": 0, "unlinked_gap": 0}
        group_stats[g]["total"] += 1
        if d["approval_status"] == "approval_linked":
            group_stats[g]["approval_linked"] += 1
        elif d["approval_status"] == "mums_or_conditional":
            group_stats[g]["mums_or_conditional"] += 1
        elif d["clinical_review_status"] == "reviewed":
            group_stats[g]["guideline_only"] += 1
        else:
            group_stats[g]["unlinked_gap"] += 1
    disease_groups = sorted(group_stats.values(), key=lambda x: -x["total"])

    # Jurisdiction breakdown
    jur_summary = {}
    for jur in ("US", "EU", "UK"):
        j_recs = [r for r in all_reg if r["jurisdiction"] == jur]
        by_cat = collections.Counter(r["catalog"] for r in j_recs)
        jur_summary[jur] = {
            "records": len(j_recs),
            "active_records": sum(1 for r in j_recs if r["is_active"]),
            "catalogs": dict(by_cat.most_common()),
        }

    # Compact regulatory records for fast client-side search & inspection
    reg_out = [
        {
            "id": r["id"],
            "j": r["jurisdiction"],
            "auth": r["authority"],
            "cat": r["catalog"],
            "name": r["product_name"],
            "sub": r["active_substance_raw"][:160],
            "sp": r["species"],
            "st": r["status"],
            "act": r["is_active"],
            "mums": r["is_mums_or_conditional"],
            "mod": r["modality"],
            "atc": r.get("atcvet", ""),
            "grp": r.get("therapeutic_group", "")[:120],
            "ind": r.get("indication", "")[:260],
            "spo": r.get("sponsor", "")[:100],
            "dt": r.get("auth_date") or r.get("updated_date") or "",
            "url": r["url"],
        }
        for r in all_reg
    ]

    total_openfda_reports = sum(openfda_sp.values())
    summary = {
        "version": "1.0.0",
        "built_at": built_at,
        "scope_note": "US + EU + UK regulatory registries joined with MONDO nonhuman animal diseases across all 23 canonical species.",
        "kpis": {
            "disease_concepts": len(diseases),
            "species_covered": len(SPECIES_CATALOG),
            "therapeutic_entities": len(therapeutics_out),
            "drug_condition_species_links": len(links),
            "regulatory_records": len(reg_out),
            "source_reports": len(reg_out) + len(CLINICAL_GUIDELINE_LINKS) + len(WSAVA_ESSENTIAL_MEDICINES) + total_openfda_reports,
            "openfda_ae_reports": total_openfda_reports,
        },
        "treatment_gaps": {
            "approval_linked": approval_linked,
            "mums_or_conditional_only": mums_only,
            "no_approval_link": no_approval_link,
            "guideline_or_essential_reviewed": guideline_reviewed,
            "not_assessed": not_assessed,
        },
        "jurisdictions": jur_summary,
        "organ_systems": organ_systems,
        "disease_groups": disease_groups,
        "us_eu_uk_asymmetries": us_eu_uk_asymmetries[:60],
        "guideline_reviews": CLINICAL_GUIDELINE_LINKS,
        "sources": manifest.get("sources", []),
        "reference_sources": manifest.get("reference_sources", []),
    }

    taxonomy_map = {
        "built_at": built_at,
        "species_crosswalk": [
            {
                "openvet_key": s["id"],
                "common_name": s["common_name"],
                "scientific_name": s["scientific_name"],
                "ncbi_taxon": s["ncbi_taxon"],
                "taxon_class": s["taxon_class"],
                "contexts": s["contexts"],
                "food_producing": s["food_producing"],
                "us_minor_species": s["us_minor_species"],
            }
            for s in SPECIES_CATALOG
        ],
        "ontology_coverage": {
            "mondo_concepts": len(diseases),
            "with_omia_xref": sum(1 for d in diseases if d["omia_ids"]),
            "with_human_analogue": sum(1 for d in diseases if d["human_analogue"]),
            "with_icd_xref": sum(1 for d in diseases if d["icd_ids"]),
            "with_venom_xref": sum(1 for d in diseases if d["venom_ref_count"] > 0),
            "woah_listed": sum(1 for d in diseases if d["woah_listed"]),
            "zoonotic": sum(1 for d in diseases if d["is_zoonotic"]),
            "therapeutics_with_atcvet": sum(1 for t in therapeutics_out if t["atcvet_codes"]),
            "therapeutics_with_unii": sum(1 for t in therapeutics_out if t.get("unii")),
            "therapeutics_with_human_approval": sum(1 for t in therapeutics_out if t["human_approved"]),
            "therapeutics_with_530_prohibition": sum(1 for t in therapeutics_out if t["us_food_animal_prohibition"]),
        },
    }

    # Write all compiled JSON shards
    outputs = {
        "summary.json": summary,
        "species.json": {"built_at": built_at, "species": species_out},
        "diseases.json": {"built_at": built_at, "count": len(diseases), "diseases": diseases},
        "therapeutics.json": {"built_at": built_at, "count": len(therapeutics_out), "therapeutics": therapeutics_out},
        "regulatory.json": {"built_at": built_at, "count": len(reg_out), "records": reg_out},
        "essential_medicines.json": {"built_at": built_at, "count": len(essential_out), "entries": essential_out, "stewardship_count": len(ANTIMICROBIAL_STEWARDSHIP)},
        "taxonomy_map.json": taxonomy_map,
    }
    for fname, payload in outputs.items():
        out_p = DATA_DIR / fname
        text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        out_p.write_text(text + "\n", encoding="utf-8")
        print(f"   Wrote atlas/data/{fname} ({out_p.stat().st_size / 1024:.1f} KB)", flush=True)

    print("\nBuild complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
