#!/bin/bash
# Builds PolyCite for Windows, on Linux: the program folder, the installer and the portable ZIP.
#   bash packaging/windows/build_win.sh     (downloads the Windows Python runtime listed in win_runtime.txt)
# Needs: python3.12 (or PY312=...), pip, python3 with zstandard, x86_64-w64-mingw32-gcc + windres, makensis, zip, curl.
# Result: build/win-out/PolyCite-1.0.0-Setup-windows.exe and build/win-out/PolyCite-1.0.0-windows-portable.zip
# The program inside stays PolyCite.exe (the Word add-in and the "ready for Word" helper start it by that name);
# everything the user sees says PolyCite.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); PKG=$(dirname "$HERE"); SRC=$(dirname "$PKG")
B=${POLYCITE_BUILD:-$SRC/build}; PY312=${PY312:-python3.12}; export PY312
OUT=$B/win-out; W=$B/win/PolyCite; RT=${POLYCITE_WIN_RUNTIME:-$B/win-runtime-packages}
rm -rf "$B/win" "$B/stage" "$OUT"; mkdir -p "$W" "$OUT" "$B/stage" "$RT"
"$PY312" -c 'import sys; assert sys.version_info[:2] == (3, 12), "PY312 must be Python 3.12"'

# ---- the page is always rebuilt from its parts
cat "$SRC/ui/part1.html" "$SRC/ui/part2.js" "$SRC/ui/part3.js" "$SRC/ui/part4.js" > "$SRC/polycite/static/index.html"
bash "$HERE/mk_payload.sh" "$B/payload"

# ---- the Windows Python runtime (conda-forge packages, checked against their SHA-256)
grep -v '^#' "$HERE/win_runtime.txt" | while read -r f sum _; do
  [ -f "$RT/$f" ] || curl -sSfL --retry 3 -o "$RT/$f" "https://conda.anaconda.org/conda-forge/win-64/$f"
  echo "$sum  $RT/$f" | sha256sum -c --quiet -
done
runtime_files=()
while read -r package rest; do
  [[ -z "$package" || "$package" == '#'* ]] && continue
  runtime_files+=("$RT/$package")
done < "$HERE/win_runtime.txt"
"$PY312" "$HERE/extract_conda.py" "$B/stage" "${runtime_files[@]}"
mkdir -p "$W/runtime"
cp "$B/stage"/python.exe "$B/stage"/pythonw.exe "$B/stage"/python3*.dll "$W/runtime/"
cp -R "$B/stage/DLLs" "$B/stage/Lib" "$W/runtime/"
# the libraries Python's own modules need (ssl, sqlite, ctypes, bz2, lzma, zlib, expat, decimal) and the Visual C++
# runtime sit next to python.exe, where Windows looks for them first
cp "$B/stage"/Library/bin/*.dll "$W/runtime/"
cp "$B/stage"/vcruntime140*.dll "$B/stage"/msvcp140*.dll "$B/stage"/vcomp140.dll "$W/runtime/" 2>/dev/null || true
rm -f "$W/runtime"/openssl.exe "$W/runtime"/api-ms-win-*.dll "$W/runtime"/ucrtbase.dll
cd "$W/runtime"
rm -rf Scripts include libs tcl BUILD python Lib/test Lib/idlelib Lib/tkinter Lib/turtledemo Lib/ensurepip Lib/lib2to3 Lib/venv \
       Lib/site-packages/* DLLs/_tkinter.pyd DLLs/tcl*.dll DLLs/tk*.dll DLLs/_test*.pyd DLLs/xxlimited*.pyd 2>/dev/null || true
find . -name "__pycache__" -type d -prune -exec rm -rf {} +
mkdir -p Lib/site-packages

# ---- packages (Windows wheels from PyPI; proxy_tools is source only, so its wheel is made first)
mkdir -p "$B/wheels"
"$PY312" -m pip wheel --quiet --disable-pip-version-check --no-deps -w "$B/wheels" proxy_tools
"$PY312" -m pip install --quiet --disable-pip-version-check --no-deps --no-compile --only-binary=:all: --find-links "$B/wheels" \
    --platform win_amd64 --python-version 3.12 --implementation cp --abi cp312 --abi abi3 --abi none \
    --target "$W/runtime/Lib/site-packages" -r "$PKG/requirements-win.txt"
"$PY312" -m pip list --path "$W/runtime/Lib/site-packages" --format=freeze --disable-pip-version-check > "$OUT/windows-packages.txt"
cd Lib/site-packages
find . -type d \( -name tests -o -name __pycache__ \) -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf bin; find . -name "*.pyi" -delete; find . -name "*.pxd" -delete
rm -f webview/lib/pywebview-android.jar
cd "$W/runtime"
"$PY312" -I -m compileall -q -j1 --invalidation-mode unchecked-hash Lib >/dev/null || true

# ---- the app, the launcher, the read-me
cp -R "$B/payload" "$W/app"
cp "$PKG/polycite.ico" "$W/polycite.ico"
bash "$HERE/launcher/build.sh" PolyCite "PolyCite 1.0.0" "$PKG/polycite.ico" "$W/PolyCite.exe"
cp "$PKG/README_win.txt" "$W/READ ME.txt"
du -sh "$W"

# ---- portable ZIP and installer
(cd "$B/win" && zip -q -r -9 "$OUT/PolyCite-1.0.0-windows-portable.zip" PolyCite)
N=$B/nsis; rm -rf "$N"; mkdir -p "$N/out"
cp "$HERE/polycite.nsi" "$PKG/polycite.ico" "$HERE/wizard.bmp" "$HERE/header.bmp" "$N/"
ln -s "$B/win" "$N/win"
(cd "$N" && makensis -V2 polycite.nsi)
mv "$N/out/PolyCite-1.0.0-Setup-windows.exe" "$OUT/"
ls -la "$OUT"
