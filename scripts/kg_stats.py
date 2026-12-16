"""Phase 5, step 6: KG statistics and metadata.

Output:
  evaluation/kg_stats.csv          entities per type, triples per property
  evaluation/coverage.csv          for each FoodEstablishment property: places with a value (of 391)
  metadata/ubff_kg_metadata.ttl    DCAT + VoID description of the KG and its files (Metadata Definition)
Usage : python -I scripts/kg_stats.py "$PWD"    (from the repository root)
"""
import csv
import sys
from datetime import date
from pathlib import Path

from pyoxigraph import Store
from rdflib import DCAT, DCTERMS, FOAF, RDF, RDFS, VOID, XSD, Graph, Literal, Namespace, URIRef

ET = "http://knowdive.disi.unitn.it/etype#"
KG = URIRef("http://knowdive.disi.unitn.it/ubff/kg")
PROV = Namespace("http://www.w3.org/ns/prov#")
REPO = "https://github.com/diya0131/ICSI500-knowledge-graph-UB-food"


def q(store, text):
    return [[x.value if x is not None else "" for x in r] for r in store.query(text)]


def main(p5):
    st = Store()
    with open(p5 / "kg" / "ubff_kg.ttl", "rb") as fh:
        st.load(fh, "text/turtle")
    ents = q(st, f"""SELECT ?c (COUNT(?s) AS ?n) WHERE {{ ?s a ?c . FILTER(STRSTARTS(STR(?c), "{ET}"))
                    FILTER(STRSTARTS(STR(?s), "http://knowdive.disi.unitn.it/ubff/entity/")) }} GROUP BY ?c ORDER BY DESC(?n)""")
    props = q(st, f"""SELECT ?p (COUNT(*) AS ?n) WHERE {{ ?s ?p ?o . FILTER(STRSTARTS(STR(?p), "{ET}has_"))
                     }} GROUP BY ?p ORDER BY DESC(?n)""")
    total = q(st, "SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")[0][0]
    data_total = q(st, """SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o .
                          FILTER(STRSTARTS(STR(?s), "http://knowdive.disi.unitn.it/ubff/entity/")) }""")[0][0]
    ev = p5 / "evaluation"
    with open(ev / "kg_stats.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["kind", "element", "count"])
        w.writerow(["triples", "all (teleology + data)", total])
        w.writerow(["triples", "data layer (entities)", data_total])
        for c, n in ents:
            w.writerow(["entities", c.split("#")[1], n])
        for p, n in props:
            w.writerow(["triples", p.split("#")[1], n])
    fe = f"<{ET}FoodEstablishment_KGE24-UBFF-0016>"
    nfe = int(q(st, f"SELECT (COUNT(?s) AS ?n) WHERE {{ ?s a {fe} }}")[0][0])
    cov = q(st, f"""SELECT ?p (COUNT(DISTINCT ?s) AS ?n) WHERE {{ ?s a {fe} ; ?p ?o . FILTER(?p != <{RDF.type}>) }}
                   GROUP BY ?p ORDER BY DESC(?n)""")
    with open(ev / "coverage.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["property", "places_with_value", "of", "percent"])
        for p, n in cov:
            w.writerow([p.split("#")[1], n, nfe, round(100 * int(n) / nfe, 1)])
    print(f"triples {total} (data {data_total})")
    for c, n in ents:
        print(f"{int(n):>6}  {c.split('#')[1]}")
    for p, n in cov:
        print(f"coverage {p.split('#')[1]:40} {n:>4}/{nfe}")

    # ---------- metadata (DCAT + VoID)
    m = Graph()
    for p, ns in (("dcat", DCAT), ("dct", DCTERMS), ("void", VOID), ("foaf", FOAF), ("prov", PROV)):
        m.bind(p, ns)
    today = Literal(date.today().isoformat(), datatype=XSD.date)
    m.add((KG, RDF.type, DCAT.Dataset))
    m.add((KG, RDF.type, VOID.Dataset))
    m.add((KG, DCTERMS.title, Literal("UB Food Finder KG", lang="en")))
    m.add((KG, DCTERMS.description, Literal(
        "Knowledge graph of 391 food establishments in Sükhbaatar, Chingeltei, Bayangol and Khan-Uul districts "
        "of Ulaanbaatar: addresses, opening hours, TokTok delivery districts, menus with 6,704 priced menu items, "
        "the dishes they correspond to, typical ingredients, cuisines, brands and ratings. Built with the iTelos "
        "methodology (NUM ICSI500 Knowledge Graph Engineering).", lang="en")))
    for who in ("Adiyatumur", "Dulguun"):
        a = URIRef(f"{REPO}#{who}")
        m.add((a, RDF.type, FOAF.Person))
        m.add((a, FOAF.name, Literal(who)))
        m.add((KG, DCTERMS.creator, a))
    m.add((KG, DCTERMS.publisher, Literal("National University of Mongolia, KGE course team UBFF")))
    m.add((KG, DCTERMS.issued, today))
    m.add((KG, DCTERMS.modified, today))
    m.add((KG, DCTERMS.language, Literal("en")))
    m.add((KG, DCTERMS.language, Literal("mn")))
    m.add((KG, DCTERMS.spatial, Literal("Ulaanbaatar, Mongolia: Sükhbaatar, Chingeltei, Bayangol, Khan-Uul")))
    m.add((KG, DCTERMS.temporal, Literal("data retrieved 2026-11-11 to 2026-12-09")))
    m.add((KG, DCAT.keyword, Literal("food establishments")))
    m.add((KG, DCAT.keyword, Literal("menu")))
    m.add((KG, DCAT.keyword, Literal("delivery")))
    m.add((KG, DCAT.keyword, Literal("Ulaanbaatar")))
    m.add((KG, DCAT.landingPage, URIRef(REPO)))
    m.add((KG, DCTERMS.license, Literal(
        "Derived data: OSM ODbL-1.0 (share-alike applies), Overture CDLA-Permissive-2.0, Wikidata CC0-1.0, "
        "TokTok no licence stated (academic non-commercial use only), web pages: facts cited per source.")))
    for s in ("https://toktok.mn", "https://www.openstreetmap.org", "https://overturemaps.org",
              "https://www.wikidata.org", "https://www.geoboundaries.org"):
        m.add((KG, DCTERMS.source, URIRef(s)))
    m.add((KG, DCTERMS.conformsTo, URIRef("http://knowdive.disi.unitn.it/ubff/teleology")))
    m.add((KG, VOID.vocabulary, URIRef(ET)))
    m.add((KG, VOID.uriSpace, Literal("http://knowdive.disi.unitn.it/ubff/entity/")))
    m.add((KG, VOID.triples, Literal(int(total))))
    m.add((KG, VOID.entities, Literal(sum(int(n) for _, n in ents))))
    m.add((KG, VOID.classes, Literal(len(ents))))
    for c, n in ents:
        part = URIRef(f"{KG}#class-{c.split('#')[1].split('_')[0]}")
        m.add((KG, VOID.classPartition, part))
        m.add((part, VOID["class"], URIRef(c)))
        m.add((part, VOID.entities, Literal(int(n))))
    m.add((KG, PROV.wasGeneratedBy, Literal(
        "scripts/: merge_entities.py -> build_mapping.py -> build_kg.py (RML, morph-kgc) -> validate_kg.py "
        "(SHACL) -> run_cqs.py (SPARQL)")))
    files = {
        "kg/ubff_kg.ttl": ("Final KG: teleology + entities", "text/turtle"),
        "kg/ubff_kg_data.ttl": ("Data layer only (entities)", "text/turtle"),
        "kg/ubff_kg_provenance.ttl": ("Source records of every food establishment", "text/turtle"),
        "mapping/ubff_mapping.rml.ttl": ("Mapping model (RML) from the merged dataset to the teleology",
                                         "text/turtle"),
        "shapes/ubff_shapes.ttl": ("SHACL shapes derived from the teleology restrictions", "text/turtle"),
        "data/merged": ("Merged dataset (one row per entity) with merge log and provenance", "text/csv"),
    }
    for path, (title, mt) in files.items():
        d = URIRef(f"{REPO}/blob/main/{path}")
        m.add((KG, DCAT.distribution, d))
        m.add((d, RDF.type, DCAT.Distribution))
        m.add((d, DCTERMS.title, Literal(title, lang="en")))
        m.add((d, DCAT.mediaType, Literal(mt)))
        f = p5 / path
        if f.is_file():
            m.add((d, DCAT.byteSize, Literal(f.stat().st_size, datatype=XSD.nonNegativeInteger)))
    (p5 / "metadata").mkdir(exist_ok=True)
    m.serialize(p5 / "metadata" / "ubff_kg_metadata.ttl", format="turtle")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
