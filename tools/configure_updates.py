"""Optionally lock the release channel into this build, before packaging."""
import os
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from polycite.updates import valid_repo

repo = os.environ.get("POLYCITE_UPDATE_REPO", "").strip()
if repo:
    if not valid_repo(repo):
        raise SystemExit("POLYCITE_UPDATE_REPO must be owner/repository")
    (ROOT / "polycite/release_channel.py").write_text(f"REPOSITORY = {repo!r}\n", encoding="utf8")
    print("Publisher channel set to", repo)
else:
    print("Using the channel in release_channel.py or the in-app Updates setting.")
