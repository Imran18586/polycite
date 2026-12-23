"""Builds PolyCite for the Mac it runs on (Apple Silicon or Intel):

    bash packaging/mac_packages.sh      (once: PolyCite's packages, in builds that also run on older macOS)
    python packaging/build_app.py

Result: dist/PolyCite.app  and  dist/PolyCite-1.0.0-mac-<AppleSilicon|Intel>.dmg and .pkg
(Windows is built on Linux by packaging/windows/build_win.sh, because the Word add-in and the "ready for Word"
helper start PolyCite.exe next to its runtime folder.)

The GitHub workflow (.github/workflows/main.yml) runs this on Apple Silicon and Intel Macs, then starts the app from
the disk image and uses it (packaging/app_smoke_test.py).

Without certificates, macOS may block the ad hoc app and unsigned installer. With an Apple Developer ID (set MACOS_SIGN_IDENTITY, and APPLE_ID,
APPLE_TEAM_ID, APPLE_APP_PASSWORD for notarisation) the app opens with no warning at all."""
import os
from pathlib import Path
VERSION = "1.0.0"
import platform
import plistlib
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "packaging")
NAME = "PolyCite"
DIST = os.path.join(ROOT, "dist")
SYSTEM = platform.system()


def sh(*cmd, check=True, **kw):
    print("+",cmd[0],flush=True)
    return subprocess.run([str(c) for c in cmd], check=check, **kw)


def build_page():
    """The main page is always rebuilt from its parts (ui/part1.html ... part4.js)."""
    with open(os.path.join(ROOT, "polycite", "static", "index.html"), "wb") as out:
        for part in ("part1.html", "part2.js", "part3.js", "part4.js"):
            with open(os.path.join(ROOT, "ui", part), "rb") as f:
                out.write(f.read())


def pyinstaller():
    sh(sys.executable, os.path.join(ROOT, "tools", "prepare_source.py"))
    build_page()
    sep = ";" if SYSTEM == "Windows" else ":"
    args = [os.path.join(PKG, "windows", "run.py"), "--noconfirm", "--clean", "--name", NAME,
            "--distpath", DIST, "--workpath", os.path.join(ROOT, "build", "pyinstaller"), "--specpath", os.path.join(ROOT, "build"),
            "--paths", ROOT,
            "--add-data", f"{os.path.join(ROOT, 'polycite', 'static')}{sep}polycite/static",
            "--add-data", f"{os.path.join(ROOT, 'polycite', 'data')}{sep}polycite/data",
            "--collect-submodules", "polycite", "--collect-all", "webview", "--collect-all", "fpdf",
            "--collect-submodules", "pypdf", "--hidden-import", "certifi", "--collect-data", "certifi",
            "--exclude-module", "tkinter", "--exclude-module", "matplotlib", "--exclude-module", "IPython",
            "--exclude-module", "pytest", "--exclude-module", "PyQt5", "--exclude-module", "PyQt6", "--exclude-module", "PySide6",
            "--exclude-module", "gi", "--exclude-module", "qtpy", "--exclude-module", "numpy"]
    if SYSTEM == "Darwin":
        args += ["--windowed", "--icon", os.path.join(PKG, "PolyCite.icns"), "--osx-bundle-identifier", "com.acpublishers.polycite"]
    import PyInstaller.__main__ as pi
    pi.run(args)


# ------------------------------------------------------------------------------------------------ Mac
def mach_o_min_os(app: str) -> str:
    """The newest 'minimum macOS' among the program files of the app: the app cannot run on anything older."""
    best = (10, 13)
    for root, _, files in os.walk(app):
        for f in files:
            p = os.path.join(root, f)
            if os.path.islink(p):
                continue
            with open(p, "rb") as h:
                if h.read(4) not in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xce\xfa\xed\xfe"):
                    continue
            out = subprocess.run(["otool", "-l", p], capture_output=True, text=True).stdout
            for v in re.findall(r"\bminos (\d+)\.(\d+)", out) + re.findall(r"\bversion (\d+)\.(\d+)\n\s*sdk", out):
                best = max(best, (int(v[0]), int(v[1])))
    return f"{best[0]}.{best[1]}"


