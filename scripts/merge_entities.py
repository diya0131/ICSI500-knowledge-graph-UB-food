"""Phase 5 (Entity Definition), step 1: entity matching and identification.

Input : data/aligned/ (one row per (entity, source); sources are not merged there).
Output: data/merged/
  classes/<Class>.csv     one row per entity: `id` + the single-valued data properties (max 1 / exactly 1)
  values/<property>.csv   multi-valued data properties, one row per (id, value); `@en`/`@mn` = language tag
  links/<property>.csv    object properties, one row per (subject_id, object_id), duplicates across sources removed
  merge_log.csv           every value conflict between sources and how it was resolved
  provenance.csv          source records behind every FoodEstablishment (source, source id, source URL)
  summary.csv             entities and values per file

Identification: a FoodEstablishment is identified by its `ubff_id` (UBFF-E-####), assigned in Phase 2 by
matching the TokTok, OSM and Overture records of one place (identifying set: normalised name + location;
name score >= 0.85 within 250 m or >= 0.70 within 80 m; see Phase 2 match_sources.py). The agent (web enrichment) records carry the same id. Every
other type keeps the identifier of its source (Wikidata QID, TokTok id, district code) or a key built from its
place (Address `A-<place>`, OpeningHours `OH-<place>-<source>-<day>`, Rating `R-<place>-<source>`).

Value conflicts are resolved by provenance (lecture L18: "metadata carrying information about the provenance
and the reliability"); the source priorities are in PRIORITY below, with the reason for each.

Usage: python -I scripts/merge_entities.py "$PWD"    (from the repository root)
"""
import csv
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# property columns (as in the aligned files) that hold several values joined with " | "
# (names are NOT split: TokTok branch names contain " | ", e.g. "Broadway | Winter Garden")
SPLIT = {"has_phone_GID-34494", "has_website_GID-34126", "has_socialMediaUrl_GID-34123",
         "has_dietaryOption_GID-40667", "has_establishmentType_GID-31834"}
# single-valued properties per class (teleology: exactly 1 or max 1); every other property is multi-valued
SINGLE = {
    "FoodEstablishment": {"has_name_GID-2", "has_establishmentType_GID-31834"},
    "Address": {"has_latitude_GID-46263", "has_longitude_GID-46270", "has_streetAddress_GID-45807"},
    "OpeningHours": {"has_opens_GID-112360", "has_closes_GID-112361", "has_closesNextDay_KGE24-UBFF-0008",
                     "has_dayOfWeek_GID-80754", "has_source_GID-35781"},
    "Rating": {"has_ratingValue_GID-31336", "has_reviewCount_GID-72085", "has_retrievalDate_GID-80741",
               "has_source_GID-35781"},
    "Menu": {"has_retrievalDate_GID-80741", "has_source_GID-35781"},
    "MenuItem": {"has_price_GID-70571"},
    "District": {"has_districtCode_GID-39085", "has_boundary_GID-73920", "has_wikidataId_GID-39085"},
    "DeliveryPlatform": {"has_platformUrl_GID-34123"},
    "Brand": {"has_wikidataId_GID-39085"}, "Cuisine": {"has_wikidataId_GID-39085"},
    "Dish": {"has_wikidataId_GID-39085"}, "Ingredient": {"has_wikidataId_GID-39085"},
    "IngredientCategory": {"has_wikidataId_GID-39085"},
}

# Source priorities for single-valued properties (first = preferred) and why:
PRIORITY = {
    # name: TokTok names the branch the courier picks up from ("Broadway | Winter Garden"), maintained by the
    # outlet; OSM names are curated by mappers; Overture names come from Meta pages (often page titles).
    "name": ["toktok", "osm", "overture"],
    # type: OSM amenity tags are set by mappers; Overture categories are machine-assigned and label many
    # non-food businesses as restaurants (Phase 4 food review).
    "establishmentType": ["osm", "overture"],
    # coordinates: TokTok pickup points are used by couriers every day; OSM is surveyed by mappers;
    # Overture points come from Meta pages and are the least precise (see distance check in merge_log).
    "location": ["toktok", "osm", "overture"],
    # street address: only TokTok and Overture have one; TokTok's is written by the outlet for couriers.
    "streetAddress": ["toktok", "overture"],
    # opening hours of the place: agent values have a cited page and were collected 2026-12-09 (newest);
    # OSM opening_hours are mapper-curated; agent values found only for the whole brand come last.
    # TokTok hours are ordering (delivery) hours, a different thing: they are always kept, with source toktok.
    "openingHours": ["agent-branch", "osm", "agent-brand"],
}


