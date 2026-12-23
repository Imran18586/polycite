"""Restore PDF.js font tables and Word icons from the bundled, offline resources."""
import hashlib
from pathlib import Path, PurePosixPath
import zipfile

ROOT = Path(__file__).resolve().parents[1]
RESOURCE_DIGEST = "1f1db2bbe221ad05dfa10283b275448e0f4c0923cd585fef833033084776e5ed"


def prepare():
    bundle = ROOT / "tools" / "static-resources.zip"
    if not bundle.is_file() or hashlib.sha256(bundle.read_bytes()).hexdigest() != RESOURCE_DIGEST:
        raise SystemExit("Missing or changed tools/static-resources.zip. Upload the original tools folder again.")
    base = ROOT / "polycite" / "static"
    with zipfile.ZipFile(bundle) as z:
        members = z.infolist()
        for member in members:
            relative = PurePosixPath(member.filename)
            target = base / relative
            if not target.resolve().is_relative_to(base.resolve()) or relative.parent.as_posix() not in {
                    "vendor/cmaps", "vendor/standard_fonts", "word"}:
                raise SystemExit("Unexpected resource path")
            data = z.read(member)
            if target.is_file() and target.read_bytes() == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    print("Checked", len(members), "PDF and Word resources.")


if __name__ == "__main__":
    prepare()
