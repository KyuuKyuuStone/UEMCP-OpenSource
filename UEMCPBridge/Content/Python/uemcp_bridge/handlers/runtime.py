# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``runtime.query`` handler (0.2.0, Fighter2D feedback P1).

Read live PIE world state (actors, components, UMG widgets) through the
optional C++ ``UEMCPRuntime`` module, so runtime bugs can be diagnosed inside
the editor instead of the "C++ UE_LOG -> package -> read packaged log" loop.

Read-only. Degrades to CAPABILITY_UNAVAILABLE when the C++ module is absent.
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

ACTIONS = {"actors", "actor_state", "widgets", "widget_tree", "animation"}


def _require_lib():
    lib = runtime_lib()
    if lib is None:
        raise RpcError(
            "CAPABILITY_UNAVAILABLE",
            "Runtime queries require the UEMCPRuntime C++ module (not compiled in)",
            {"capability": "runtime.query"},
        )
    return lib


def _split_location(text):
    try:
        x, y, z = text.split(",")
        return {"x": float(x), "y": float(y), "z": float(z)}
    except Exception:
        return {"x": 0.0, "y": 0.0, "z": 0.0}


def handle(server, params):
    check_keys(params, {"action", "classFilter", "actorName", "widgetName"})
    action = get_enum(params, "action", ACTIONS, required=True)
    class_filter = get_str(params, "classFilter", default="", max_length=256) or ""
    actor_name = get_str(params, "actorName", max_length=256)
    widget_name = get_str(params, "widgetName", max_length=256)

    if not is_pie_running():
        raise RpcError(
            "PIE_NOT_RUNNING",
            "Runtime queries require a running PIE session",
            {"action": action},
        )
    lib = _require_lib()

    if action == "actors":
        rows = lib.query_runtime_actors(class_filter) or []
        actors = []
        for row in rows:
            parts = str(row).split(":")
            if len(parts) >= 4:
                actors.append(
                    {
                        "name": parts[0],
                        "class": parts[1],
                        "label": parts[2],
                        "location": _split_location(parts[3]),
                    }
                )
        return HandlerResult({"count": len(actors), "actors": actors})

    if action == "actor_state":
        if not actor_name:
            raise RpcError(
                "INVALID_ARGUMENT",
                "actorName is required for action 'actor_state'",
                {"issues": [{"path": "actorName", "code": "required", "message": "is required"}]},
            )
        rows = [str(r) for r in (lib.get_runtime_actor_state(actor_name) or [])]
        if not rows:
            raise RpcError(
                "ACTOR_NOT_FOUND",
                "Runtime actor not found: %s" % actor_name,
                {"actorName": actor_name},
            )
        state = {"name": actor_name, "components": []}
        for row in rows:
            key, _, value = row.partition(":")
            if key in ("location", "rotation", "scale"):
                state[key] = _split_location(value)
            elif key == "component":
                state["components"].append(value)
        return HandlerResult(state)

    if action == "widgets":
        rows = lib.list_runtime_widgets() or []
        widgets = []
        for row in rows:
            parts = str(row).split(":")
            if len(parts) >= 3:
                widgets.append(
                    {"name": parts[0], "class": parts[1], "visibility": int(parts[2])}
                )
        return HandlerResult({"count": len(widgets), "widgets": widgets})

    if action == "widget_tree":
        if not widget_name:
            raise RpcError(
                "INVALID_ARGUMENT",
                "widgetName is required for action 'widget_tree'",
                {"issues": [{"path": "widgetName", "code": "required", "message": "is required"}]},
            )
        rows = [str(r) for r in (lib.get_runtime_widget_tree(widget_name) or [])]
        nodes = []
        for row in rows:
            name, _, cls = row.partition(":")
            nodes.append({"name": name, "class": cls})
        return HandlerResult({"widgetName": widget_name, "count": len(nodes), "widgets": nodes})

    if action == "animation":
        if not actor_name:
            raise RpcError(
                "INVALID_ARGUMENT",
                "actorName is required for action 'animation'",
                {"issues": [{"path": "actorName", "code": "required", "message": "is required"}]},
            )
        rows = [str(r) for r in (lib.get_runtime_anim_state(actor_name) or [])]
        if not rows:
            raise RpcError(
                "ACTOR_NOT_FOUND",
                "Runtime actor not found (or no skeletal mesh): %s" % actor_name,
                {"actorName": actor_name},
            )
        meshes = {}
        for row in rows:
            parts = row.split(":")
            kind = parts[0]
            mesh = meshes.setdefault(parts[1], {"component": parts[1], "states": [], "curves": []})
            if kind == "animInstance" and len(parts) >= 3:
                mesh["animInstanceClass"] = parts[2]
            elif kind == "noAnimInstance":
                mesh["animInstanceClass"] = None
            elif kind == "montage" and len(parts) >= 3:
                mesh.setdefault("montage", {})["path"] = ":".join(parts[2:])
            elif kind == "montagePosition" and len(parts) >= 3:
                mesh.setdefault("montage", {})["position"] = float(parts[2])
            elif kind == "montagePlayRate" and len(parts) >= 3:
                mesh.setdefault("montage", {})["playRate"] = float(parts[2])
            elif kind == "montageSection" and len(parts) >= 3:
                mesh.setdefault("montage", {})["section"] = parts[2]
            elif kind == "curve" and len(parts) >= 4:
                mesh["curves"].append({"name": parts[2], "value": float(parts[3])})
            elif kind == "state" and len(parts) >= 4:
                mesh["states"].append({"machineIndex": int(parts[2]), "state": parts[3]})
        return HandlerResult(
            {"actorName": actor_name, "count": len(meshes), "meshes": list(meshes.values())}
        )

    raise RpcError("INVALID_ARGUMENT", "Unsupported action: %s" % action, {})