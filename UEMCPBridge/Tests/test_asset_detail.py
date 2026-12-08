# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""asset.detail self-check (Batch 3, P1-5).

Locks: identity + diskSize + readable properties (C++ ExportText) + optional
registry relations; without the C++ module properties carry a reason code +
warning (never a silent empty success); missing asset -> ASSET_NOT_FOUND.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


class _Asset(object):
    def get_path_name(self):
        return "/Game/Meshes/SM_Rock.SM_Rock"

    def get_name(self):
        return "SM_Rock"

    def get_class(self):
        return types.SimpleNamespace(
            get_name=lambda: "StaticMesh",
            get_path_name=lambda: "/Script/Engine.StaticMesh")


class _Lib(object):
    def get_asset_properties(self, asset):
        return ["LODCount:IntProperty:3", "MaterialName:StrProperty:/Game/M.M",
                "bAllowCPUAccess:BoolProperty:False"]


class _AssetData(object):
    def get_tag_value(self, key):
        return "20480" if key == "AssetFileSize" else ""


class _Registry(object):
    def get_asset_by_object_path(self, soft, flag):
        return _AssetData()


def _install(with_lib=True, asset=None):
    mod = types.ModuleType("unreal")
    mod.SoftObjectPath = lambda p: p
    sys.modules["unreal"] = mod
    from uemcp_bridge.handlers import asset_detail
    asset_detail.load_asset = lambda path: asset
    asset_detail.runtime_lib = lambda: (_Lib() if with_lib else None)
    asset_detail._registry = lambda: _Registry()
    asset_detail._check_registry_ready = lambda reg: None
    asset_detail._ensure_asset_search = lambda reg: None
    asset_detail._dependency_options = lambda flags: (object(), [])
    asset_detail._collect_relations = lambda reg, opt, pkg, dep, ref, warns: (
        ["/Game/M.M"] if dep else [], ["/Game/Maps/L.L"] if ref else [])
    return asset_detail


class _Server(object):
    pass


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    # --- with C++ lib: properties parsed ---
    ad = _install(True, _Asset())
    res = ad.handle(_Server(), {"assetPath": "/Game/Meshes/SM_Rock.SM_Rock"})
    d = res.data
    if d.get("class") != "StaticMesh" or d.get("packageName") != "/Game/Meshes/SM_Rock":
        failures.append("identity wrong: %r" % d)
    elif d.get("diskSize") != 20480:
        failures.append("diskSize wrong: %r" % d.get("diskSize"))
    elif d.get("propertyCount") != 3 or d["properties"][0]["name"] != "LODCount":
        failures.append("properties wrong: %r" % d.get("properties"))
    elif d["properties"][0]["type"] != "IntProperty" or d["properties"][0]["value"] != "3":
        failures.append("property type/value split wrong: %r" % d["properties"][0])
    elif d.get("unavailable"):
        failures.append("with lib should have no unavailable: %r" % d.get("unavailable"))
    else:
        print("ASSET_DETAIL_CPP ok class=StaticMesh diskSize=20480 properties=3")

    # --- without lib: reason + warning, identity kept ---
    ad2 = _install(False, _Asset())
    res2 = ad2.handle(_Server(), {"assetPath": "/Game/Meshes/SM_Rock.SM_Rock"})
    d2 = res2.data
    if d2.get("class") != "StaticMesh":
        failures.append("no-lib identity lost: %r" % d2)
    elif not any(u["reason"] == "CPP_MODULE_UNAVAILABLE" for u in d2.get("unavailable", [])):
        failures.append("no-lib missing reason: %r" % d2.get("unavailable"))
    elif not any("ASSET_DETAIL_PARTIAL" in w for w in res2.warnings):
        failures.append("no-lib missing warning: %r" % res2.warnings)
    else:
        print("ASSET_DETAIL_DEGRADE ok identity kept + reason + warning")

    # --- relations ---
    ad3 = _install(True, _Asset())
    res3 = ad3.handle(_Server(), {"assetPath": "/Game/Meshes/SM_Rock.SM_Rock",
                                  "includeDependencies": True, "includeReferencers": True})
    d3 = res3.data
    if d3.get("dependencies") != ["/Game/M.M"] or d3.get("referencers") != ["/Game/Maps/L.L"]:
        failures.append("relations wrong: %r" % d3)
    else:
        print("ASSET_DETAIL_RELATIONS ok deps+refs")

    # --- missing asset ---
    ad4 = _install(True, None)
    try:
        ad4.handle(_Server(), {"assetPath": "/Game/Nope.Nope"})
        failures.append("missing asset did not raise")
    except RpcError as exc:
        if exc.code != "ASSET_NOT_FOUND":
            failures.append("missing asset wrong code: %s" % exc.code)
        else:
            print("ASSET_DETAIL_NOT_FOUND ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("ASSET_DETAIL_RESULT FAIL")
        return 1
    print("ASSET_DETAIL_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())