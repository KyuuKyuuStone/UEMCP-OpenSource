# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 P1-8: project.settings array_add / array_remove whitelist.

Locks: only whitelisted array keys writable; entry format validated; append is
idempotent (alreadyPresent), remove deletes local lines or writes a '-' tombstone;
normalized read-back verifies every mutation; allowWrite + PIE gates unchanged.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

COOK = "/Script/UnrealEd.CookerSettings"
KEY = "CookerSettings.DirectoriesToAlwaysCook"
BS = '(Path="/Engine/BasicShapes")'
FT = '(Path="/Engine/EngineFonts")'


class _Settings(object):
    def __init__(self, allow_write=True):
        self.allow_write = allow_write


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings(allow_write)


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import project_settings as ps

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

    tmp = tempfile.mkdtemp(prefix="uemcp_setarr_")
    config = os.path.join(tmp, "Config")
    os.makedirs(config, exist_ok=True)
    engine_ini = os.path.join(config, "DefaultEngine.ini")
    with open(engine_ini, "w", encoding="utf-8") as fh:
        fh.write("[%s]\n" % COOK)
    ps._project_dir = lambda: tmp
    ps.is_pie_running = lambda: False

    # read exposes arrayWritableKeys
    res = ps.handle(_Server(), {"action": "read"})
    check("read arrayWritableKeys", KEY in res.data.get("arrayWritableKeys", []), repr(res.data.get("arrayWritableKeys")))

    # array_add appends + read-back
    res = ps.handle(_Server(), {"action": "array_add", "key": KEY, "value": BS})
    check("array_add written", res.data.get("written") is True and BS in res.data.get("array", []), repr(res.data))
    with open(engine_ini, encoding="utf-8") as fh:
        text = fh.read()
    check("array_add wrote + line", "+DirectoriesToAlwaysCook=%s" % BS in text, text)

    # idempotent second add
    res = ps.handle(_Server(), {"action": "array_add", "key": KEY, "value": BS})
    check("array_add idempotent", res.data.get("written") is False and res.data.get("alreadyPresent") is True, repr(res.data))

    # second entry accumulates (the field repro: two + lines must coexist)
    ps.handle(_Server(), {"action": "array_add", "key": KEY, "value": FT})
    res = ps.handle(_Server(), {"action": "read"})
    arr = res.data.get("arrays", {}).get("CookerSettings", {}).get("DirectoriesToAlwaysCook", [])
    check("two entries accumulate", arr == [BS, FT], repr(arr))

    # array_remove deletes the local line
    res = ps.handle(_Server(), {"action": "array_remove", "key": KEY, "value": BS})
    check("array_remove written", res.data.get("written") is True and res.data.get("removed") is True
          and BS not in res.data.get("array", []), repr(res.data))
    res = ps.handle(_Server(), {"action": "array_remove", "key": KEY, "value": BS})
    check("array_remove idempotent", res.data.get("written") is False and res.data.get("alreadyAbsent") is True, repr(res.data))

    # format validation
    check("bad entry format rejected",
          errcode(lambda: ps.handle(_Server(), {"action": "array_add", "key": KEY, "value": "/Engine/BasicShapes"}))
          == "INVALID_ARGUMENT")
    # non-whitelisted array key rejected
    check("non-whitelisted array key rejected",
          errcode(lambda: ps.handle(_Server(), {"action": "array_add", "key": "RendererSettings.Whatever", "value": BS}))
          == "INVALID_ARGUMENT")
    # scalar set cannot use array actions' key
    check("array key not scalar-writable",
          errcode(lambda: ps.handle(_Server(), {"action": "set", "key": KEY, "value": BS}))
          == "INVALID_ARGUMENT")

    # gates
    check("array_add without allowWrite denied",
          errcode(lambda: ps.handle(_Server(allow_write=False), {"action": "array_add", "key": KEY, "value": BS}))
          == "PERMISSION_DENIED")
    ps.is_pie_running = lambda: True
    check("PIE gate",
          errcode(lambda: ps.handle(_Server(), {"action": "array_add", "key": KEY, "value": BS}))
          == "EDITOR_UNSAFE_STATE")
    ps.is_pie_running = lambda: False

    # tombstone path: value present via plain assignment (no local + line)
    with open(engine_ini, "w", encoding="utf-8") as fh:
        fh.write("[%s]\nDirectoriesToAlwaysCook=%s\n" % (COOK, FT))
    res = ps.handle(_Server(), {"action": "array_remove", "key": KEY, "value": FT})
    check("tombstone remove read-back", res.data.get("written") is True and FT not in res.data.get("array", []), repr(res.data))
    with open(engine_ini, encoding="utf-8") as fh:
        text = fh.read()
    check("tombstone '-' line written", "-DirectoriesToAlwaysCook=%s" % FT in text, text)

    print("SETTINGS_ARRAYS: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())