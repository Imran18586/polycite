"""Entry point for the packaged desktop app (PolySEM)."""
import os
import sys


def _log_file() -> str:
    if sys.platform == "win32":
        folder = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "PolySEM")
    elif sys.platform == "darwin":
        folder = os.path.join(os.path.expanduser("~"), "Library", "Logs")
    else:
        folder = os.path.join(os.path.expanduser("~"), ".polysem")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "PolySEM.log")


# A windowed (no console) build has no stdout/stderr: messages go to a log file that a user can send
# with a problem report (About > Copy problem report). The log is cut back when it grows past 2 MB.
if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
    try:
        path = _log_file()
        if os.path.isfile(path) and os.path.getsize(path) > 2_000_000:
            with open(path, "rb") as f:
                f.seek(-500_000, 2)
                tail = f.read()
            with open(path, "wb") as f:
                f.write(tail)
        log = open(path, "a", encoding="utf-8", buffering=1)
        os.environ["POLYSEM_LOG"] = path
    except OSError:
        log = open(os.devnull, "w")
    sys.stdout = log if sys.stdout is None or getattr(sys, "frozen", False) else sys.stdout
    sys.stderr = log if sys.stderr is None or getattr(sys, "frozen", False) else sys.stderr

from polysem.app import main  # noqa: E402

if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
