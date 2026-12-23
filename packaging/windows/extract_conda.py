"""Unpacks .conda packages (a zip with zstd-compressed tar files) into one folder. Usage: extract_conda.py OUT PKG..."""
import io
import sys
import tarfile
import zipfile

import zstandard

out = sys.argv[1]
for pkg in sys.argv[2:]:
    with zipfile.ZipFile(pkg) as z:
        for name in z.namelist():
            if name.startswith("pkg-") and name.endswith(".tar.zst"):
                data = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(z.read(name))).read()
                with tarfile.open(fileobj=io.BytesIO(data)) as t:
                    t.extractall(out, filter="data")
