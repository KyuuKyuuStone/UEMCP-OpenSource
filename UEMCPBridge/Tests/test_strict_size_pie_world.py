# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 P2-6 + P2-9: capture strictSize and uemcp.pie_world()/editor_world().

Locks: strictSize=true turns a native PIE size mismatch into a SIZE_MISMATCH
error (default stays a warning with the actual width/height); pie_world()
returns the play world during PIE and None otherwise, degrading to None on
API failure (never raises into user scripts).

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import viewport as vp
    from uemcp_bridge import helpers

    def check(name, cond, det=""):
        if cond:
            print("  PASS %s" % name)
        else:
            failures.append(name)
            print("  FAIL %s :: %s" % (name, det))

    # --- strictSize on the native PIE capture path ---
    tmp = tempfile.mkdtemp(prefix="uemcp_strict_")
    shot = os.path.join(tmp, "shot.png")
    with open(shot, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + b"0" * 64)

    class _Lib(object):
        def capture_pie_viewport(self, path):
            return (True, 723, 720, "slate_gamelayer")

    vp.runtime_lib = lambda: _Lib()
    vp.get_game_world = lambda: None

    res = vp._capture_pie_native(shot, 1280, 720, "png", "file", False, None, [])
    check("default: mismatch is a warning",
          res is not None and res.data["width"] == 723
          and any("SIZE_MISMATCH" in w for w in res.warnings), repr(res and res.warnings))

    try:
        vp._capture_pie_native(shot, 1280, 720, "png", "file", False, None, [], strict_size=True)
        check("strictSize: mismatch raises", False, "no error raised")
    except RpcError as exc:
        check("strictSize: mismatch raises SIZE_MISMATCH", exc.code == "SIZE_MISMATCH", exc.code)
        check("strictSize: details carry both sizes",
              exc.details.get("requestedWidth") == 1280 and exc.details.get("width") == 723,
              repr(exc.details))

    res = vp._capture_pie_native(shot, 723, 720, "png", "file", False, None, [], strict_size=True)
    check("strictSize: exact size succeeds", res is not None and res.data["width"] == 723)

    # --- pie_world / editor_world helpers ---
    play = object()
    edit = object()

    class _Subsystem(object):
        def __init__(self, game, editor):
            self._game, self._editor = game, editor

        def get_game_world(self):
            return self._game

        def get_editor_world(self):
            return self._editor

    fake = types.ModuleType("unreal")
    fake.UnrealEditorSubsystem = "UnrealEditorSubsystem"
    state = {"game": play, "editor": None}
    fake.get_editor_subsystem = lambda cls: _Subsystem(state["game"], state["editor"])
    sys.modules["unreal"] = fake
    try:
        check("pie_world during PIE", helpers.pie_world() is play)
        check("editor_world None during PIE", helpers.editor_world() is None)
        state["game"] = None
        state["editor"] = edit
        check("pie_world None outside PIE", helpers.pie_world() is None)
        check("editor_world outside PIE", helpers.editor_world() is edit)

        def _boom(cls):
            raise RuntimeError("subsystem unavailable")
        fake.get_editor_subsystem = _boom
        check("pie_world degrades to None on failure", helpers.pie_world() is None)
        check("editor_world degrades to None on failure", helpers.editor_world() is None)
    finally:
        del sys.modules["unreal"]

    print("STRICT_SIZE_PIE_WORLD: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())