def mac():
    app = os.path.join(DIST, NAME + ".app")
    arch = platform.machine()
    label = "AppleSilicon" if arch == "arm64" else "Intel"
    minos = mach_o_min_os(app)
    print(f"{NAME}.app ({arch}) needs macOS {minos} or later", flush=True)
    plist_path = os.path.join(app, "Contents", "Info.plist")
    with open(plist_path, "rb") as f:
        pl = plistlib.load(f)
    pl.update({"CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleShortVersionString": "1.0.0", "CFBundleVersion": VERSION,
               "LSMinimumSystemVersion": minos, "NSHighResolutionCapable": True, "NSRequiresAquaSystemAppearance": False,
               "LSApplicationCategoryType": "public.app-category.education",
               "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True, "NSAllowsArbitraryLoads": True},
               "NSHumanReadableCopyright": "PolyCite. Academic Consultant & Publishers (AC Publishers).",
               "CFBundleDocumentTypes": [{"CFBundleTypeName": "Reference file (RIS, EndNote, BibTeX, PubMed)", "CFBundleTypeRole": "Viewer",
                                          "LSHandlerRank": "Default", "CFBundleTypeExtensions": ["ris", "enw", "bib", "bibtex", "nbib"]}]})
    with open(plist_path, "wb") as f:
        plistlib.dump(pl, f)
    ident = os.environ.get("MACOS_SIGN_IDENTITY", "").strip()
    if ident:      # Developer ID: hardened runtime, as notarisation requires
        sh("codesign", "--force", "--deep", "--options", "runtime", "--timestamp",
           "--entitlements", os.path.join(PKG, "entitlements.plist"), "--sign", ident, app)
    else:          # ad hoc: every file signed (Apple Silicon refuses unsigned code), no certificate needed
        sh("codesign", "--force", "--deep", "--sign", "-", app)
    sh("codesign", "--verify", "--deep", "--strict", "--verbose=2", app)
    # the disk image: the app, a link to Applications and the instructions
    stage = os.path.join(ROOT, "build", "dmg")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    sh("ditto", app, os.path.join(stage, NAME + ".app"))
    os.symlink("/Applications", os.path.join(stage, "Applications"))
    shutil.copy(os.path.join(PKG, "READ ME FIRST (mac).txt"), os.path.join(stage, "READ ME FIRST.txt"))
    dmg = os.path.join(DIST, f"PolyCite-1.0.0-mac-{label}.dmg")
    if os.path.exists(dmg):
        os.remove(dmg)
    sh("hdiutil", "create", "-volname", NAME, "-srcfolder", stage, "-ov", "-format", "UDZO", "-fs", "HFS+", dmg)
    if ident:
        sh("codesign", "--force", "--sign", ident, "--timestamp", dmg)
        if all(os.environ.get(k) for k in ("APPLE_ID", "APPLE_TEAM_ID", "APPLE_APP_PASSWORD")):
            sh("xcrun", "notarytool", "submit", dmg, "--apple-id", os.environ["APPLE_ID"], "--team-id", os.environ["APPLE_TEAM_ID"],
               "--password", os.environ["APPLE_APP_PASSWORD"], "--wait")
            sh("xcrun", "stapler", "staple", dmg)
    sh("hdiutil", "verify", dmg)
    with open(os.path.join(DIST, f"mac-{label}-min-macos.txt"), "w") as f:
        f.write(minos + "\n")
    print("built", dmg, flush=True)
    # A non-relocatable component replaces the app bundle rather than merging old and new files.
    root = Path(ROOT) / "build" / "payload"
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    sh("ditto", app, root / "PolyCite.app")
    plist = root.parent / "component.plist"
    plist.write_bytes(plistlib.dumps([dict(RootRelativeBundlePath="PolyCite.app", BundleIsRelocatable=False,
                                        BundleIsVersionChecked=True, BundleOverwriteAction="upgrade",
                                        BundleHasStrictIdentifier=True)]))
    scripts = Path(PKG) / "mac-scripts"
    (scripts / "preinstall").chmod(0o755)
    (scripts / "postinstall").chmod(0o755)
    installer = Path(DIST) / f"PolyCite-{VERSION}-mac-{label}.pkg"
    sign = os.environ.get("MACOS_INSTALLER_IDENTITY", "").strip()
    sh("pkgbuild", "--root", root, "--component-plist", plist, "--install-location", "/Applications",
       "--identifier", "com.acpublishers.polycite.installer", "--version", VERSION, "--scripts", scripts,
       *(["--sign", sign, "--timestamp"] if sign else []), installer)
    if sign and ident and all(os.environ.get(k) for k in ("APPLE_ID", "APPLE_TEAM_ID", "APPLE_APP_PASSWORD")):
        sh("xcrun", "notarytool", "submit", installer, "--apple-id", os.environ["APPLE_ID"], "--team-id",
           os.environ["APPLE_TEAM_ID"], "--password", os.environ["APPLE_APP_PASSWORD"], "--wait")
        sh("xcrun", "stapler", "staple", installer)
    sh("pkgutil", "--payload-files", installer, stdout=subprocess.DEVNULL)





if __name__ == "__main__":
    pyinstaller()
    if SYSTEM == "Darwin":
        mac()
