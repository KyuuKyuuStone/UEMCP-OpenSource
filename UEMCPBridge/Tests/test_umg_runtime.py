# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""umg.runtime self-check (Batch 4, P1-9): live PIE widget refresh.

Locks: PIE requirement, C++ module requirement, list parsing, get_text/set_text
routing + reason codes, allowWrite gate on set_text, not-persisted warning.
Exit 0 = PASS, 1 = FAIL.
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
    def __init__(self, get="ok:Hello", set="ok", widgets=None, spawn="ok:WBP_Runtime_C_0"):
        self._get = get
        self._set = set
        self._spawn = spawn
        self._widgets = widgets if widgets is not None else ["HUD_C:UserWidget:Visible", "ScoreText:TextBlock:Visible"]

    def list_runtime_widgets(self):
        return self._widgets

    def get_runtime_widget_text(self, w, c):
        return self._get

    def set_runtime_widget_text(self, w, c, t):
        return self._set

    def spawn_runtime_widget(self, class_path):
        return self._spawn


class _Settings(object):
    def __init__(self, allow_write=True):
        self.allow_write = allow_write


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings(allow_write)


def _install(lib=None, pie=True):
    mod = types.ModuleType("unreal")
    sys.modules["unreal"] = mod
    from uemcp_bridge.handlers import umg_runtime
    umg_runtime.is_pie_running = lambda: pie
    umg_runtime.runtime_lib = lambda: lib
    return umg_runtime


def main():
    failures = []
    from uemcp_bridge.errors import RpcError

    def expect(ur, params, code, server=None):
        try:
            ur.handle(server or _Server(), params)
            failures.append("expected %s got success: %r" % (code, params))
        except RpcError as exc:
            if exc.code != code:
                failures.append("expected %s got %s for %r" % (code, exc.code, params))

    # no PIE
    ur = _install(_Lib(), pie=False)
    expect(ur, {"action": "list"}, "EDITOR_UNSAFE_STATE")
    print("UMG_RUNTIME_NO_PIE ok")

    # no C++
    ur = _install(None)
    expect(ur, {"action": "list"}, "CAPABILITY_UNAVAILABLE")
    print("UMG_RUNTIME_NO_CPP ok")

    # list
    ur = _install(_Lib())
    res = ur.handle(_Server(), {"action": "list"})
    if res.data.get("count") != 2 or res.data["widgets"][0]["name"] != "HUD_C":
        failures.append("list wrong: %r" % res.data)
    else:
        print("UMG_RUNTIME_LIST ok")

    # get_text ok
    ur = _install(_Lib(get="ok:Hello"))
    res = ur.handle(_Server(), {"action": "get_text", "widgetName": "HUD_C", "childName": "ScoreText"})
    if res.data.get("text") != "Hello":
        failures.append("get_text wrong: %r" % res.data)
    else:
        print("UMG_RUNTIME_GET_TEXT ok")

    # get_text widget not found
    ur = _install(_Lib(get="error:widget_not_found"))
    expect(ur, {"action": "get_text", "widgetName": "Nope", "childName": "X"}, "NOT_FOUND")
    print("UMG_RUNTIME_GET_NOT_FOUND ok")

    # set_text write gate
    ur = _install(_Lib())
    expect(ur, {"action": "set_text", "widgetName": "HUD_C", "childName": "ScoreText", "text": "Hi"},
           "PERMISSION_DENIED", _Server(allow_write=False))
    print("UMG_RUNTIME_WRITE_GATE ok")

    # set_text ok + warning
    ur = _install(_Lib(set="ok"))
    res = ur.handle(_Server(), {"action": "set_text", "widgetName": "HUD_C", "childName": "ScoreText", "text": "Hi"})
    if not res.data.get("written"):
        failures.append("set_text wrong: %r" % res.data)
    elif not any("UMG_RUNTIME_REFRESH" in w for w in res.warnings):
        failures.append("set_text missing warning: %r" % res.warnings)
    else:
        print("UMG_RUNTIME_SET_TEXT ok")

    # set_text not a textblock
    ur = _install(_Lib(set="error:not_a_textblock"))
    expect(ur, {"action": "set_text", "widgetName": "HUD_C", "childName": "Img", "text": "Hi"}, "INVALID_ARGUMENT")
    print("UMG_RUNTIME_NOT_TEXTBLOCK ok")

    # spawn ok + write gate
    ur = _install(_Lib(spawn="ok:WBP_Runtime_C_0"))
    res = ur.handle(_Server(), {"action": "spawn", "widgetClassPath": "/Game/Verify/WBP_Runtime.WBP_Runtime_C"})
    if res.data.get("widgetName") != "WBP_Runtime_C_0" or not res.data.get("spawned"):
        failures.append("spawn wrong: %r" % res.data)
    else:
        print("UMG_RUNTIME_SPAWN ok")
    ur = _install(_Lib())
    expect(ur, {"action": "spawn", "widgetClassPath": "/Game/X.X_C"}, "PERMISSION_DENIED", _Server(allow_write=False))
    print("UMG_RUNTIME_SPAWN_GATE ok")
    ur = _install(_Lib(spawn="error:class_not_found"))
    expect(ur, {"action": "spawn", "widgetClassPath": "/Game/X.X_C"}, "NOT_FOUND")
    print("UMG_RUNTIME_SPAWN_NOT_FOUND ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("UMG_RUNTIME_RESULT FAIL")
        return 1
    print("UMG_RUNTIME_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())