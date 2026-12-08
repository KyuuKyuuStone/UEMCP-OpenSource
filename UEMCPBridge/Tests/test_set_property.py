# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""object.set_property self-check (Batch 3, P1-8 safe primitive write).

Locks: ok write parses type+readBack; error reasons map to contract codes;
unsupported (object/struct/array) property -> INVALID_ARGUMENT; no C++ module ->
CAPABILITY_UNAVAILABLE; allowWrite gate. The C++ primitive-only restriction is
verified live; here the handler's parsing/gating is locked with a stub lib.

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


class _Lib(object):
    def __init__(self, result):
        self._result = result

    def set_object_property(self, obj, prop, value):
        return self._result


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings()
        self.settings.allow_write = allow_write


def _install(result, with_lib=True):
    mod = types.ModuleType("unreal")
    sys.modules["unreal"] = mod
    from uemcp_bridge.handlers import objects
    objects.runtime_lib = lambda: (_Lib(result) if with_lib else None)
    objects._resolve_target = lambda target: object()
    objects._scene_actors = lambda: []
    objects._target_candidates = lambda t, a: []
    return objects


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    # --- ok write ---
    obj = _install("ok:FloatProperty:1.5")
    res = obj.handle_set_property(_Server(), {"target": "Actor_1", "property": "Speed", "value": "1.5"})
    d = res.data
    if not d.get("written") or d.get("propertyType") != "FloatProperty" or d.get("readBack") != "1.5":
        failures.append("ok write parse wrong: %r" % d)
    else:
        print("SET_PROP_OK ok type=FloatProperty readBack=1.5")

    # --- unsupported property type ---
    obj2 = _install("error:unsupported_property_type:ObjectProperty")
    try:
        obj2.handle_set_property(_Server(), {"target": "A", "property": "Mesh", "value": "x"})
        failures.append("unsupported type did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("unsupported wrong code: %s" % exc.code)
        else:
            print("SET_PROP_UNSUPPORTED ok INVALID_ARGUMENT")

    # --- property not found ---
    obj3 = _install("error:property_not_found")
    try:
        obj3.handle_set_property(_Server(), {"target": "A", "property": "Nope", "value": "x"})
        failures.append("not found did not raise")
    except RpcError as exc:
        if exc.code != "NOT_FOUND":
            failures.append("not found wrong code: %s" % exc.code)
        else:
            print("SET_PROP_NOT_FOUND ok")

    # --- import failed (type validation) ---
    obj4 = _install("error:import_failed")
    try:
        obj4.handle_set_property(_Server(), {"target": "A", "property": "Count", "value": "abc"})
        failures.append("import failed did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("import failed wrong code: %s" % exc.code)
        else:
            print("SET_PROP_IMPORT_FAILED ok INVALID_ARGUMENT")

    # --- no C++ module ---
    obj5 = _install("", with_lib=False)
    try:
        obj5.handle_set_property(_Server(), {"target": "A", "property": "P", "value": "1"})
        failures.append("no lib did not raise")
    except RpcError as exc:
        if exc.code != "CAPABILITY_UNAVAILABLE":
            failures.append("no lib wrong code: %s" % exc.code)
        else:
            print("SET_PROP_NO_LIB ok CAPABILITY_UNAVAILABLE")

    # --- allowWrite gate ---
    obj6 = _install("ok:BoolProperty:True")
    try:
        obj6.handle_set_property(_Server(False), {"target": "A", "property": "P", "value": "1"})
        failures.append("no write did not raise")
    except RpcError as exc:
        if exc.code != "PERMISSION_DENIED":
            failures.append("no write wrong code: %s" % exc.code)
        else:
            print("SET_PROP_WRITE_GATE ok PERMISSION_DENIED")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("SET_PROPERTY_RESULT FAIL")
        return 1
    print("SET_PROPERTY_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())