# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""asset.manage self-check (Batch 4, P1-7).

Locks: whitelist create (blueprint-ish left uncompiled + CREATE_NOT_COMPILED),
import (empty result -> reason code, never silent success), rename/move/copy/
delete(confirm gate)/save, and the NOT_FOUND / INVALID_ARGUMENT / CONFLICT paths.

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
    def __init__(self, path):
        self._path = path

    def get_path_name(self):
        return self._path


class _Factory(object):
    def __init__(self):
        self.parent = None

    def set_editor_property(self, key, value):
        if key == "parent_class":
            self.parent = value


class _Tools(object):
    def __init__(self, create_result):
        self._create_result = create_result
        self.imported = []

    def create_asset(self, name, package, cls, factory):
        if self._create_result is None:
            return None
        return _Asset("%s/%s.%s" % (package, name, name))

    def import_asset_tasks(self, tasks):
        for t in tasks:
            t._imported = self.imported


class _ImportTask(object):
    def __init__(self):
        self._props = {}
        self._imported = []

    def set_editor_property(self, key, value):
        self._props[key] = value

    def get_editor_property(self, key):
        if key == "imported_object_paths":
            return self._imported
        return self._props.get(key)


class _Lib(object):
    def __init__(self, ok=True):
        self._ok = ok

    def rename_asset(self, src, dst):
        return self._ok

    def duplicate_asset(self, src, dst):
        return _Asset(dst + "." + dst.rsplit("/", 1)[-1]) if self._ok else None

    def delete_asset(self, path):
        return self._ok

    def save_asset(self, path, flag):
        return self._ok


def _install(create_result="asset", lib_ok=True, exists=True, imported=None, import_file=True):
    mod = types.ModuleType("unreal")
    for cls in ("Material", "MaterialInstanceConstant", "NiagaraSystem", "SoundCue",
                "CurveFloat", "DataAsset", "Blueprint", "WidgetBlueprint", "Actor"):
        setattr(mod, cls, type(cls, (), {}))
    for fac in ("MaterialFactoryNew", "MaterialInstanceConstantFactoryNew",
                "NiagaraSystemFactoryNew", "SoundCueFactoryNew", "CurveFloatFactory",
                "DataAssetFactory", "BlueprintFactory", "WidgetBlueprintFactory"):
        setattr(mod, fac, _Factory)
    _shared_tools = _Tools(create_result)
    mod.AssetToolsHelpers = types.SimpleNamespace(
        get_asset_tools=lambda: _shared_tools)
    mod.AssetImportTask = _ImportTask
    mod.EditorAssetLibrary = _Lib(lib_ok)
    sys.modules["unreal"] = mod

    from uemcp_bridge.handlers import asset_manage
    asset_manage.ensure_not_pie = lambda action="": None
    asset_manage.asset_exists = lambda path: exists
    asset_manage.load_asset = lambda path: _Asset(path)
    asset_manage.os.path.isfile = lambda p: import_file
    # control imported paths on the shared tools instance
    _shared_tools.imported = imported if imported is not None else ["/Game/Imported/T_Rock.T_Rock"]
    return asset_manage


