# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""Reflection safety gate self-check (no editor required).

0.1.7 safety patch (project feedback 2026-12, Datengxia UE 5.7 crashes):

* ``allowReflection`` defaults to False; env / project JSON can opt in;
* ``enforce_gates`` blocks ``object.call`` / ``object.reflect`` with
  ``PERMISSION_DENIED`` + ``gate=bridge.allowReflection`` when disabled;
* transient-UObject functions (``get_static_mesh_description`` ...) stay
  blocked even with ``allowReflection=true`` (``reason=transient_uobject``);
* ``policy_snapshot`` exposes ``reflection``; ``editor.status`` policies
  section exposes ``disabledByPolicy`` with gate reasons;
* ``rpc.policy_disabled_methods`` lists the whole policy boundary.

Exit code 0 = PASS, 1 = FAIL.
"""

import json
import os
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

from uemcp_bridge import rpc  # noqa: E402
from uemcp_bridge.errors import RpcError  # noqa: E402
from uemcp_bridge.handlers import objects, status  # noqa: E402
from uemcp_bridge.settings import Settings  # noqa: E402


class _Server(object):
    def __init__(self, settings):
        self.settings = settings
        self.capabilities = {}


def _expect(code, fn):
    try:
        fn()
    except RpcError as exc:
        if exc.code != code:
            return "expected %s got %s" % (code, exc.code)
        return exc
    return "no RpcError raised (expected %s)" % code


def check_defaults(failures):
    saved = {k: v for k, v in os.environ.items() if k.startswith("UEMCP_BRIDGE_")}
    for key in saved:
        os.environ.pop(key)
    try:
        empty = tempfile.mkdtemp(prefix="uemcp_refl_empty_")
        settings = Settings.load(empty)
        if settings.allow_reflection is not False:
            failures.append("defaults: allow_reflection=%r" % settings.allow_reflection)
        policy = settings.policy_snapshot()
        if policy.get("reflection") is not False:
            failures.append("defaults: policy.reflection=%r" % policy.get("reflection"))
        expected = {
            "mode", "write", "exec", "console", "reflection",
            "destructive", "source", "envOverrides",
        }
        if set(policy) != expected:
            failures.append("defaults: policy keys=%r" % sorted(policy))
        print("REFLECTION_DEFAULTS allowReflection=False policy.keys=8")
    finally:
        for key in list(os.environ):
            if key.startswith("UEMCP_BRIDGE_"):
                os.environ.pop(key)
        os.environ.update(saved)


def check_opt_in(failures):
    saved = {k: v for k, v in os.environ.items() if k.startswith("UEMCP_BRIDGE_")}
    for key in saved:
        os.environ.pop(key)
    try:
        project = tempfile.mkdtemp(prefix="uemcp_refl_proj_")
        settings_dir = os.path.join(project, "Saved", "UEMCP")
        os.makedirs(settings_dir, exist_ok=True)
        with open(os.path.join(settings_dir, "bridge-settings.json"), "w", encoding="utf-8") as h:
            json.dump({"allowReflection": True}, h)
        settings = Settings.load(project)
        if settings.allow_reflection is not True:
            failures.append("opt-in: file allowReflection=%r" % settings.allow_reflection)
        os.environ["UEMCP_BRIDGE_ALLOW_REFLECTION"] = "false"
        settings = Settings.load(project)
        if settings.allow_reflection is not False:
            failures.append("opt-in: env override=%r" % settings.allow_reflection)
        if "UEMCP_BRIDGE_ALLOW_REFLECTION" not in settings.env_overrides:
            failures.append("opt-in: env_overrides=%r" % (settings.env_overrides,))
        print("REFLECTION_OPT_IN file/env precedence ok")
    finally:
        for key in list(os.environ):
            if key.startswith("UEMCP_BRIDGE_"):
                os.environ.pop(key)
        os.environ.update(saved)


def check_gates(failures):
    # object.reflect is not a write method: the reflection gate must fire
    # even when allowWrite=true.
    settings = Settings(allow_write=True, allow_reflection=False)
    server = _Server(settings)
    for method in ("object.call", "object.reflect"):
        result = _expect("PERMISSION_DENIED", lambda m=method: rpc.enforce_gates(server, m, {}))
        if isinstance(result, str):
            failures.append("gate %s: %s" % (method, result))
        elif result.details.get("gate") != "bridge.allowReflection":
            failures.append("gate %s: details=%r" % (method, result.details))
    # Opted in: both pass the gate layer.
    settings = Settings(allow_write=True, allow_reflection=True)
    server = _Server(settings)
    for method in ("object.call", "object.reflect"):
        try:
            rpc.enforce_gates(server, method, {})
        except RpcError as exc:
            failures.append("gate-open %s: unexpected %s" % (method, exc.code))
    # Default policy still blocks object.call at the write gate first.
    settings = Settings()
    result = _expect("PERMISSION_DENIED", lambda: rpc.enforce_gates(_Server(settings), "object.call", {}))
    if isinstance(result, str):
        failures.append("gate write-first: %s" % result)
    elif result.details.get("gate") != "bridge.allowWrite":
        failures.append("gate write-first: details=%r" % result.details)
    print("REFLECTION_GATES denied=call/reflect open=pass write-first=ok")


def check_transient_blacklist(failures):
    # Even with every gate open, transient-UObject returns stay blocked.
    settings = Settings(allow_write=True, allow_reflection=True)
    server = _Server(settings)
    for function in ("get_static_mesh_description", "GetStaticMeshDescription",
                     "create_static_mesh_description"):
        params = {"target": "/Game/Maps/Test.Test:PersistentLevel.MyActor", "function": function}
        result = _expect("PERMISSION_DENIED", lambda p=params: objects.handle_call(server, p))
        if isinstance(result, str):
            failures.append("transient %s: %s" % (function, result))
            continue
        if result.details.get("reason") != "transient_uobject":
            failures.append("transient %s: reason=%r" % (function, result.details.get("reason")))
        rule = result.details.get("matchedRule", "")
        if not rule.startswith("transient:"):
            failures.append("transient %s: matchedRule=%r" % (function, rule))
    print("TRANSIENT_BLACKLIST blocked=3 reason=transient_uobject")


def check_transparency(failures):
    settings = Settings()
    disabled = rpc.policy_disabled_methods(settings)
    by_method = {item["method"]: item for item in disabled}
    for method, gate in (
        ("object.reflect", "bridge.allowReflection"),
        ("object.call", "bridge.allowWrite"),
        ("python.exec", "bridge.allowExec"),
        ("console.command", "bridge.allowConsole"),
        ("actor.edit", "bridge.allowWrite"),
        ("pie.control", "bridge.allowWrite"),
    ):
        item = by_method.get(method)
        if item is None or item.get("gate") != gate:
            failures.append("transparency: %s -> %r" % (method, item))
    if rpc.policy_disabled_methods(Settings(allow_write=True, allow_exec=True,
                                            allow_console=True, allow_reflection=True)):
        failures.append("transparency: all-open list not empty")
    # editor.status policies section carries the boundary without unreal.
    server = _Server(settings)
    result = status.handle(server, {"sections": ["policies"]})
    policies = result.data.get("policies", {})
    if policies.get("reflection") is not False:
        failures.append("transparency: status reflection=%r" % policies.get("reflection"))
    if not isinstance(policies.get("disabledByPolicy"), list) or not policies["disabledByPolicy"]:
        failures.append("transparency: status disabledByPolicy=%r" % policies.get("disabledByPolicy"))
    print("POLICY_TRANSPARENCY disabledByPolicy=%d methods all-open=0" % len(disabled))


def main():
    failures = []
    check_defaults(failures)
    check_opt_in(failures)
    check_gates(failures)
    check_transient_blacklist(failures)
    check_transparency(failures)
    if failures:
        for item in failures:
            print("FAIL %s" % item)
        print("REFLECTION_GATE_RESULT FAIL")
        return 1
    print("REFLECTION_GATE_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())