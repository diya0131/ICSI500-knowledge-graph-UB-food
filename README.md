# UB Food Finder KG

A knowledge graph of food establishments in central Ulaanbaatar, Mongolia: where they are, when they are open,
whether they deliver to a district through TokTok, what is on their menus and what it costs, and what the dishes
are and typically contain. Names are in English and Mongolian.

- **391** restaurants, cafés and fast-food outlets in Sükhbaatar, Chingeltei, Bayangol and Khan-Uul districts
- **6,704** menu items with prices, **40** dishes with typical ingredients (linked to Wikidata)
- **69,966** triples, **9,916** entities, RDF/Turtle

## Quick start

The whole KG is one Turtle file, [`kg/ubff_kg.ttl`](kg/ubff_kg.ttl) (ontology + entities). Load it into any triple
store (GraphDB, Jena Fuseki, Oxigraph) or open it in Protégé, then run the queries in [`queries/`](queries/).

```python
from pyoxigraph import Store
store = Store()
store.load(open("kg/ubff_kg.ttl", "rb"), "text/turtle")
for row in store.query(open("queries/cq10.rq").read()):
    print(row["label"].value)
```

Example: places that make buuz and deliver to Chingeltei district through TokTok.

```sparql
PREFIX et: <http://knowdive.disi.unitn.it/etype#>
SELECT DISTINCT ?place ?name WHERE {
  ?place et:has_listedOnPlatform_GID-112574 <http://knowdive.disi.unitn.it/ubff/entity/DeliveryPlatform/TokTok> ;
         et:has_deliversToDistrict_GID-107470 <http://knowdive.disi.unitn.it/ubff/entity/District/CHD> ;
         et:has_offersMenu_GID-111716/et:has_menuItem_GID-19608 ?item ;
         et:has_name_GID-2 ?name .
  ?item et:has_correspondsToDish_GID-113444 <http://knowdive.disi.unitn.it/ubff/entity/Dish/Q519753> .
  FILTER(lang(?name) = "")
}
```

## Data model

| Entity type | Entities | Main properties |
|---|---:|---|
| FoodEstablishment | 391 | name, establishmentType, phone, website, socialMediaUrl; address, openingHours, rating, servesCuisine, offersMenu, listedOnPlatform, deliversToDistrict |
| Address | 391 | latitude, longitude, streetAddress; locatedInDistrict |
| OpeningHours | 1,733 | dayOfWeek, opens, closes, closesNextDay, source (one source per place: web or OSM venue hours, else TokTok) |
| Menu / MenuItem | 214 / 6,704 | retrievalDate, source / name, description, price (MNT); correspondsToDish |
| Dish | 40 | name, description, wikidataId; typicallyContains, belongsToCuisine |
| Ingredient / IngredientCategory | 79 / 11 | name, wikidataId; ingredientCategory (meat, dairy, ...) |
| Cuisine, Brand, Rating, District, DeliveryPlatform | 10, 141, 197, 4, 1 | |

- Ontology namespace `http://knowdive.disi.unitn.it/etype#`. Element names carry the concept's UKC Global
  Identifier, e.g. `has_price_GID-70571`; concepts with no UKC sense use a local id (`KGE24-UBFF-0016`).
- Entity IRIs `http://knowdive.disi.unitn.it/ubff/entity/<Type>/<id>`: `FoodEstablishment/UBFF-E-0001`,
  `Dish/Q519753` (dishes, cuisines and ingredients use their Wikidata QID), `District/SBD`.
- Times are `HH:MM` strings; `closesNextDay` is true when closing is after midnight. Coordinates are WGS84.

## Repository layout

| Path | Content |
|---|---|
| [`report/`](report/) | project report (PDF): purpose, sources, language and knowledge definition, data definition, evaluation, metadata, open issues |
| [`kg/`](kg/) | `ubff_kg.ttl` (ontology + entities), `ubff_kg_data.ttl` (entities only), `ubff_kg_provenance.ttl` (source records of every establishment) |
| [`ontology/`](ontology/) | `ubff_teleology` (the 13 entity types used, with cardinality restrictions), `ubff_teleontology` (aligned to schema.org general types), `ubff_er` (ER model); OWL and Turtle |
| [`language/`](language/) | English–Mongolian language resource (188 concepts, UKC concept ids) and the UKC GID of every ontology element |
| [`data/aligned/`](data/aligned/) | input data aligned to the ontology, one row per entity and source |
| [`data/merged/`](data/merged/) | one row per entity; `merge_log.csv` lists every conflict between sources and how it was resolved |
| [`mapping/`](mapping/) | RML mapping from `data/merged/` to the ontology |
| [`shapes/`](shapes/) | SHACL shapes derived from the ontology's restrictions |
| [`queries/`](queries/) | 12 competency questions in SPARQL |
| [`evaluation/`](evaluation/) | query results, statistics, completeness per property, SHACL report |
| [`metadata/`](metadata/) | DCAT + VoID description of the KG |
| [`scripts/`](scripts/), `run_all.sh` | pipeline that rebuilds everything from `data/aligned/` and `ontology/` |

## How it was built

Data from TokTok, OpenStreetMap, Overture Maps, Wikidata and the web was collected, cleaned and aligned to the
ontology. The records of one place from different sources share an id; conflicting values are resolved by source
priority (e.g. TokTok names, OSM establishment types, TokTok coordinates), and multi-valued properties such as
phones and websites are merged. The merged data is mapped to RDF with an RML mapping run by
[morph-kgc](https://github.com/morph-kgc/morph-kgc), checked with SHACL and queried with SPARQL.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
PY=.venv/bin/python ./run_all.sh      # about 2 minutes
```

| Step | Script | Output |
|---|---|---|
| entity matching and identification | `merge_entities.py` | `data/merged/` |
| mapping model | `build_mapping.py` | `mapping/ubff_mapping.rml.ttl` |
| RDF generation (morph-kgc) | `build_kg.py` | `kg/` |
| validation (pySHACL) | `validate_kg.py` | `shapes/`, `evaluation/shacl_report.txt` |
| competency questions (Oxigraph) | `run_cqs.py` | `evaluation/cq_results.csv` |
| statistics and metadata | `kg_stats.py` | `evaluation/`, `metadata/` |

## Coverage and limits

- Name, location and district: all 391 places. Opening hours: 249, menus: 212, phone: 263, website: 206.
  Delivery districts and ratings exist only for the 200 places on TokTok.
- 2,328 of the 6,704 menu items are linked to one of the 40 dishes. "Meat-free" is inferred from a dish's typical
  ingredients and the item's name, not from the restaurant's recipe.
- Ratings are TokTok's; Google ratings are not included.
- Snapshot of data retrieved between 2026-11-11 and 2026-12-09: menus, prices and hours change.

## Licence

The KG and the datasets contain OpenStreetMap data and are shared under the
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Other sources: Overture Maps (CDLA-Permissive 2.0),
Wikidata (CC0), geoBoundaries (CC BY 3.0 IGO), TokTok (no licence stated; included for non-commercial,
academic use), public web pages (facts, each with its source). The ontologies, language resource, mapping,
queries and scripts are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Authors

Adiyatumur and Dulguun, ICSI500 Knowledge Graph Engineering, National University of Mongolia, 2026.
Built with the iTelos knowledge graph engineering methodology.
