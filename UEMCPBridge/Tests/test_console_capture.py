# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 P1-7: console.command output capture semantics.

Locks: captureOutput:true with the C++ helper returns parsed synchronous output
(outputAvailable:true + CONSOLE_OUTPUT_SYNC_ONLY); without the module the command
still runs fire-and-forget with OUTPUT_CAPTURE_UNSUPPORTED (never a fake capture);
allowlist / allowConsole gates unchanged.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

CAPTURE_LINES = [
    "LogConsoleResponse:Log:Command: stat fps",
    "LogConsoleResponse:Display:FPS: 60.0",
    "LogTemp:Warning:something async-looking but synchronous",
]


class _Settings(object):
    def __init__(self, allow_console=True):
        self.allow_console = allow_console
        self.console_allowlist = ["stat", "LiveCoding.Compile"]


class _Server(object):
    def __init__(self, allow_console=True):
        self.settings = _Settings(allow_console)


class _Lib(object):
    def __init__(self, rows=None):
        self.rows = CAPTURE_LINES if rows is None else rows
        self.calls = []

    def exec_console_with_capture(self, world, command):
        self.calls.append(command)
        return list(self.rows)


class _World(object):
    pass


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import console as con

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

    con.get_editor_world = lambda: _World()
    con.get_game_world = lambda: _World()

    executed = []

    class _SysLib(object):
        @staticmethod
        def execute_console_command(world, command):
            executed.append(command)

    class _Unreal(object):
        SystemLibrary = _SysLib()
    con.get_unreal = lambda: _Unreal()

    # capture with helper
    lib = _Lib()
    con.runtime_lib = lambda: lib
    res = con.handle(_Server(), {"command": "stat fps", "captureOutput": True})
    d = res.data
    check("capture outputAvailable", d.get("outputAvailable") is True, repr(d))
    out = d.get("output") or []
    check("capture parsed lines", len(out) == 3 and out[1]["category"] == "LogConsoleResponse"
          and out[1]["verbosity"] == "Display" and out[1]["message"] == "FPS: 60.0", repr(out))
    check("sync-only warning", any("CONSOLE_OUTPUT_SYNC_ONLY" in w for w in res.warnings), repr(res.warnings))
    check("helper actually called", lib.calls == ["stat fps"], repr(lib.calls))

    # no module: honest fire-and-forget
    con.runtime_lib = lambda: None
    res = con.handle(_Server(), {"command": "stat fps", "captureOutput": True})
    check("no module: dispatched but unavailable",
          res.data.get("dispatched") is True and res.data.get("outputAvailable") is False
          and res.data.get("output") is None, repr(res.data))
    check("no module: OUTPUT_CAPTURE_UNSUPPORTED",
          any("OUTPUT_CAPTURE_UNSUPPORTED" in w for w in res.warnings), repr(res.warnings))
    check("no module: command still executed", executed == ["stat fps"])

    # captureOutput false: no capture attempt
    lib2 = _Lib()
    con.runtime_lib = lambda: lib2
    res = con.handle(_Server(), {"command": "stat fps"})
    check("no capture requested", res.data.get("outputAvailable") is False and lib2.calls == [])

    # capture error line surfaces as error
    con.runtime_lib = lambda: _Lib(rows=["error:no_world:console capture needs a valid world"])
    check("capture error -> EXECUTION_ERROR",
          errcode(lambda: con.handle(_Server(), {"command": "stat fps", "captureOutput": True}))
          == "EXECUTION_ERROR")

    # gates unchanged
    con.runtime_lib = lambda: _Lib()
    check("allowConsole gate",
          errcode(lambda: con.handle(_Server(allow_console=False), {"command": "stat fps"}))
          == "PERMISSION_DENIED")
    check("allowlist gate",
          errcode(lambda: con.handle(_Server(), {"command": "r.SetRes 1920x1080"}))
          == "COMMAND_NOT_ALLOWED")
    check("permanent deny",
          errcode(lambda: con.handle(_Server(), {"command": "quit"})) == "COMMAND_NOT_ALLOWED")

    print("CONSOLE_CAPTURE: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())