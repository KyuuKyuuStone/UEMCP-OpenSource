# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``blueprint.edit`` handler (Batch 4, P1-6): blueprint graph node editing.

The "master gate" for AI logic editing, implemented in the UEMCPRuntime C++
module per the P0-3 safety conclusion:

* operate only on a loaded blueprint (never a freshly-created uncompiled one);
* every mutation is wrapped in FScopedTransaction + Modify() in C++, with each
  node/pin pointer validated before use (no blind indexing);
* structural changes are gated by allowWrite + confirm=true;
* edits are NOT auto-compiled or auto-saved (the UE 5.7 heavy-scene compile
  crash) — the result carries BLUEPRINT_EDIT_NOT_COMPILED and the caller runs
  blueprint.query action=compile explicitly in a clean scene.

Actions: add_node (knot/comment/variable_get/variable_set/call_function/event),
connect, disconnect, delete_node. Pure C++ helper calls; reflection stays off.
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    ensure_not_pie,
    get_bool,
    get_enum,
    get_str,
    get_unreal,
    load_asset,
    runtime_lib,
)

ACTIONS = {"add_node", "connect", "disconnect", "delete_node"}
NODE_TYPES = {"knot", "comment", "variable_get", "variable_set", "call_function", "event"}

_ERROR_CODES = {
    "graph_not_found": ("GRAPH_NOT_FOUND", "Graph not found"),
    "source_node_not_found": ("NOT_FOUND", "Source node not found"),
    "target_node_not_found": ("NOT_FOUND", "Target node not found"),
    "node_not_found": ("NOT_FOUND", "Node not found"),
    "source_pin_not_found": ("INVALID_ARGUMENT", "Source pin not found"),
    "target_pin_not_found": ("INVALID_ARGUMENT", "Target pin not found"),
    "source_pin_not_output": ("INVALID_ARGUMENT", "Source pin must be an output"),
    "target_pin_not_input": ("INVALID_ARGUMENT", "Target pin must be an input"),
    "same_pin": ("INVALID_ARGUMENT", "Cannot connect a pin to itself"),
    "variable_not_found": ("NOT_FOUND", "Variable not found on blueprint"),
    "function_not_found": ("NOT_FOUND", "Function not found on parent class"),
    "event_not_found": ("NOT_FOUND", "Event not found on parent class"),
    "member_name_required": ("INVALID_ARGUMENT", "memberName is required for this node type"),
    "unsupported_node_type": ("INVALID_ARGUMENT", "Unsupported node type"),
    "blueprint_null": ("EXECUTION_ERROR", "Blueprint is null"),
    "parent_class_null": ("EXECUTION_ERROR", "Blueprint parent class is null"),
    "create_node_failed": ("EXECUTION_ERROR", "Node creation failed"),
}


def _raise_reason(reason, context):
    base = reason.split(":", 1)[0]
    code, message = _ERROR_CODES.get(base, ("EXECUTION_ERROR", "Blueprint edit failed"))
    raise RpcError(code, "%s: %s" % (message, reason), dict(context, reason=reason))


def handle(server, params):
    check_keys(params, {"action", "blueprintPath", "graphName", "nodeType", "memberName",
                        "sourceNode", "sourcePin", "targetNode", "targetPin", "nodeName",
                        "confirm"})
    action = get_enum(params, "action", ACTIONS, required=True)
    if not server.settings.allow_write:
        raise RpcError("PERMISSION_DENIED", "blueprint.edit is a write (allowWrite=false)",
                       {"gate": "bridge.allowWrite"})
    confirm = get_bool(params, "confirm", default=False)
    if not confirm:
        raise RpcError("CONFIRMATION_REQUIRED",
                       "Blueprint graph editing is structural; confirm=true is required",
                       {"gate": "blueprint.edit.confirm", "action": action})
    ensure_not_pie("blueprint.edit %s" % action)

    lib = runtime_lib()
    if lib is None or not hasattr(lib, "connect_blueprint_pins"):
        raise RpcError("CAPABILITY_UNAVAILABLE",
                       "Blueprint node editing requires the UEMCPRuntime C++ module",
                       {"capability": "blueprintNodeEdit"})

    blueprint_path = get_str(params, "blueprintPath", required=True, max_length=512)
    bp = load_asset(blueprint_path)
    if bp is None:
        raise RpcError("NOT_FOUND", "Blueprint not found: %s" % blueprint_path,
                       {"blueprintPath": blueprint_path})
    graph_name = get_str(params, "graphName", required=True, min_length=1, max_length=256)
    ctx = {"blueprintPath": blueprint_path, "graphName": graph_name, "action": action}

    if action == "add_node":
        node_type = get_enum(params, "nodeType", NODE_TYPES, required=True)
        member_name = get_str(params, "memberName", default="", max_length=256)
        result = str(lib.add_blueprint_node(bp, graph_name, node_type, member_name) or "")
        ctx["nodeType"] = node_type
        if result.startswith("ok:"):
            node_name = result.split(":", 1)[1]
            return HandlerResult({"action": action, "nodeName": node_name, "nodeType": node_type,
                                  "graphName": graph_name, "edited": True, "compiled": False},
                                 ["BLUEPRINT_EDIT_NOT_COMPILED: run blueprint.query action=compile "
                                  "(in a clean scene) before runtime use; not auto-saved (P0-3)."])
        _raise_reason(result.split(":", 1)[1] if ":" in result else result, ctx)

    if action == "delete_node":
        node_name = get_str(params, "nodeName", required=True, min_length=1, max_length=256)
        ctx["nodeName"] = node_name
        result = str(lib.delete_blueprint_node(bp, graph_name, node_name) or "")
        if result == "ok":
            return HandlerResult({"action": action, "nodeName": node_name, "graphName": graph_name,
                                  "edited": True, "deleted": True, "compiled": False},
                                 ["BLUEPRINT_EDIT_NOT_COMPILED: run blueprint.query action=compile "
                                  "before runtime use; not auto-saved (P0-3)."])
        _raise_reason(result.split(":", 1)[1] if ":" in result else result, ctx)

    # connect / disconnect
    source_node = get_str(params, "sourceNode", required=True, min_length=1, max_length=256)
    source_pin = get_str(params, "sourcePin", required=True, min_length=1, max_length=128)
    target_node = get_str(params, "targetNode", required=True, min_length=1, max_length=256)
    target_pin = get_str(params, "targetPin", required=True, min_length=1, max_length=128)
    ctx.update({"sourceNode": source_node, "sourcePin": source_pin,
                "targetNode": target_node, "targetPin": target_pin})
    if action == "connect":
        result = str(lib.connect_blueprint_pins(bp, graph_name, source_node, source_pin,
                                                target_node, target_pin) or "")
    else:
        result = str(lib.disconnect_blueprint_pins(bp, graph_name, source_node, source_pin,
                                                   target_node, target_pin) or "")
    if result == "ok":
        return HandlerResult({"action": action, "graphName": graph_name, "sourceNode": source_node,
                              "sourcePin": source_pin, "targetNode": target_node, "targetPin": target_pin,
                              "edited": True, "compiled": False},
                             ["BLUEPRINT_EDIT_NOT_COMPILED: run blueprint.query action=compile "
                              "before runtime use; not auto-saved (P0-3)."])
    _raise_reason(result.split(":", 1)[1] if ":" in result else result, ctx)