class _Server(object):
    pass


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    # --- create material (compiled, no warning) ---
    am = _install(exists=False)
    res = am.handle(_Server(), {"action": "create", "assetType": "material",
                                "name": "M_Test", "packagePath": "/Game/Mats"})
    d = res.data
    if d.get("path") != "/Game/Mats/M_Test.M_Test" or d.get("compiled") is not True:
        failures.append("create material wrong: %r" % d)
    elif res.warnings:
        failures.append("material should have no CREATE_NOT_COMPILED: %r" % res.warnings)
    else:
        print("ASSET_MANAGE_CREATE_MATERIAL ok")

    # --- create blueprint (uncompiled + reason) ---
    am = _install(exists=False)
    res = am.handle(_Server(), {"action": "create", "assetType": "blueprint",
                                "name": "BP_Test", "parentClass": "Actor"})
    d = res.data
    if d.get("compiled") is not False:
        failures.append("blueprint should be uncompiled: %r" % d)
    elif not any("CREATE_NOT_COMPILED" in w for w in res.warnings):
        failures.append("blueprint missing CREATE_NOT_COMPILED: %r" % res.warnings)
    else:
        print("ASSET_MANAGE_CREATE_BP ok uncompiled+reason")

    # --- create conflict: pre-check (exists) avoids the modal overwrite dialog ---
    am = _install(exists=True)
    try:
        am.handle(_Server(), {"action": "create", "assetType": "material", "name": "M_Dup"})
        failures.append("conflict (pre-check) did not raise")
    except RpcError as exc:
        if exc.code != "CONFLICT":
            failures.append("conflict pre-check wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_CONFLICT_PRECHECK ok")

    # --- create conflict: create_asset returns None fallback ---
    am = _install(create_result=None, exists=False)
    try:
        am.handle(_Server(), {"action": "create", "assetType": "material", "name": "M_Dup"})
        failures.append("conflict did not raise")
    except RpcError as exc:
        if exc.code != "CONFLICT":
            failures.append("conflict wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_CONFLICT ok")

    # --- create bad name ---
    am = _install()
    try:
        am.handle(_Server(), {"action": "create", "assetType": "material", "name": "9bad"})
        failures.append("bad name did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("bad name wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_BAD_NAME ok")

    # --- import ok ---
    am = _install()
    res = am.handle(_Server(), {"action": "import", "filePath": "C:/tmp/rock.png",
                                "destinationPath": "/Game/Imported"})
    d = res.data
    if d.get("count") != 1 or d.get("importedPaths") != ["/Game/Imported/T_Rock.T_Rock"]:
        failures.append("import wrong: %r" % d)
    else:
        print("ASSET_MANAGE_IMPORT ok")

    # --- import empty -> reason code ---
    am = _install(imported=[])
    try:
        am.handle(_Server(), {"action": "import", "filePath": "C:/tmp/rock.png"})
        failures.append("empty import did not raise")
    except RpcError as exc:
        if exc.code != "EXECUTION_ERROR":
            failures.append("empty import wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_IMPORT_EMPTY ok reason")

    # --- import missing file ---
    am = _install(import_file=False)
    try:
        am.handle(_Server(), {"action": "import", "filePath": "C:/tmp/nope.png"})
        failures.append("missing import file did not raise")
    except RpcError as exc:
        if exc.code != "NOT_FOUND":
            failures.append("missing import file wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_IMPORT_NOFILE ok")

    # --- rename ---
    am = _install()
    res = am.handle(_Server(), {"action": "rename", "assetPath": "/Game/Mats/M_Test.M_Test",
                                "newName": "M_Renamed"})
    if res.data.get("newPath") != "/Game/Mats/M_Renamed" or not res.data.get("renamed"):
        failures.append("rename wrong: %r" % res.data)
    else:
        print("ASSET_MANAGE_RENAME ok")

    # --- move ---
    am = _install()
    res = am.handle(_Server(), {"action": "move", "assetPath": "/Game/Mats/M_Test.M_Test",
                                "destinationPath": "/Game/Other"})
    if res.data.get("newPath") != "/Game/Other/M_Test" or not res.data.get("moved"):
        failures.append("move wrong: %r" % res.data)
    else:
        print("ASSET_MANAGE_MOVE ok")

    # --- copy ---
    am = _install()
    res = am.handle(_Server(), {"action": "copy", "assetPath": "/Game/Mats/M_Test.M_Test",
                                "destinationPath": "/Game/Copy"})
    if not res.data.get("copied"):
        failures.append("copy wrong: %r" % res.data)
    else:
        print("ASSET_MANAGE_COPY ok")

    # --- delete confirm gate ---
    am = _install()
    try:
        am.handle(_Server(), {"action": "delete", "assetPath": "/Game/Mats/M_Test.M_Test"})
        failures.append("delete without confirm did not raise")
    except RpcError as exc:
        if exc.code != "CONFIRMATION_REQUIRED":
            failures.append("delete gate wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_DELETE_GATE ok")
    res = am.handle(_Server(), {"action": "delete", "assetPath": "/Game/Mats/M_Test.M_Test",
                                "confirm": True})
    if not res.data.get("deleted"):
        failures.append("delete confirm wrong: %r" % res.data)
    else:
        print("ASSET_MANAGE_DELETE ok")

    # --- save ---
    am = _install()
    res = am.handle(_Server(), {"action": "save", "assetPath": "/Game/Mats/M_Test.M_Test"})
    if not res.data.get("saved"):
        failures.append("save wrong: %r" % res.data)
    else:
        print("ASSET_MANAGE_SAVE ok")

    # --- not found ---
    am = _install(exists=False)
    try:
        am.handle(_Server(), {"action": "rename", "assetPath": "/Game/Nope.Nope", "newName": "X"})
        failures.append("not found did not raise")
    except RpcError as exc:
        if exc.code != "NOT_FOUND":
            failures.append("not found wrong code: %s" % exc.code)
        else:
            print("ASSET_MANAGE_NOT_FOUND ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("ASSET_MANAGE_RESULT FAIL")
        return 1
    print("ASSET_MANAGE_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())