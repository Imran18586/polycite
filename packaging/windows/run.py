"""PolyCite start-up: sets up logging and starts the app."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.stdout is None or sys.stderr is None:
    if sys.platform == "win32":
        logdir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "PolyCite")
    else:
        logdir = os.path.join(os.path.expanduser("~"), "Library", "Logs")
    try:
        os.makedirs(logdir, exist_ok=True)
        log = open(os.path.join(logdir, "PolyCite.log"), "a", encoding="utf-8", buffering=1)
    except OSError:
        log = open(os.devnull, "w")
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log
sys.path.insert(0, HERE)
from polycite.app import main  # noqa: E402

main()
