"""Phase 5, step 4: check the KG against the teleology.

OWL restrictions are open-world: a reasoner does not report a FoodEstablishment with no address, it assumes
the address exists somewhere. To check that the data really follows the teleology, every class restriction of
ubff_teleology.ttl is turned into a closed-world SHACL constraint (shapes/ubff_shapes.ttl):
  qualifiedCardinality n     -> sh:minCount n ; sh:maxCount n
  maxQualifiedCardinality n  -> sh:maxCount n
  someValuesFrom X           -> sh:minCount 1 (+ type of X)
  allValuesFrom X            -> type of X only
  type of X: an entity type -> sh:class X; a datatype -> sh:datatype X (xsd:string also accepts rdf:langString,
             because names and descriptions are language-tagged)
The KG (kg/ubff_kg.ttl) is then validated with pySHACL. The script also checks that every object of an object
property is a typed entity (no dangling links).

Output: shapes/ubff_shapes.ttl, evaluation/shacl_report.txt, evaluation/validation_summary.csv
Usage : python -I scripts/validate_kg.py "$PWD"    (from the repository root)
"""
import csv
import sys
from collections import Counter
from pathlib import Path

from pyshacl import validate
from rdflib import OWL, RDF, RDFS, XSD, BNode, Graph, Literal, Namespace
from rdflib.collection import Collection

ET = Namespace("http://knowdive.disi.unitn.it/etype#")
SH = Namespace("http://www.w3.org/ns/shacl#")
SHP = Namespace("http://knowdive.disi.unitn.it/ubff/shapes#")


def shapes_from_owl(tele):
    sg = Graph()
    sg.bind("sh", SH)
    sg.bind("et", ET)
    sg.bind("shp", SHP)
    for cls in tele.subjects(ET.isEtype, Literal(True)):
        name = str(cls).split("#")[1]
        ns = SHP[name.split("_")[0] + "Shape"]
        sg.add((ns, RDF.type, SH.NodeShape))
        sg.add((ns, SH.targetClass, cls))
        for r in tele.objects(cls, RDFS.subClassOf):
            if (r, RDF.type, OWL.Restriction) not in tele:
                continue
            prop = tele.value(r, OWL.onProperty)
            ps = BNode()
            sg.add((ns, SH.property, ps))
            sg.add((ps, SH.path, prop))
            target = None
            if (n := tele.value(r, OWL.qualifiedCardinality)) is not None:
                sg.add((ps, SH.minCount, Literal(int(n))))
                sg.add((ps, SH.maxCount, Literal(int(n))))
                target = tele.value(r, OWL.onClass) or tele.value(r, OWL.onDataRange)
            elif (n := tele.value(r, OWL.maxQualifiedCardinality)) is not None:
                sg.add((ps, SH.maxCount, Literal(int(n))))
                target = tele.value(r, OWL.onClass) or tele.value(r, OWL.onDataRange)
            elif (x := tele.value(r, OWL.someValuesFrom)) is not None:
                sg.add((ps, SH.minCount, Literal(1)))
                target = x
            elif (x := tele.value(r, OWL.allValuesFrom)) is not None:
                target = x
            if target is None:
                continue
            if str(target).startswith(str(XSD)):
                if target == XSD.string:            # plain or language-tagged string
                    lst = BNode()
                    a, b = BNode(), BNode()
                    sg.add((a, SH.datatype, XSD.string))
                    sg.add((b, SH.datatype, RDF.langString))
                    Collection(sg, lst, [a, b])
                    sg.add((ps, SH["or"], lst))
                else:
                    sg.add((ps, SH.datatype, target))
            else:
                sg.add((ps, SH["class"], target))
    return sg


def main(p5):
    tele = Graph().parse(p5 / "ontology" / "ubff_teleology.ttl")
    sg = shapes_from_owl(tele)
    (p5 / "shapes").mkdir(exist_ok=True)
    sg.serialize(p5 / "shapes" / "ubff_shapes.ttl", format="turtle")
    kg = Graph().parse(p5 / "kg" / "ubff_kg.ttl")
    conforms, rg, text = validate(kg, shacl_graph=sg, inference="none", allow_warnings=True)
    ev = p5 / "evaluation"
    ev.mkdir(exist_ok=True)
    (ev / "shacl_report.txt").write_text(text, encoding="utf-8")
    viol = Counter()
    for res in rg.subjects(RDF.type, SH.ValidationResult):
        viol[(str(rg.value(res, SH.resultPath)).split("#")[-1],
              str(rg.value(res, SH.sourceConstraintComponent)).split("#")[-1])] += 1
    # dangling links: object of an object property with no rdf:type
    oprops = set(tele.subjects(RDF.type, OWL.ObjectProperty))
    dangling = sum(1 for s, p, o in kg if p in oprops and (o, RDF.type, None) not in kg)
    rows = [{"check": "SHACL shapes (from OWL restrictions)", "result": "conforms" if conforms else "violations",
             "count": sum(viol.values())}]
    rows += [{"check": f"violation {p} {c}", "result": "", "count": n} for (p, c), n in viol.most_common()]
    rows.append({"check": "dangling object-property links", "result": "ok" if not dangling else "dangling",
                 "count": dangling})
    rows.append({"check": "property shapes", "result": "", "count": len(list(sg.subjects(SH.path, None)))})
    with open(ev / "validation_summary.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["check", "result", "count"])
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
