# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``umg.control`` self-check (no editor required).

Stubs a minimal ``unreal`` module and asserts the probe-verified contract:
list/describe reads, create/delete/compile/save writes (path-string idioms),
CONFLICT on duplicate create, NOT_FOUND on missing assets, widget-tree
actions refused with CAPABILITY_UNAVAILABLE (umgTreeEdit), rpc registration
and the allowWrite gate for write actions.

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


class _AssetData(object):
    def __init__(self, package, name):
        self.package_name = package
        self.asset_name = name


class _Asset(object):
    def __init__(self, path):
        self._path = path

    def get_path_name(self):
        return self._path

    def get_name(self):
        return self._path.split(".")[-1]

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "WidgetBlueprint")

    def get_package(self):
        return types.SimpleNamespace(get_name=lambda: self._path.split(".")[0])

    generated_class = None


class _Registry(object):
    def __init__(self):
        self.assets = [
            _AssetData("/Game/UI", "WBP_B"),
            _AssetData("/Game/UI", "WBP_A"),
            _AssetData("/Game/Other", "WBP_C"),
        ]

    def get_assets(self, ar_filter):
        return list(self.assets)


class _Subsystem(object):
    def __init__(self):
        self.existing = {"/Game/UI/WBP_A.WBP_A"}
        self.saved = []
        self.deleted = []

    def load_asset(self, path):
        return _Asset(path) if path in self.existing else None

    def delete_asset(self, path):
        if path in self.existing:
            self.existing.discard(path)
            self.deleted.append(path)
            return True
        return False

    def save_asset(self, path, only_dirty):
        self.saved.append((path, only_dirty))
        return path in self.existing


class _Tools(object):
    def __init__(self, sub):
        self._sub = sub

    def create_asset(self, name, package, cls, factory):
        path = "%s/%s.%s" % (package, name, name)
        if path in self._sub.existing:
            return None
        self._sub.existing.add(path)
        return _Asset(path)


_sub = _Subsystem()
unreal_stub = types.ModuleType("unreal")
unreal_stub.AssetRegistryHelpers = types.SimpleNamespace(get_asset_registry=lambda: _Registry())
unreal_stub.ARFilter = lambda **kwargs: types.SimpleNamespace(**kwargs)
unreal_stub.EditorAssetSubsystem = "EditorAssetSubsystem"
unreal_stub.get_editor_subsystem = lambda cls: _sub
unreal_stub.AssetToolsHelpers = types.SimpleNamespace(get_asset_tools=lambda: _Tools(_sub))
unreal_stub.WidgetBlueprint = "WidgetBlueprint"
unreal_stub.WidgetBlueprintFactory = lambda: object()
unreal_stub.BlueprintEditorLibrary = types.SimpleNamespace(compile_blueprint=lambda asset: None)
sys.modules["unreal"] = unreal_stub

from uemcp_bridge import rpc  # noqa: E402
from uemcp_bridge.errors import RpcError  # noqa: E402
from uemcp_bridge.handlers import umg  # noqa: E402
from uemcp_bridge.settings import Settings  # noqa: E402


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = Settings(allow_write=allow_write)
        self.capabilities = {}


def call(params, allow_write=True):
    return umg.handle(_Server(allow_write), params)


def _expect(code, fn):
    try:
        fn()
    except RpcError as exc:
        if exc.code != code:
            return "expected %s got %s" % (code, exc.code)
        return exc
    return "no RpcError raised (expected %s)" % code


