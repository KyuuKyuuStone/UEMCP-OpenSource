# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``umg.runtime`` handler (Batch 4, P1-9): runtime refresh of displayed widgets.

Operates on LIVE UUserWidget instances in the running PIE world (not the asset
tree): list widgets, read a TextBlock child's text, and set it at runtime so an
already-displayed HUD can be refreshed without rebuilding the widget. Backed by
the UEMCPRuntime C++ module.

Division of labor (P1-9 honest boundary): this refreshes existing displayed
widgets. Authoring *persistent* data/event bindings (bind_property/bind_event)
is runtime gameplay logic and belongs in C++/Blueprint, not the bridge — the
bridge authors the scene and refreshes live widgets, it does not ship logic.

Actions: list (read), get_text (read), set_text (write, allowWrite). All require
a running PIE session.
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_enum,
    get_str,
    is_pie_running,
    runtime_lib,
)

ACTIONS = {"list", "get_text", "set_text", "spawn"}


def _lib():
    lib = runtime_lib()
    if lib is None or not hasattr(lib, "set_runtime_widget_text"):
        raise RpcError("CAPABILITY_UNAVAILABLE",
                       "Runtime UMG refresh requires the UEMCPRuntime C++ module",
                       {"capability": "umg.runtime"})
    return lib


def _parse_ok(result):
    result = str(result or "")
    if result.startswith("ok"):
        return True, result.split(":", 1)[1] if ":" in result else ""
    return False, result.split(":", 1)[1] if ":" in result else result


_RUNTIME_ERRORS = {
    "widget_not_found": ("NOT_FOUND", "Live widget not found in PIE world"),
    "child_not_found": ("NOT_FOUND", "Child widget not found in live widget tree"),
    "not_a_textblock": ("INVALID_ARGUMENT", "Child widget is not a TextBlock"),
    "no_pie": ("EDITOR_UNSAFE_STATE", "No running PIE session"),
    "class_not_found": ("NOT_FOUND", "Widget generated class not found"),
    "create_failed": ("EXECUTION_ERROR", "CreateWidget returned null"),
}


def handle(server, params):
    check_keys(params, {"action", "widgetName", "childName", "text", "widgetClassPath"})
    action = get_enum(params, "action", ACTIONS, required=True)
    if not is_pie_running():
        raise RpcError("EDITOR_UNSAFE_STATE",
                       "umg.runtime requires a running PIE session (live widgets)",
                       {"state": "no_pie"})
    lib = _lib()

    if action == "list":
        rows = [str(x) for x in (lib.list_runtime_widgets() or [])]
        widgets = []
        for row in rows:
            parts = row.split(":")
            widgets.append({"name": parts[0] if parts else row,
                            "class": parts[1] if len(parts) > 1 else "",
                            "visibility": parts[2] if len(parts) > 2 else ""})
        return HandlerResult({"widgets": widgets, "count": len(widgets)})

    if action == "spawn":
        if not server.settings.allow_write:
            raise RpcError("PERMISSION_DENIED", "umg.runtime spawn is a write (allowWrite=false)",
                           {"gate": "bridge.allowWrite"})
        class_path = get_str(params, "widgetClassPath", required=True, min_length=1, max_length=512)
        okflag, payload = _parse_ok(lib.spawn_runtime_widget(class_path))
        if okflag:
            return HandlerResult({"widgetName": payload, "widgetClassPath": class_path, "spawned": True},
                                 ["UMG_RUNTIME_SPAWN: widget added to the PIE viewport; runtime-only, not persisted"])
        code, message = _RUNTIME_ERRORS.get(payload, ("EXECUTION_ERROR", "Runtime widget spawn failed"))
        raise RpcError(code, "%s: %s" % (message, payload),
                       {"widgetClassPath": class_path, "reason": payload})

    widget_name = get_str(params, "widgetName", required=True, min_length=1, max_length=256)
    child_name = get_str(params, "childName", required=True, min_length=1, max_length=256)

    if action == "get_text":
        okflag, payload = _parse_ok(lib.get_runtime_widget_text(widget_name, child_name))
        if okflag:
            return HandlerResult({"widgetName": widget_name, "childName": child_name, "text": payload})
        code, message = _RUNTIME_ERRORS.get(payload, ("EXECUTION_ERROR", "Runtime widget read failed"))
        raise RpcError(code, "%s: %s" % (message, payload),
                       {"widgetName": widget_name, "childName": child_name, "reason": payload})

    # set_text (write)
    if not server.settings.allow_write:
        raise RpcError("PERMISSION_DENIED", "umg.runtime set_text is a write (allowWrite=false)",
                       {"gate": "bridge.allowWrite"})
    text = get_str(params, "text", required=True, max_length=2048)
    okflag, payload = _parse_ok(lib.set_runtime_widget_text(widget_name, child_name, text))
    if okflag:
        return HandlerResult({"widgetName": widget_name, "childName": child_name,
                              "text": text, "written": True},
                             ["UMG_RUNTIME_REFRESH: live widget text updated; not persisted to the asset"])
    code, message = _RUNTIME_ERRORS.get(payload, ("EXECUTION_ERROR", "Runtime widget write failed"))
    raise RpcError(code, "%s: %s" % (message, payload),
                   {"widgetName": widget_name, "childName": child_name, "reason": payload})