"""User-approved downloads from one publisher-controlled GitHub release channel."""
import hashlib
import json
import subprocess
import platform
import re
import ssl
import tempfile
import threading
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

import certifi

from . import __version__
from .release_channel import REPOSITORY

LOCK = threading.Lock()
GITHUB = {"api.github.com", "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"}


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != "https" or target.netloc not in GITHUB:
            raise ValueError("Unexpected update server. Download stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url):
    context = ssl.create_default_context(cafile=certifi.where())
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SafeRedirect(),
                                        urllib.request.HTTPSHandler(context=context))
    return opener.open(urllib.request.Request(url, headers={"User-Agent": f"PolyCite/{__version__}"}), timeout=18)


def version(tag):
    if not isinstance(tag, str) or not re.fullmatch(r"v?[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", tag):
        raise ValueError("Expected a stable release tag such as v1.0.1.")
    return tuple(int(n) for n in tag.lstrip("v").split("."))


def filename(v):
    if platform.system() == "Windows":
        return f"PolyCite-{v}-Setup-windows.exe"
    if platform.system() == "Darwin":
        cpu = "AppleSilicon" if platform.machine() == "arm64" else "Intel"
        return f"PolyCite-{v}-mac-{cpu}.pkg"
    return None


def valid_repo(repo):
    return isinstance(repo, str) and bool(re.fullmatch(r"[A-Za-z0-9-]{1,39}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}", repo))


def check(repo=None):
    repo = REPOSITORY or repo
    if not valid_repo(repo):
        return dict(available=False, message="Enter the public GitHub repository provided by the PolyCite publisher to enable automatic checks.")
    with _get(f"https://api.github.com/repos/{repo}/releases/latest") as response:
        release = json.loads(response.read(2_000_000))
    tag = release["tag_name"]
    if release.get("draft") or release.get("prerelease") or version(tag) <= version(__version__):
        return dict(available=False, message=f"PolyCite {__version__} is up to date.")
    v = tag.lstrip("v")
    name = filename(v)
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    for asset in release["assets"]:
        if name and asset["name"] == name and asset.get("browser_download_url") == url:
            digest = asset.get("digest") or ""
            size = asset.get("size", 0)
            if not re.fullmatch("sha256:[a-f0-9]{64}", digest) or not 0 < size <= 1024**3:
                raise ValueError("This release lacks a valid SHA-256 digest or file size.")
            return dict(available=True, latest=v, name=name, url=url, size=size, sha256=digest[7:],
                        message=f"PolyCite {v} is available for this computer.")
    return dict(available=False, message=f"Version {v} has no matching installer for this computer.")


def download(requested, folder, repo=None):
    """Re-resolve the release so no local request can choose a URL, digest or filename."""
    if not LOCK.acquire(blocking=False):
        raise ValueError("An update download is already running.")
    try:
        info = check(repo)
        if not info["available"] or requested != info["latest"]:
            raise ValueError("Release changed. Check for updates again.")
        directory = Path(tempfile.mkdtemp(prefix="PolyCite-", dir=folder))
        path = directory / info["name"]
        temp = path.with_suffix(".part")
        try:
            sha = hashlib.sha256()
            count = 0
            with _get(info["url"]) as response, temp.open("xb") as stream:
                while chunk := response.read(256 * 1024):
                    count += len(chunk)
                    if count > info["size"]:
                        raise ValueError("Unexpected installer size.")
                    sha.update(chunk)
                    stream.write(chunk)
            if count != info["size"] or sha.hexdigest() != info["sha256"]:
                raise ValueError("Installer verification failed. The download was discarded.")
            # Preserve the operating system's checks when the user opens the downloaded installer.
            if platform.system() == "Windows":
                with open(str(temp) + ":Zone.Identifier", "w", encoding="ascii") as f:
                    f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
            elif platform.system() == "Darwin":
                import time
                subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine",
                                f"0083;{int(time.time()):x};PolyCite;", str(temp)], check=True)
            temp.rename(path)
            return str(path)
        except Exception:
            temp.unlink(missing_ok=True)
            directory.rmdir()
            raise
    finally:
        LOCK.release()