def main():
    failures = []

    # registration + write gate
    if "umg.control" not in rpc.HANDLERS:
        failures.append("rpc: umg.control not registered")
    if rpc.WRITE_ACTIONS.get("umg.control") != {"create", "delete", "compile", "save", "add_widget", "remove_widget", "set_text"}:
        failures.append("rpc: WRITE_ACTIONS=%r" % rpc.WRITE_ACTIONS.get("umg.control"))
    gate = _expect("PERMISSION_DENIED", lambda: rpc.enforce_gates(_Server(False), "umg.control", {"action": "create"}))
    if isinstance(gate, str):
        failures.append("gate: %s" % gate)
    elif gate.details.get("gate") != "bridge.allowWrite":
        failures.append("gate: details=%r" % gate.details)
    try:
        rpc.enforce_gates(_Server(False), "umg.control", {"action": "list"})
    except RpcError as exc:
        failures.append("gate: read action blocked %s" % exc.code)

    # list: sorted + pagination
    res = call({"action": "list", "limit": 2})
    data = res.data
    if data["total"] != 3 or data["returned"] != 2 or not data["truncated"]:
        failures.append("list: %r" % data)
    if [w["name"] for w in data["widgets"]] != ["WBP_C", "WBP_A"]:
        failures.append("list order: %r" % data["widgets"])
    res2 = call({"action": "list", "limit": 2, "offset": 2})
    if res2.data["returned"] != 1 or res2.data["truncated"]:
        failures.append("list offset: %r" % res2.data)

    # describe
    d = call({"action": "describe", "assetPath": "/Game/UI/WBP_A.WBP_A"}).data
    if d["className"] != "WidgetBlueprint" or d["name"] != "WBP_A":
        failures.append("describe: %r" % d)
    r = _expect("NOT_FOUND", lambda: call({"action": "describe", "assetPath": "/Game/UI/Nope.Nope"}))
    if isinstance(r, str):
        failures.append("describe missing: %s" % r)

    # create / conflict / invalid name
    c = call({"action": "create", "name": "WBP_New", "packagePath": "/Game/UI"}).data
    if c["path"] != "/Game/UI/WBP_New.WBP_New":
        failures.append("create: %r" % c)
    r = _expect("CONFLICT", lambda: call({"action": "create", "name": "WBP_New", "packagePath": "/Game/UI"}))
    if isinstance(r, str):
        failures.append("create conflict: %s" % r)
    r = _expect("INVALID_ARGUMENT", lambda: call({"action": "create", "name": "bad-name!"}))
    if isinstance(r, str):
        failures.append("create invalid name: %s" % r)

    # compile / save (path-string idioms)
    if call({"action": "compile", "assetPath": "/Game/UI/WBP_A.WBP_A"}).data["compiled"] is not True:
        failures.append("compile: not compiled")
    s = call({"action": "save", "assetPath": "/Game/UI/WBP_A.WBP_A"}).data
    if s["saved"] is not True or _sub.saved[-1] != ("/Game/UI/WBP_A.WBP_A", False):
        failures.append("save: %r / %r" % (s, _sub.saved))

    # delete
    if call({"action": "delete", "assetPath": "/Game/UI/WBP_A.WBP_A"}).data["deleted"] is not True:
        failures.append("delete: not deleted")
    r = _expect("NOT_FOUND", lambda: call({"action": "delete", "assetPath": "/Game/UI/WBP_A.WBP_A"}))
    if isinstance(r, str):
        failures.append("delete missing: %s" % r)

    # tree actions: capability boundary when the C++ module is absent (stub has none)
    for action in ("add_widget", "remove_widget", "set_text", "list_widgets"):
        r = _expect("CAPABILITY_UNAVAILABLE", lambda a=action: call({"action": a}))
        if isinstance(r, str):
            failures.append("tree %s: %s" % (action, r))
        elif r.details.get("capability") != "umgTreeEdit":
            failures.append("tree %s: capability=%r" % (action, r.details.get("capability")))

    # invalid action
    r = _expect("INVALID_ARGUMENT", lambda: call({"action": "no_such"}))
    if isinstance(r, str):
        failures.append("invalid action: %s" % r)

    if failures:
        for item in failures:
            print("FAIL %s" % item)
        print("UMG_RESULT FAIL")
        return 1
    print("UMG_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())