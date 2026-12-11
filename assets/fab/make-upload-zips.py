"""Build the Fab upload packages.

Fab distributes product files from its own platform (external download links are not a
distribution method), and for Unreal Engine formats it expects a .zip containing the
plugin folder - one upload per engine version. Fab also auto-builds code plugins per
selected engine version.

Since Fab TRC round 2 (2026-12-10) the upload package is exactly the released plugin
package: no licence file, no maintainer tests, no Node server. The MCP server is a
separate free download (GitHub Releases) that the product page links to, because Fab
requires third-party code to live in a clearly marked folder and rejects licence
content inside a product.

    UEMCPBridge/
        UEMCPBridge.uplugin          (EngineVersion injected per engine version)
        Config/FilterPlugin.ini      (declares the extra files distributed)
        Content/Python/...           (bridge core - the only Python in the package)
        Source/UEMCPRuntime/...      (optional C++ editor module)
        Resources/Icon128.png
        README.md  AI-USAGE-GUIDE.md  COMPAT-UE57.md

Run: python assets/fab/make-upload-zips.py
"""
import pathlib
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
DIST = ROOT / "dist-release"
OUT = ROOT / "assets" / "fab" / "upload"
OUT.mkdir(parents=True, exist_ok=True)

ENGINES = ("5.4", "5.7", "5.8")

FORBIDDEN_PREFIXES = (
    "UEMCPBridge/Tests/",
    "UEMCPBridge/Tools/",
    "UEMCPBridge/Server/",
    "UEMCPBridge/LICENSE",
)
REQUIRED = (
    "UEMCPBridge/UEMCPBridge.uplugin",
    "UEMCPBridge/Config/FilterPlugin.ini",
    "UEMCPBridge/Content/Python/uemcp_bridge/server.py",
    "UEMCPBridge/Source/UEMCPRuntime/UEMCPRuntime.Build.cs",
    "UEMCPBridge/Resources/Icon128.png",
    "UEMCPBridge/README.md",
    "UEMCPBridge/README-EN.md",
    "UEMCPBridge/AI-USAGE-GUIDE.md",
    "UEMCPBridge/COMPAT-UE57.md",
)


def verify(path):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        for name in names:
            if name.startswith(FORBIDDEN_PREFIXES):
                raise SystemExit("%s: forbidden entry %s" % (path.name, name))
            if ".pytest_cache" in name or "__pycache__" in name:
                raise SystemExit("%s: cache entry %s" % (path.name, name))
            if name.endswith(".py") and not name.startswith("UEMCPBridge/Content/Python/"):
                raise SystemExit("%s: Python outside Content/Python: %s" % (path.name, name))
        for must in REQUIRED:
            if must not in names:
                raise SystemExit("%s: missing required entry %s" % (path.name, must))
        for name in names:
            if name.endswith("/"):
                continue
            if pathlib.Path(name).suffix in (".py", ".h", ".cpp", ".cs", ".md", ".ini", ".json"):
                text = z.read(name).decode("utf-8", "replace")
                if "SPDX-License-Identifier" in text:
                    raise SystemExit("%s: SPDX header in %s" % (path.name, name))
    return len(names)


def main():
    for engine in ENGINES:
        src = DIST / ("UEMCPBridge-%s.zip" % engine)
        if not src.is_file():
            raise SystemExit("missing release package: %s" % src)
        dst = OUT / ("UEMCPBridge-%s-fab.zip" % engine)
        shutil.copyfile(src, dst)
        entries = verify(dst)
        print(dst.name, dst.stat().st_size, "bytes,", entries, "entries")


if __name__ == "__main__":
    main()
