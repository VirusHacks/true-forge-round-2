#!/bin/bash
# Build clean, ready-to-upload practice ZIPs in runs/demo-zips/ for rehearsing the live stage demo.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$ROOT/runs/demo-zips"
mkdir -p "$OUT"

pack() {
  local src="$1"
  local dest="$2"
  rm -f "$dest"
  (cd "$src" && zip -qr "$dest" .)
  echo "built: $dest ($(du -h "$dest" | cut -f1))"
}

pack "$ROOT/cases/samples/G2/case" "$OUT/G2_practice.zip"
pack "$ROOT/cases/samples/G3/case" "$OUT/G3_practice.zip"
pack "$ROOT/cases/scanned/S1/case" "$OUT/S1_scanned_practice.zip"
pack "$ROOT/cases/samples/G1/case" "$OUT/G1_practice.zip"
if [ -d "$ROOT/cases/hard-2/case" ]; then
  pack "$ROOT/cases/hard-2/case" "$OUT/hard2_practice.zip"
fi
echo ""
echo "Practice ZIPs ready in: $OUT"
echo "Existing rehearsal ZIPs: $ROOT/runs/rehearsal-zips/ (S31N.zip, S31H.zip)"
