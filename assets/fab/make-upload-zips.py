"""Build the Fab upload packages.

Fab distributes product files from its own platform (external download links are not a
distribution method), and for Unreal Engine formats it expects a .zip containing the
plugin folder — one upload per engine version. Fab also auto-builds code plugins per
selected engine version.

These zips are the released plugin packages PLUS the offline MCP server (extracted package
folder, because Fab's Unreal Engine format rejects embedded .tgz archives) and a quick-start
note inside the plugin folder, so a Fab buyer gets everything in one download:

    UEMCPBridge/...                          (identical to the GitHub Release package)
    UEMCPBridge/Server/uemcp-server/...      (extracted uemcp-server-0.2.0.tgz; npm installs
                                              offline from this folder)
    UEMCPBridge/Server/INSTALL.md

Run: python assets/fab/make-upload-zips.py
"""
import pathlib
import shutil
import tarfile
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
DIST = ROOT / "dist-release"
OUT = ROOT / "assets" / "fab" / "upload"
OUT.mkdir(parents=True, exist_ok=True)

INSTALL = """# UEMCP - quick start / 快速开始

1. Copy the `UEMCPBridge` folder into `<YourProject>/Plugins/` (create `Plugins` if needed).
   把 `UEMCPBridge` 文件夹拷进 `<你的工程>/Plugins/`（没有就新建）。
2. Install the MCP server (Node.js >= 20; fully offline, no npm registry access):
   安装 MCP Server（需 Node.js >= 20；完全离线，不访问 npm registry）：
       npm i -g ./UEMCPBridge/Server/uemcp-server
3. Launch the Unreal Editor (5.4.x or 5.7.x). The plugin starts a local bridge on
   127.0.0.1:18778; the MCP server listens on 127.0.0.1:18777.
   启动编辑器。插件在 127.0.0.1:18778 起桥接，MCP Server 监听 127.0.0.1:18777。
4. Point any MCP client at `http://127.0.0.1:18777/mcp` (or run `uemcp --transport stdio`).
   任意 MCP 客户端连 `http://127.0.0.1:18777/mcp`（或 `uemcp --transport stdio`）。

Safety / 安全: the server starts read-only by default; write / console / python / reflection
capabilities are explicit opt-ins on both the server policy and the bridge settings.
默认只读；写/控制台/Python/反射需在 Server 策略与 Bridge 配置两侧显式开启。

Docs, source, issues: https://github.com/KyuuKyuuStone/UEMCP-OpenSource
The optional C++ module `UEMCPRuntime` compiles on first editor load (needs the matching
engine C++ toolchain). Without it, affected actions report CAPABILITY_UNAVAILABLE.
可选 C++ 模块首载编译；缺失时相关动作报 CAPABILITY_UNAVAILABLE，不假成功。

Unreal and Unreal Engine are trademarks of Epic Games, Inc. This is an independent
community tool, not affiliated with or endorsed by Epic Games, Inc.
"""


def main():
    tgz = DIST / "uemcp-server-0.2.0.tgz"
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="uemcp-fab-server-"))
    with tarfile.open(tgz, "r:gz") as t:
        t.extractall(tmp, filter="data")
    pkg = tmp / "package"
    for engine in ("5.4", "5.7", "5.8"):
        src = DIST / ("UEMCPBridge-%s.zip" % engine)
        dst = OUT / ("UEMCPBridge-%s-fab.zip" % engine)
        with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                zout.writestr(item, zin.read(item.filename))
            for f in sorted(pkg.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(pkg).as_posix()
                    zout.writestr("UEMCPBridge/Server/uemcp-server/" + rel, f.read_bytes())
            zout.writestr("UEMCPBridge/Server/INSTALL.md", INSTALL)
        print(dst.name, dst.stat().st_size, "bytes")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()