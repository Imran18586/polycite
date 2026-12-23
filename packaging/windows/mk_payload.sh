#!/bin/bash
# App payload: run.py + the compiled polycite package with its pages, styles and locales.  usage: mk_payload.sh <out-folder>
# The package is shipped as .pyc files compiled by Python 3.12 (the version of the bundled runtime).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); SRC=$(dirname "$(dirname "$HERE")")
OUT=${1:?usage: mk_payload.sh <out-folder>}; PY312=${PY312:-python3.12}
"$PY312" -c 'import sys; assert sys.version_info[:2] == (3, 12), "PY312 must be a Python 3.12"'
"$PY312" "$SRC/tools/prepare_source.py"
# the main page is always rebuilt from its parts, so the page and ui/ can never drift apart
cat "$SRC/ui/part1.html" "$SRC/ui/part2.js" "$SRC/ui/part3.js" "$SRC/ui/part4.js" | cmp -s - "$SRC/polycite/static/index.html" \
  || { echo "polycite/static/index.html is not the concatenation of ui/part1.html ... part4.js: rebuild it (see README)"; exit 1; }
rm -rf "$OUT"; mkdir -p "$OUT"
cp "$HERE/run.py" "$OUT/run.py"
cp -R "$SRC/polycite" "$OUT/polycite"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
"$PY312" -I -m compileall -q -b --invalidation-mode unchecked-hash "$OUT/polycite" >/dev/null
find "$OUT/polycite" -name "*.py" -delete
du -sh "$OUT"
