# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 P1-3/P2-10: input.inject context diagnostics + delivery semantics.

Locks: action=context is a read-only diagnostic (no allowWrite needed, PIE +
C++ module required); every actuation returns a context snapshot and the
INPUT_DELIVERY_NOT_CONSUMPTION warning (injected = delivered, not consumed);
int fields are typed; missing GetInputContext degrades honestly.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

CTX_LINES = [
    "pie:1",
    "targetWorld:/Game/Maps/M.M:PersistentLevel",
    "playerController:PlayerController_0",
    "playerControllerClass:BP_PlayerController_C",
    "pawn:DefaultPawn_0",
    "pawnClass:DefaultPawn",
    "foreground:0",
    "viewportWindow:UEMCPVerify [PIE]",
    "keyboardFocusedWidget:SViewport",
    "viewportFocused:1",
    "mouseCaptureMode:1",
]


class _Settings(object):
    def __init__(self, allow_write=True):
        self.allow_write = allow_write


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings(allow_write)


class _Lib(object):
    def __init__(self, with_context=True):
        self.calls = []
        if with_context:
            self.get_input_context = lambda: list(CTX_LINES)

    def inject_key(self, key, pressed):
        self.calls.append(("key", key, pressed))
        return True

    def inject_mouse_move(self, x, y):
        self.calls.append(("move", x, y))
        return True

    def inject_mouse_button(self, button, pressed, x, y):
        self.calls.append(("button", button, pressed))
        return True


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import input as inp

    def check(name, cond, det=""):
        if cond:
            print("  PASS %s" % name)
        else:
            failures.append(name)
            print("  FAIL %s :: %s" % (name, det))

    def errcode(fn):
        try:
            fn()
            return ""
        except RpcError as exc:
            return exc.code

    inp.is_pie_running = lambda: True

    # context is read-only: works without allowWrite
    lib = _Lib()
    inp.runtime_lib = lambda: lib
    res = inp.handle(_Server(allow_write=False), {"action": "context"})
    ctx = res.data.get("context", {})
    check("context without allowWrite", ctx.get("playerController") == "PlayerController_0", repr(ctx))
    check("context int fields typed",
          ctx.get("pie") == 1 and ctx.get("foreground") == 0
          and ctx.get("viewportFocused") == 1 and ctx.get("mouseCaptureMode") == 1, repr(ctx))
    check("context string fields", ctx.get("keyboardFocusedWidget") == "SViewport"
          and ctx.get("targetWorld", "").startswith("/Game/"), repr(ctx))

    # actuation still gated
    check("key without allowWrite denied",
          errcode(lambda: inp.handle(_Server(allow_write=False), {"action": "key", "key": "W"}))
          == "PERMISSION_DENIED")

    # actuation carries context + delivery warning
    res = inp.handle(_Server(), {"action": "key", "key": "W", "pressed": True})
    check("key injected", res.data.get("injected") is True)
    check("key carries context", res.data.get("context", {}).get("pawn") == "DefaultPawn_0", repr(res.data))
    check("delivery warning present",
          any("INPUT_DELIVERY_NOT_CONSUMPTION" in w for w in res.warnings), repr(res.warnings))

    res = inp.handle(_Server(), {"action": "mouse_move", "x": 10, "y": 20})
    check("mouse_move carries context + warning",
          res.data.get("context") is not None
          and any("INPUT_DELIVERY_NOT_CONSUMPTION" in w for w in res.warnings))
    res = inp.handle(_Server(), {"action": "mouse_button", "button": "Left", "x": 1, "y": 2})
    check("mouse_button carries context + warning",
          res.data.get("context") is not None
          and any("INPUT_DELIVERY_NOT_CONSUMPTION" in w for w in res.warnings))

    # missing GetInputContext: context action errors honestly; actuation degrades to None
    inp.runtime_lib = lambda: _Lib(with_context=False)
    check("context without C++ helper -> CAPABILITY_UNAVAILABLE",
          errcode(lambda: inp.handle(_Server(), {"action": "context"})) == "CAPABILITY_UNAVAILABLE")
    res = inp.handle(_Server(), {"action": "key", "key": "W"})
    check("actuation without helper still injects, context None",
          res.data.get("injected") is True and res.data.get("context") is None)

    # no PIE
    inp.is_pie_running = lambda: False
    check("no PIE -> EDITOR_UNSAFE_STATE",
          errcode(lambda: inp.handle(_Server(), {"action": "context"})) == "EDITOR_UNSAFE_STATE")

    print("INPUT_CONTEXT: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())