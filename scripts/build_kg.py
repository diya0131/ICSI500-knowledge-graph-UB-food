"""Phase 5, step 3: entity mapping. Runs the RML mapping model with morph-kgc and writes the final KG.

Output (kg/):
  ubff_kg_data.ttl         data layer: the entities, from mapping/ubff_mapping.rml.ttl
  ubff_kg.ttl              the final KG: teleology (knowledge layer, ontology/ubff_teleology.ttl) + data layer
  ubff_kg_provenance.ttl   where every FoodEstablishment comes from (prov:wasDerivedFrom / dct:source)
Usage : python -I scripts/build_kg.py "$PWD"    (from the repository root; run merge_entities.py and build_mapping.py first)
"""
import csv
import os
import sys
from pathlib import Path

import morph_kgc
from rdflib import DCTERMS, OWL, RDF, Graph, Literal, Namespace, URIRef

ET = Namespace("http://knowdive.disi.unitn.it/etype#")
ENT = Namespace("http://knowdive.disi.unitn.it/ubff/entity/")
PROV = Namespace("http://www.w3.org/ns/prov#")
KG_IRI = URIRef("http://knowdive.disi.unitn.it/ubff/kg")


def bind(g):
    for p, ns in (("et", ET), ("ent", ENT), ("prov", PROV), ("dct", DCTERMS), ("owl", OWL)):
        g.bind(p, ns)
    for t in ("FoodEstablishment", "Address", "OpeningHours", "Menu", "MenuItem", "Rating", "Brand", "Dish",
              "Cuisine", "Ingredient", "IngredientCategory", "District", "DeliveryPlatform"):
        g.bind(t.lower(), Namespace(f"{ENT}{t}/"))
    return g


def source_iri(src, sid):
    """public IRI of a source record when the source has one"""
    if src == "osm" and sid:
        return URIRef(f"https://www.openstreetmap.org/{sid}")
    return None


def main(p5):
    os.chdir(p5)                                   # the mapping's source paths are relative to the repository root
    cfg = ("[CONFIGURATION]\nna_values=,\n\n[UBFF]\nmappings: mapping/ubff_mapping.rml.ttl\n")
    data = bind(morph_kgc.materialize(cfg))
    kg = p5 / "kg"
    kg.mkdir(exist_ok=True)
    data.serialize(kg / "ubff_kg_data.ttl", format="turtle")

    tele = Graph().parse(p5 / "ontology" / "ubff_teleology.ttl")
    full = bind(Graph())
    for t in tele:
        full.add(t)
    for t in data:
        full.add(t)
    full.add((KG_IRI, RDF.type, OWL.Ontology))
    full.add((KG_IRI, OWL.imports, URIRef("http://knowdive.disi.unitn.it/ubff/teleology")))
    full.add((KG_IRI, DCTERMS.title, Literal("UB Food Finder KG", lang="en")))
    full.add((KG_IRI, DCTERMS.description, Literal(
        "Food establishments in four central Ulaanbaatar districts (Sükhbaatar, Chingeltei, Bayangol, Khan-Uul), "
        "their addresses, opening hours, menus, menu items and prices, the dishes they correspond to with typical "
        "ingredients, cuisines, brands, ratings and TokTok delivery districts. Teleology and entities in one graph.",
        lang="en")))
    full.serialize(kg / "ubff_kg.ttl", format="turtle")

    prov = bind(Graph())
    with open(p5 / "data" / "merged" / "provenance.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            e = ENT[f"FoodEstablishment/{r['id']}"]
            prov.add((e, DCTERMS.source, Literal(f"{r['source']}:{r['source_id']}" if r["source_id"]
                                                 else r["source"])))
            if (iri := source_iri(r["source"], r["source_id"])) is not None:
                prov.add((e, PROV.wasDerivedFrom, iri))
            for u in filter(None, (x.strip() for x in r["source_url"].split(" | "))):
                if u.startswith("http"):
                    prov.add((e, PROV.wasDerivedFrom, URIRef(u)))
    prov.serialize(kg / "ubff_kg_provenance.ttl", format="turtle")
    print(f"data {len(data)} triples, teleology {len(tele)}, KG {len(full)}, provenance {len(prov)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
