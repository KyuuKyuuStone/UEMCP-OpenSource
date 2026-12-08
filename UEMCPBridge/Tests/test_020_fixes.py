# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""0.2.0 fix self-check (no editor required).

Locks the Fighter2D-feedback fixes:

* python.exec captures multi-line ``print`` deterministically (injected print),
  reports an actionable hint for ``eval`` + import, and warns on no-output;
* console.command rejection carries the allowlist + reason (transparency), and
  ``LiveCoding.Compile`` is allowlisted by default;
* helpers.load_or_create_asset is idempotent and helpers.save_asset uses the
  EditorAssetSubsystem instance (accepts a path or an object).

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


def _install_fake_unreal():
    """A minimal fake ``unreal`` module covering the helpers/console surface."""
    mod = types.ModuleType("unreal")

    class _AssetSubsystem(object):
        def __init__(self):
            self.store = {}
            self.saved = []

        def load_asset(self, path):
            return self.store.get(path)

        def does_asset_exist(self, path):
            return path in self.store

        def save_asset(self, path, _only_if_is_dirty=False):
            self.saved.append(path)
            return True

        def delete_asset(self, path):
            return self.store.pop(path, None) is not None

    sub = _AssetSubsystem()

    class _Tools(object):
        def create_asset(self, name, package_path, asset_class, factory=None):
            path = "%s/%s.%s" % (package_path.rstrip("/"), name, name)
            obj = types.SimpleNamespace(name=name, path=path)
            sub.store[path] = obj
            return obj

    class _AssetToolsHelpers(object):
        @staticmethod
        def get_asset_tools():
            return _Tools()

    class _SystemLibrary(object):
        @staticmethod
        def get_path_name(obj):
            return getattr(obj, "path", str(obj))

    class _EditorAssetSubsystem(object):
        pass

    def _get_editor_subsystem(cls):
        return sub

    mod.AssetToolsHelpers = _AssetToolsHelpers
    mod.SystemLibrary = _SystemLibrary
    mod.EditorAssetSubsystem = _EditorAssetSubsystem
    mod.get_editor_subsystem = _get_editor_subsystem
    mod._sub = sub
    sys.modules["unreal"] = mod
    return mod


class _Settings(object):
    allow_exec = True
    allow_console = True
    allow_write = True
    console_allowlist = ("stat", "livecoding")
    request_timeout_ms = 30000


class _Server(object):
    settings = _Settings()
    capabilities = {}


def main():
    failures = []
    fake = _install_fake_unreal()

    from uemcp_bridge.handlers import python_exec, console
    from uemcp_bridge import helpers
    from uemcp_bridge.errors import RpcError

    # 1. multi-line print capture
    res = python_exec.handle(
        _Server(),
        {"code": "print('line1')\nprint('line2')\nfor i in range(3):\n    print(i)\n",
         "mode": "exec"},
    )
    out = res.data.get("stdout", "")
    if "line1" not in out or "line2" not in out or "0" not in out or "2" not in out:
        failures.append("python.exec stdout not captured: %r" % out)
    else:
        print("STDOUT_CAPTURE ok lines=%d" % len(out.splitlines()))

    # 2. resultExpression returns a value
    res = python_exec.handle(
        _Server(),
        {"code": "x = 6 * 7", "mode": "exec", "resultExpression": "x"},
    )
    if res.data.get("result") != 42:
        failures.append("resultExpression broken: %r" % res.data.get("result"))
    else:
        print("RESULT_EXPRESSION ok=42")

    # 3. eval + import → actionable hint
    try:
        python_exec.handle(_Server(), {"code": "import os", "mode": "eval"})
        failures.append("eval import did not raise")
    except RpcError as exc:
        if exc.code != "PYTHON_ERROR" or "exec" not in (exc.details or {}).get("hint", ""):
            failures.append("eval import hint missing: %r" % exc.details)
        else:
            print("EVAL_IMPORT_HINT ok")

    # 4. no-output warning
    res = python_exec.handle(_Server(), {"code": "x = 1", "mode": "exec"})
    if not any("NO_OUTPUT" in w for w in res.warnings):
        failures.append("NO_OUTPUT warning missing: %r" % res.warnings)
    else:
        print("NO_OUTPUT_WARNING ok")

    # 5. console transparency
    try:
        console.handle(_Server(), {"command": "SomeDeniedCommand"})
        failures.append("denied console command did not raise")
    except RpcError as exc:
        d = exc.details or {}
        if exc.code != "COMMAND_NOT_ALLOWED" or "allowlist" not in d or d.get("reason") != "not_in_allowlist":
            failures.append("console rejection not transparent: %r" % d)
        else:
            print("CONSOLE_TRANSPARENCY ok allowlist=%s" % d["allowlist"])

    # 6. LiveCoding allowlisted by default
    from uemcp_bridge import settings
    if "livecoding" not in settings.DEFAULT_CONSOLE_ALLOWLIST:
        failures.append("livecoding missing from default allowlist")
    elif not console._is_allowed("LiveCoding.Compile", settings.DEFAULT_CONSOLE_ALLOWLIST):
        failures.append("LiveCoding.Compile not allowed by default")
    else:
        print("LIVECODING_ALLOWLISTED ok")

    # 7. helpers idempotent create
    a = helpers.load_or_create_asset("M_Test", "/Game/Mats", object)
    b = helpers.load_or_create_asset("M_Test", "/Game/Mats", object)
    if a is None or a is not b:
        failures.append("load_or_create_asset not idempotent: %r %r" % (a, b))
    else:
        print("IDEMPOTENT_CREATE ok")

    # 8. helpers.save_asset accepts object and path, uses instance
    ok_obj = helpers.save_asset(a)
    ok_path = helpers.save_asset("/Game/Mats/M_Test.M_Test")
    if not ok_obj or not ok_path or len(fake._sub.saved) < 2:
        failures.append("save_asset broken: obj=%s path=%s saved=%r" % (ok_obj, ok_path, fake._sub.saved))
    else:
        print("SAVE_ASSET_COMPAT ok saved=%d" % len(fake._sub.saved))

    # 9. helpers.purge removes the asset
    helpers.purge("/Game/Mats/M_Test.M_Test")
    if helpers.asset_exists("/Game/Mats/M_Test.M_Test"):
        failures.append("purge did not remove asset")
    else:
        print("PURGE ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("FIXES_020_RESULT FAIL")
        return 1
    print("FIXES_020_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())