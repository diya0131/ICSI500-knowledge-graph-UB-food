# UB Food Finder KG — aligned datasets (Knowledge Definition, report Section 8)

Data for 391 food establishments in Sükhbaatar, Chingeltei, Bayangol and Khan-Uul (Ulaanbaatar),
aligned with the teleology `ubff_teleology.owl`
(namespace `http://knowdive.disi.unitn.it/etype#`).

## Files
| Path | Content |
|---|---|
| `classes/<Class>.csv` | one file per teleology entity type; `id` + one column per data property, named by its OWL element (`has_name_GID-2@mn` = Mongolian name) |
| `links/<property>.csv` | one file per object property: `subject`, `object` (entity ids), `_source` |
| `alignment_map.csv` | every column → teleology element, term, UKC GID, schema.org term |
| `summary.csv` | rows and entities per file |
| `cq_check.csv` | the 12 competency questions answered on these files (status, number of answers, example) |
| `excluded_places.csv` | places of the 400-place selection left out, with the reason |
| `food_review.csv` | food review of the tier B places (keep / drop, reason) |

## Conventions
- Columns starting with `_` are provenance (`_source`, `_source_id`, `_source_url`, `_scope` = branch/brand),
  not ontology properties.
- Sources are **not merged** (merged in `data/merged/`): a FoodEstablishment has one row per source
  (`toktok`, `osm`, `overture`, `agent` = web enrichment with evidence), all with the same id.
- Multi-valued data properties are joined with ` | `.
- Ids: FoodEstablishment `UBFF-E-####`; Address `A-<place>-<source>`; OpeningHours `OH-<place>-<source>-<Day>`;
  Rating `R-<place>-<source>`; Brand `B-<normalised name>`; Menu/MenuItem = source ids;
  Dish/Cuisine/Ingredient/IngredientCategory = Wikidata QID (or `UBFF-D-xxx`); District = district code.
- Coordinates WGS84; prices in MNT; times `HH:MM`, `closesNextDay` = closing time is after midnight.
- No personal data. Web values each have a source URL and an evidence quote (raw agent files, not included).
