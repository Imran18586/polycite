#!/bin/bash
# Installs PolyCite's packages on a Mac build machine, choosing the builds that also run on older macOS
# (Apple Silicon: macOS 12 and later; Intel: macOS 10.15 and later). Without this, pip picks packages made for the
# build machine's own, newest macOS, and the app would refuse to start on older Macs.
set -euo pipefail
cd "$(dirname "$0")/.."
ARCH=$(uname -m)
SITE=$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
if [ "$ARCH" = arm64 ]; then V="12_0 11_0"; else V="11_0 10_15 10_14 10_13 10_12 10_11 10_10 10_9"; fi
TAGS=""; for v in $V; do TAGS="$TAGS --platform macosx_${v}_$ARCH"; done
for v in 12_0 11_0 10_15 10_14 10_13 10_12 10_11 10_10 10_9; do
  [ "$ARCH" = x86_64 ] && [ "$v" = 12_0 ] || TAGS="$TAGS --platform macosx_${v}_universal2"; done
mkdir -p build/wheels
python -m pip wheel --quiet --no-deps -w build/wheels proxy_tools
python -m pip install --upgrade --no-deps --only-binary=:all: --find-links build/wheels $TAGS \
    --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none --target "$SITE" -r packaging/requirements-mac.txt
python -c "import flask, webview, pypdf, fpdf, PIL, cryptography, objc; print('packages ready: fpdf2', fpdf.__version__, 'pywebview', webview.__version__ if hasattr(webview, '__version__') else '')"
