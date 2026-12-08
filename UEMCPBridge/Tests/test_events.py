# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""event.wait_for self-check (Batch 4, P1-10): bounded event/completion surface.

Locks: marker found (new line appended during poll), TIMEOUT reason (never silent
empty success), bad regex -> INVALID_ARGUMENT, missing log -> NOT_FOUND.
Exit 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile
import threading
import time
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


def _install():
    mod = types.ModuleType("unreal")
    sys.modules["unreal"] = mod
    from uemcp_bridge.handlers import events
    return events


class _Server(object):
    pass


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    ev = _install()

    tmp = tempfile.mkdtemp()
    log = os.path.join(tmp, "test.log")
    with open(log, "w", encoding="utf-8") as fh:
        fh.write("[2026.01.01-00.00.00:000]LogInit: existing line\n")

    # found: append marker after a short delay
    def append():
        time.sleep(0.4)
        with open(log, "a", encoding="utf-8") as fh:
            fh.write("[2026.01.01-00.00.01:000]LogTemp: UEMCP_TEST_MARKER done\n")
    t = threading.Thread(target=append)
    t.start()
    res = ev.handle(_Server(), {"marker": "UEMCP_TEST_MARKER", "timeoutMs": 5000,
                                "pollIntervalMs": 100, "path": log})
    t.join()
    if not res.data.get("found") or "UEMCP_TEST_MARKER" not in res.data.get("line", ""):
        failures.append("found wrong: %r" % res.data)
    else:
        print("EVENT_WAIT_FOUND ok")

    # timeout: marker never appears
    res = ev.handle(_Server(), {"marker": "NEVER_APPEARS_XYZ", "timeoutMs": 500,
                                "pollIntervalMs": 100, "path": log})
    if res.data.get("found") is not False or res.data.get("reason") != "TIMEOUT":
        failures.append("timeout wrong: %r" % res.data)
    elif not any("EVENT_WAIT_TIMEOUT" in w for w in res.warnings):
        failures.append("timeout missing warning: %r" % res.warnings)
    else:
        print("EVENT_WAIT_TIMEOUT ok reason+warning")

    # bad regex
    try:
        ev.handle(_Server(), {"marker": "[invalid", "path": log})
        failures.append("bad regex did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("bad regex wrong code: %s" % exc.code)
        else:
            print("EVENT_WAIT_BAD_REGEX ok")

    # missing log
    try:
        ev.handle(_Server(), {"marker": "x", "path": os.path.join(tmp, "nope.log")})
        failures.append("missing log did not raise")
    except RpcError as exc:
        if exc.code != "NOT_FOUND":
            failures.append("missing log wrong code: %s" % exc.code)
        else:
            print("EVENT_WAIT_NO_LOG ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("EVENT_WAIT_RESULT FAIL")
        return 1
    print("EVENT_WAIT_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())