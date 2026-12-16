#!/usr/bin/env bash
# Rebuild the UB Food Finder KG from data/aligned/ and ontology/ (run from the repository root).
set -euo pipefail
PY=${PY:-python3}
for s in merge_entities build_mapping build_kg validate_kg run_cqs kg_stats; do
  echo "== $s"; "$PY" -I "scripts/$s.py" "$PWD"
done