def rd(p):
    with open(p, encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def wr(p, rows, fields):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def split(col, v):
    if not v:
        return []
    if col == "has_language_GID-33764":
        return [x.strip() for x in v.split("|") if x.strip()]
    if col in SPLIT:
        return [x.strip() for x in v.split(" | ") if x.strip()]
    return [v.strip()]


def norm_phone(p):
    d = re.sub(r"\D", "", p)
    if len(d) == 8:                      # local number -> +976
        d = "976" + d
    return "+" + d


def norm_url(u):
    u = u.strip()
    m = re.match(r"(?i)(https?)://([^/]+)(.*)", u)
    if not m:
        return u
    path = m.group(3).rstrip("/")
    return f"https://{m.group(2).lower().removeprefix('www.')}{path}"


NORM = {"has_phone_GID-34494": norm_phone, "has_website_GID-34126": norm_url,
        "has_socialMediaUrl_GID-34123": norm_url}


class Merger:
    def __init__(self, aligned, out):
        self.a, self.o = aligned, out
        self.cls = {f.stem.split("_")[0]: (f.stem, rd(f)) for f in (aligned / "classes").glob("*.csv")}
        self.lnk = {f.stem: rd(f) for f in (aligned / "links").glob("*.csv")}
        self.log = []
        self.entities = {}                   # class -> {id: {single col: value}}
        self.values = defaultdict(set)       # property col -> {(id, value)}
        self.links = defaultdict(set)        # link stem -> {(s, o)}

    def conflict(self, cls, ent, prop, values, chosen, rule):
        self.log.append({"class": cls, "id": ent, "property": prop,
                         "values": " || ".join(f"{s}: {v}" for s, v in values), "chosen": chosen, "rule": rule})

    # ---------- generic: no cross-source duplicates, only id dedup and multi-value split
    def copy_class(self, name):
        stem, rows = self.cls[name]
        ents = self.entities.setdefault(name, {})
        single = SINGLE.get(name, set())
        for r in rows:
            e = ents.setdefault(r["id"], {})
            for col, v in r.items():
                if col == "id" or col.startswith("_") or not v:
                    continue
                if col in single:
                    if col in e and e[col] != v:
                        self.conflict(name, r["id"], col, [("row1", e[col]), ("row2", v)], e[col], "first row kept")
                    e.setdefault(col, v)
                else:
                    for x in split(col, v):
                        self.values[col].add((r["id"], x))

    # ---------- FoodEstablishment: one entity per ubff_id, values chosen/unioned by provenance
    def merge_establishments(self):
        stem, rows = self.cls["FoodEstablishment"]
        by = defaultdict(list)
        for r in rows:
            by[r["id"]].append(r)
        ents = self.entities.setdefault("FoodEstablishment", {})
        prov = []
        for u, rs in by.items():
            src = {r["_source"]: r for r in rs}
            e = ents.setdefault(u, {})
            # name (untagged, exactly the display name) by priority; tagged names kept as given
            cand = [(s, src[s]["has_name_GID-2"]) for s in PRIORITY["name"] if s in src and src[s]["has_name_GID-2"]]
            e["has_name_GID-2"] = cand[0][1]
            if len({v for _, v in cand}) > 1:
                self.conflict("FoodEstablishment", u, "has_name_GID-2", cand, cand[0][1],
                              "priority toktok > osm > overture; other names dropped")
            for col in ("has_name_GID-2@en", "has_name_GID-2@mn"):
                for r in rs:
                    if r[col]:
                        self.values[col].add((u, r[col]))
            # establishment type (max 1)
            cand = [(s, split("has_establishmentType_GID-31834", src[s]["has_establishmentType_GID-31834"])[0])
                    for s in PRIORITY["establishmentType"] if s in src and src[s]["has_establishmentType_GID-31834"]]
            if cand:
                e["has_establishmentType_GID-31834"] = cand[0][1]
                allv = [(s, v) for s in PRIORITY["establishmentType"] if s in src
                        for v in split("has_establishmentType_GID-31834", src[s]["has_establishmentType_GID-31834"])]
                if len({v for _, v in allv}) > 1:
                    self.conflict("FoodEstablishment", u, "has_establishmentType_GID-31834", allv, cand[0][1],
                                  "priority osm > overture; max 1")
            # multi-valued: union of normalised values (phone, website, social media, dietary option)
            for col in ("has_phone_GID-34494", "has_website_GID-34126", "has_socialMediaUrl_GID-34123",
                        "has_dietaryOption_GID-40667"):
                raw = [(r["_source"], x) for r in rs for x in split(col, r[col])]
                f = NORM.get(col, lambda x: x)
                merged = sorted({f(x) for _, x in raw})
                for x in merged:
                    self.values[col].add((u, x))
                if len({x for _, x in raw}) > len(merged):
                    self.conflict("FoodEstablishment", u, col, raw, " | ".join(merged),
                                  "union after normalisation (duplicates removed)")
            for r in rs:
                prov.append({"id": u, "source": r["_source"], "source_id": r["_source_id"],
                             "source_url": r["_source_url"], "scope": r["_scope"]})
        wr(self.o / "provenance.csv", prov, ["id", "source", "source_id", "source_url", "scope"])

    # ---------- Address: exactly one per establishment
    def merge_addresses(self):
        stem, rows = self.cls["Address"]
        addr = defaultdict(list)
        for r in rows:
            addr[r["id"]].append(r)
        dist = {(r["subject"]): r["object"] for r in self.lnk["has_locatedInDistrict_GID-93733"]}
        per_place = defaultdict(list)                      # place -> [(source, row, address id)]
        for l in self.lnk["has_address_GID-45803"]:
            for r in addr[l["object"]]:
                per_place[l["subject"]].append((r["_source"], r, l["object"]))
        ents = self.entities.setdefault("Address", {})
        gaps, dconf = [], 0
        for u, cand in per_place.items():
            cand.sort(key=lambda c: PRIORITY["location"].index(c[0]))
            s, best, aid = cand[0]
            nid = f"A-{u}"
            e = {"has_latitude_GID-46263": best["has_latitude_GID-46263"],
                 "has_longitude_GID-46270": best["has_longitude_GID-46270"]}
            st = [(c[0], c[1]["has_streetAddress_GID-45807"]) for c in cand if c[1]["has_streetAddress_GID-45807"]]
            st.sort(key=lambda c: PRIORITY["streetAddress"].index(c[0]))
            if st:
                e["has_streetAddress_GID-45807"] = st[0][1]
            ents[nid] = e
            self.links["has_address_GID-45803"].add((u, nid))
            self.links["has_locatedInDistrict_GID-93733"].add((nid, dist[aid]))
            p0 = (float(best["has_latitude_GID-46263"]), float(best["has_longitude_GID-46270"]))
            far = [(c[0], round(km(p0, (float(c[1]["has_latitude_GID-46263"]),
                                        float(c[1]["has_longitude_GID-46270"]))) * 1000)) for c in cand[1:]]
            gaps += [m for _, m in far]
            ds = {dist[c[2]] for c in cand}
            if len(ds) > 1:
                dconf += 1
                self.conflict("Address", nid, "has_locatedInDistrict_GID-93733",
                              [(c[0], dist[c[2]]) for c in cand], dist[aid], "district of the chosen location")
            if len(cand) > 1:
                self.conflict("Address", nid, "location", [(c[0], f"{c[1]['has_latitude_GID-46263']},"
                                                                  f"{c[1]['has_longitude_GID-46270']}") for c in cand],
                              f"{s} (others at {', '.join(f'{x}: {m} m' for x, m in far)})",
                              "priority toktok > osm > overture")
        gaps.sort()
        self.stats["address_gap_median_m"] = gaps[len(gaps) // 2] if gaps else 0
        self.stats["address_gap_over_150m"] = sum(1 for g in gaps if g > 150)
        self.stats["address_district_conflicts"] = dconf

    # ---------- OpeningHours: TokTok ordering hours + one source of place hours per establishment
    def merge_hours(self):
        stem, rows = self.cls["OpeningHours"]
        link = defaultdict(set)
        for l in self.lnk["has_openingHours_GID-80505"]:
            link[l["object"]].add(l["subject"])
        per_place = defaultdict(lambda: defaultdict(list))      # place -> source key -> rows
        for r in rows:
            src = r["has_source_GID-35781"]
            key = f"agent-{'brand' if r['_scope'] == 'brand' else 'branch'}" if src == "agent" else src
            for u in link[r["id"]]:
                per_place[u][key].append(r)
        ents = self.entities.setdefault("OpeningHours", {})
        for u, srcs in per_place.items():
            keep = ["toktok"] if "toktok" in srcs else []
            venue = [k for k in PRIORITY["openingHours"] if k in srcs]
            if venue:
                keep.append(venue[0])
                if len(venue) > 1:
                    self.conflict("OpeningHours", u, "has_openingHours_GID-80505", [(k, f"{len(srcs[k])} rows")
                                  for k in venue], venue[0], "place hours: agent (branch) > osm > agent (brand)")
            for k in keep:
                seen = Counter()
                for r in srcs[k]:
                    base = r["id"]
                    seen[base] += 1
                    nid = base if seen[base] == 1 else f"{base}-{seen[base]}"   # 2 intervals on one day
                    e = {c: r[c] for c in SINGLE["OpeningHours"] if r[c]}
                    if "has_closesNextDay_KGE24-UBFF-0008" in e:          # xsd:boolean lexical form
                        e["has_closesNextDay_KGE24-UBFF-0008"] = e["has_closesNextDay_KGE24-UBFF-0008"].lower()
                    ents[nid] = e
                    self.links["has_openingHours_GID-80505"].add((u, nid))

    def run(self):
        self.stats = {}
        self.merge_establishments()
        self.merge_addresses()
        self.merge_hours()
        for name in self.cls:
            if name not in self.entities:
                self.copy_class(name)
        handled = {"has_address_GID-45803", "has_locatedInDistrict_GID-93733", "has_openingHours_GID-80505"}
        for stem, rows in self.lnk.items():
            if stem in handled:
                continue
            for r in rows:
                self.links[stem].add((r["subject"], r["object"]))
        self.write()

    def write(self):
        summ = []
        for name, ents in self.entities.items():
            stem = self.cls[name][0]
            cols = sorted({c for e in ents.values() for c in e})
            wr(self.o / "classes" / f"{stem}.csv", [{"id": i, **e} for i, e in sorted(ents.items())], ["id"] + cols)
            summ.append({"file": f"classes/{stem}.csv", "kind": "entities", "rows": len(ents)})
        for col, vals in sorted(self.values.items()):
            wr(self.o / "values" / f"{col}.csv", [{"id": i, "value": v} for i, v in sorted(vals)], ["id", "value"])
            summ.append({"file": f"values/{col}.csv", "kind": "values", "rows": len(vals)})
        for stem, pairs in sorted(self.links.items()):
            wr(self.o / "links" / f"{stem}.csv", [{"subject_id": s, "object_id": o} for s, o in sorted(pairs)],
               ["subject_id", "object_id"])
            summ.append({"file": f"links/{stem}.csv", "kind": "links", "rows": len(pairs)})
        wr(self.o / "merge_log.csv", self.log, ["class", "id", "property", "values", "chosen", "rule"])
        wr(self.o / "summary.csv", summ, ["file", "kind", "rows"])
        rules = Counter((r["class"], r["property"]) for r in self.log)
        for (c, p), n in sorted(rules.items()):
            print(f"conflicts {c:18} {p:36} {n}")
        for k, v in self.stats.items():
            print(k, v)
        for s in summ:
            print(f"{s['rows']:>6}  {s['file']}")


if __name__ == "__main__":
    p5 = Path(sys.argv[1])
    Merger(p5 / "data" / "aligned", p5 / "data" / "merged").run()
