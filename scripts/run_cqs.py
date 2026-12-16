"""Phase 5, step 5: answer the 12 competency questions on the final KG with SPARQL (queries/cqNN.rq).

Every query returns ?answer (the entity that answers the CQ) and ?label (readable text). The number of
distinct ?answer values is compared with the Phase 4 check on the unmerged aligned files
(data/aligned/cq_check.csv). CQ2 is partial (no Google ratings, TokTok ratings instead) and
CQ11/CQ12 are partial (meat-free is approximated by typical ingredients + item name). CQ6 was reworded and CQ8
counts only menu items linked to a dish, so their counts differ from the unmerged check by definition.

Output: evaluation/cq_results.csv
Usage : python -I scripts/run_cqs.py "$PWD"    (from the repository root)
"""
import csv
import re
import sys
import time
from pathlib import Path

from pyoxigraph import Store

PARTIAL = {2: "no Google ratings in the KG; TokTok ratings used",
           11: "meat-free approximated by the dish's typical ingredients and the item name",
           12: "meat-free approximated by the dish's typical ingredients and the item name"}


def main(p5):
    kg = Store()                                    # Oxigraph: in-memory SPARQL 1.1 engine
    with open(p5 / "kg" / "ubff_kg.ttl", "rb") as fh:
        kg.load(fh, "text/turtle")
    with open(p5 / "data" / "aligned" / "cq_check.csv", encoding="utf-8") as fh:
        p4 = {int(r["cq"]): r for r in csv.DictReader(fh)}
    rows = []
    for q in sorted((p5 / "queries").glob("cq*.rq")):
        n = int(q.stem[2:])
        text = q.read_text(encoding="utf-8")
        question = re.match(r"# CQ\d+ (.*)", text).group(1).split(" (")[0].strip()   # first comment line
        t0 = time.time()
        res = list(kg.query(text))
        dt = time.time() - t0
        answers, labels = [], []
        for r in res:
            a = r["answer"].value
            if a not in answers:
                answers.append(a)
                labels.append(r["label"].value if r["label"] is not None else a)
        status = "no data" if not answers else ("partial" if n in PARTIAL else "answered")
        rows.append({"cq": n, "question": question, "status": status, "answers": len(answers),
                     "unmerged_check_answers": p4[n]["answers"], "example": "; ".join(labels[:3]),
                     "note": PARTIAL.get(n, ""), "seconds": round(dt, 2), "query": f"queries/{q.name}"})
        print(f"CQ{n:>2} {status:8} {len(answers):>5} (P4 {p4[n]['answers']:>5}) {dt:5.2f}s  {'; '.join(labels[:3])[:90]}")
    out = p5 / "evaluation" / "cq_results.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
