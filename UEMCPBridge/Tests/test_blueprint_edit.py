# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""blueprint.edit self-check (Batch 4, P1-6).

Locks: allowWrite + confirm double gate, C++ module requirement, loaded-blueprint
requirement, add_node/connect/disconnect/delete_node routing, reason-code mapping,
and the not-auto-compiled warning (P0-3). Exit 0 = PASS, 1 = FAIL.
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
    def __init__(self, connect="ok", add="ok:K2Node_Knot_0", delete="ok", disconnect="ok"):
        self._connect = connect
        self._add = add
        self._delete = delete
        self._disconnect = disconnect

    def connect_blueprint_pins(self, bp, g, sn, sp, tn, tp):
        return self._connect

    def disconnect_blueprint_pins(self, bp, g, sn, sp, tn, tp):
        return self._disconnect

    def delete_blueprint_node(self, bp, g, n):
        return self._delete

    def add_blueprint_node(self, bp, g, t, m):
        return self._add


class _Settings(object):
    def __init__(self, allow_write=True):
        self.allow_write = allow_write


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings(allow_write)


def _install(lib=None, bp="bp"):
    mod = types.ModuleType("unreal")
    sys.modules["unreal"] = mod
    from uemcp_bridge.handlers import blueprint_edit
    blueprint_edit.ensure_not_pie = lambda action="": None
    blueprint_edit.load_asset = lambda path: bp
    blueprint_edit.runtime_lib = lambda: lib
    return blueprint_edit


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    def expect(be, params, code, server=None):
        try:
            be.handle(server or _Server(), params)
            failures.append("expected %s, got success: %r" % (code, params))
        except RpcError as exc:
            if exc.code != code:
                failures.append("expected %s got %s for %r" % (code, exc.code, params))

    base = {"action": "add_node", "blueprintPath": "/Game/BP.BP", "graphName": "EventGraph",
            "nodeType": "knot", "confirm": True}

    # allowWrite gate
    be = _install(_Lib())
    expect(be, base, "PERMISSION_DENIED", _Server(allow_write=False))
    print("BP_EDIT_WRITE_GATE ok")

    # confirm gate
    be = _install(_Lib())
    expect(be, dict(base, confirm=False), "CONFIRMATION_REQUIRED")
    print("BP_EDIT_CONFIRM_GATE ok")

    # no C++ module
    be = _install(None)
    expect(be, base, "CAPABILITY_UNAVAILABLE")
    print("BP_EDIT_NO_CPP ok")

    # blueprint not found
    be = _install(_Lib(), bp=None)
    expect(be, base, "NOT_FOUND")
    print("BP_EDIT_BP_NOT_FOUND ok")

    # add_node knot ok + not compiled warning
    be = _install(_Lib(add="ok:K2Node_Knot_0"))
    res = be.handle(_Server(), base)
    if res.data.get("nodeName") != "K2Node_Knot_0" or res.data.get("compiled") is not False:
        failures.append("add_node wrong: %r" % res.data)
    elif not any("BLUEPRINT_EDIT_NOT_COMPILED" in w for w in res.warnings):
        failures.append("add_node missing warning: %r" % res.warnings)
    else:
        print("BP_EDIT_ADD_NODE ok uncompiled+warning")

    # add_node variable not found
    be = _install(_Lib(add="error:variable_not_found"))
    expect(be, dict(base, nodeType="variable_get", memberName="Speed"), "NOT_FOUND")
    print("BP_EDIT_VAR_NOT_FOUND ok")

    # add_node unsupported type rejected at schema
    be = _install(_Lib())
    expect(be, dict(base, nodeType="bogus"), "INVALID_ARGUMENT")
    print("BP_EDIT_BAD_TYPE ok")

    # connect ok
    be = _install(_Lib(connect="ok"))
    res = be.handle(_Server(), {"action": "connect", "blueprintPath": "/Game/BP.BP",
                                "graphName": "EventGraph", "sourceNode": "A", "sourcePin": "then",
                                "targetNode": "B", "targetPin": "execute", "confirm": True})
    if not res.data.get("edited"):
        failures.append("connect wrong: %r" % res.data)
    else:
        print("BP_EDIT_CONNECT ok")

    # connect pin direction error
    be = _install(_Lib(connect="error:source_pin_not_output"))
    expect(be, {"action": "connect", "blueprintPath": "/Game/BP.BP", "graphName": "EventGraph",
                "sourceNode": "A", "sourcePin": "then", "targetNode": "B", "targetPin": "execute",
                "confirm": True}, "INVALID_ARGUMENT")
    print("BP_EDIT_PIN_DIRECTION ok")

    # graph not found
    be = _install(_Lib(connect="error:graph_not_found"))
    expect(be, {"action": "connect", "blueprintPath": "/Game/BP.BP", "graphName": "Nope",
                "sourceNode": "A", "sourcePin": "then", "targetNode": "B", "targetPin": "execute",
                "confirm": True}, "GRAPH_NOT_FOUND")
    print("BP_EDIT_GRAPH_NOT_FOUND ok")

    # disconnect ok
    be = _install(_Lib(disconnect="ok"))
    res = be.handle(_Server(), {"action": "disconnect", "blueprintPath": "/Game/BP.BP",
                                "graphName": "EventGraph", "sourceNode": "A", "sourcePin": "then",
                                "targetNode": "B", "targetPin": "execute", "confirm": True})
    if not res.data.get("edited"):
        failures.append("disconnect wrong: %r" % res.data)
    else:
        print("BP_EDIT_DISCONNECT ok")

    # delete_node ok
    be = _install(_Lib(delete="ok"))
    res = be.handle(_Server(), {"action": "delete_node", "blueprintPath": "/Game/BP.BP",
                                "graphName": "EventGraph", "nodeName": "K2Node_Knot_0", "confirm": True})
    if not res.data.get("deleted"):
        failures.append("delete wrong: %r" % res.data)
    else:
        print("BP_EDIT_DELETE ok")

    # delete node not found
    be = _install(_Lib(delete="error:node_not_found"))
    expect(be, {"action": "delete_node", "blueprintPath": "/Game/BP.BP", "graphName": "EventGraph",
                "nodeName": "Nope", "confirm": True}, "NOT_FOUND")
    print("BP_EDIT_DELETE_NOT_FOUND ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("BP_EDIT_RESULT FAIL")
        return 1
    print("BP_EDIT_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())