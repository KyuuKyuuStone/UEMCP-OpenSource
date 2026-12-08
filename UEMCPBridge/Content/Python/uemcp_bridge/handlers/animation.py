# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``animation.inspect`` / ``animation.blueprint`` handlers (Batch 2, P0-1).

Read-only animation introspection. UE Python exposes only part of the animation
system (play length / skeleton / montage / curves); frames, rate, notifies,
bone tracks, the AnimGraph node list, state machines and the live state-machine
state are protected. The optional UEMCPRuntime C++ module reads those. Without
it, the Python-reachable fields are still returned and everything else carries a
reason code (never a silent empty success).
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_list,
    get_str,
    get_unreal,
    load_asset,
    runtime_lib,
)

INSPECT_CLASSES = {"AnimSequence", "AnimComposite", "BlendSpace", "BlendSpace1D",
                   "AnimMontage", "Skeleton"}
BLUEPRINT_INCLUDE = {"skeleton", "nodes", "stateMachines", "variables"}


def _lib_helper(name):
    lib = runtime_lib()
    if lib is not None and hasattr(lib, name):
        return getattr(lib, name)
    return None


def _kv(rows):
    """Parse ``key:value`` record lines into a dict (value kept as string)."""
    out = {}
    for row in rows or []:
        text = str(row)
        key, sep, value = text.partition(":")
        if sep:
            out[key] = value
    return out


def _num(value, cast=float):
    try:
        return cast(value)
    except (TypeError, ValueError):
        return None


def _load(path):
    asset = load_asset(path)
    if asset is None:
        raise RpcError("ASSET_NOT_FOUND", "Asset not found: %s" % path, {"assetPath": path})
    return asset


def _class_name(asset):
    try:
        return str(asset.get_class().get_name())
    except Exception:
        return ""


def _inspect_sequence(asset, path, unavailable):
    unreal = get_unreal()
    data = {"class": "AnimSequence"}
    # Python-reachable upper bound (probe-verified).
    try:
        data["playLength"] = float(asset.get_play_length())
    except Exception:
        unavailable.append({"field": "playLength", "reason": "PYTHON_API_UNAVAILABLE"})
    try:
        skel = asset.get_skeleton()
        data["skeleton"] = str(unreal.SystemLibrary.get_path_name(skel)) if skel else None
    except Exception:
        data["skeleton"] = None
    # C++ fills the protected metadata.
    info = _lib_helper("get_anim_sequence_info")
    if info is None:
        unavailable.append({"field": "numFrames/frameRate/notifies/curves/boneTracks",
                            "reason": "CPP_MODULE_UNAVAILABLE"})
        return data
    kv = _kv(info(asset))
    if "dataModel" in kv and kv["dataModel"] == "unavailable":
        unavailable.append({"field": "numFrames/frameRate/curves/boneTracks",
                            "reason": "ANIM_DATA_MODEL_UNAVAILABLE"})
    for key, cast in (("numFrames", int), ("frameRate", float), ("boneTrackCount", int),
                      ("floatCurveCount", int), ("notifyCount", int)):
        if key in kv:
            data[key] = _num(kv[key], cast)
    if "rootMotion" in kv:
        data["rootMotion"] = kv["rootMotion"] == "1"
    if "skeleton" in kv and not data.get("skeleton"):
        data["skeleton"] = kv["skeleton"]
    if "playLength" in kv and "playLength" not in data:
        data["playLength"] = _num(kv["playLength"])
    notifies = _lib_helper("get_anim_notifies")
    if notifies is not None:
        parsed = []
        for row in notifies(asset) or []:
            parts = str(row).split(":", 2)
            parsed.append({
                "time": _num(parts[0]) if parts else None,
                "name": parts[1] if len(parts) > 1 else "",
                "class": parts[2] if len(parts) > 2 else "",
            })
        data["notifies"] = parsed
    return data


def _inspect_skeleton(asset, path, unavailable):
    data = {"class": "Skeleton"}
    bones = _lib_helper("get_skeleton_bone_tree")
    if bones is None:
        unavailable.append({"field": "boneTree", "reason": "CPP_MODULE_UNAVAILABLE"})
        return data
    parsed = []
    for row in bones(asset) or []:
        parts = str(row).split(":", 2)
        parsed.append({
            "index": _num(parts[0], int) if parts else None,
            "name": parts[1] if len(parts) > 1 else "",
            "parentIndex": _num(parts[2], int) if len(parts) > 2 else None,
        })
    data["boneCount"] = len(parsed)
    data["bones"] = parsed
    return data


def _inspect_blendspace(asset, path, unavailable):
    data = {"class": _class_name(asset)}
    info = _lib_helper("get_blend_space_info")
    if info is None:
        unavailable.append({"field": "axes/samples", "reason": "CPP_MODULE_UNAVAILABLE"})
        return data
    axes, samples = [], []
    for row in info(asset) or []:
        text = str(row)
        if text.startswith("axis:"):
            parts = text.split(":")
            axes.append({"index": _num(parts[1], int), "name": parts[2] if len(parts) > 2 else "",
                         "min": _num(parts[3]) if len(parts) > 3 else None,
                         "max": _num(parts[4]) if len(parts) > 4 else None})
        elif text.startswith("sample:"):
            parts = text.split(":", 2)
            coords = parts[1].split(",") if len(parts) > 1 else []
            samples.append({"x": _num(coords[0]) if coords else None,
                            "y": _num(coords[1]) if len(coords) > 1 else None,
                            "animation": parts[2] if len(parts) > 2 else ""})
    data["axes"] = axes
    data["samples"] = samples
    return data


def _inspect_montage(asset, path, unavailable):
    data = {"class": "AnimMontage"}
    try:
        data["playLength"] = float(asset.get_play_length())
    except Exception:
        pass
    info = _lib_helper("get_montage_info")
    if info is None:
        unavailable.append({"field": "sections/slots", "reason": "CPP_MODULE_UNAVAILABLE"})
        return data
    sections, slots = [], []
    for row in info(asset) or []:
        text = str(row)
        if text.startswith("section:"):
            parts = text.split(":")
            sections.append({"name": parts[1] if len(parts) > 1 else "",
                             "start": _num(parts[2]) if len(parts) > 2 else None})
        elif text.startswith("slot:"):
            slots.append(text.split(":", 1)[1])
    data["sections"] = sections
    data["slots"] = slots
    return data


def handle_inspect(server, params):
    check_keys(params, {"assetPath"})
    path = get_str(params, "assetPath", required=True, max_length=512)
    asset = _load(path)
    unreal = get_unreal()
    cls = _class_name(asset)
    unavailable = []
    if isinstance(asset, unreal.AnimSequence):
        data = _inspect_sequence(asset, path, unavailable)
    elif isinstance(asset, unreal.Skeleton):
        data = _inspect_skeleton(asset, path, unavailable)
    elif isinstance(asset, unreal.BlendSpace):
        data = _inspect_blendspace(asset, path, unavailable)
    elif isinstance(asset, unreal.AnimMontage):
        data = _inspect_montage(asset, path, unavailable)
    else:
        raise RpcError(
            "UNSUPPORTED_ANIM_CLASS",
            "animation.inspect supports AnimSequence/BlendSpace/AnimMontage/Skeleton; got %s" % cls,
            {"assetPath": path, "class": cls, "supported": sorted(INSPECT_CLASSES)},
        )
    data["assetPath"] = path
    data["unavailable"] = unavailable
    warnings = ["ANIM_METADATA_PARTIAL: %s" % u["field"] for u in unavailable]
    return HandlerResult(data, warnings)


def handle_blueprint(server, params):
    check_keys(params, {"blueprintPath", "include"})
    path = get_str(params, "blueprintPath", required=True, max_length=512)
    include = get_list(params, "include", default=sorted(BLUEPRINT_INCLUDE),
                       max_items=len(BLUEPRINT_INCLUDE), item_type=str) or sorted(BLUEPRINT_INCLUDE)
    for value in include:
        if value not in BLUEPRINT_INCLUDE:
            raise RpcError(
                "INVALID_ARGUMENT",
                "include must be one of %s" % ", ".join(sorted(BLUEPRINT_INCLUDE)),
                {"issues": [{"path": "include", "code": "invalid_enum_value", "message": value}]},
            )
    asset = _load(path)
    unreal = get_unreal()
    if not isinstance(asset, unreal.AnimBlueprint):
        raise RpcError(
            "NOT_AN_ANIM_BLUEPRINT",
            "Asset is not an AnimBlueprint: %s" % path,
            {"blueprintPath": path, "class": _class_name(asset)},
        )
    data = {"blueprintPath": path}
    unavailable = []
    warnings = []

    # Python-reachable: target skeleton + the AnimGraph object via find_graph.
    try:
        skel = asset.get_editor_property("target_skeleton")
        data["targetSkeleton"] = str(unreal.SystemLibrary.get_path_name(skel)) if skel else None
    except Exception:
        data["targetSkeleton"] = None

    graph = None
    try:
        graph = unreal.BlueprintEditorLibrary.find_graph(asset, "AnimGraph")
    except Exception:
        graph = None

    if "nodes" in include:
        nodes_fn = _lib_helper("get_anim_graph_nodes")
        if graph is None:
            unavailable.append({"field": "animGraphNodes", "reason": "ANIM_GRAPH_NOT_FOUND"})
            data["animGraphNodes"] = []
        elif nodes_fn is None:
            unavailable.append({"field": "animGraphNodes", "reason": "CPP_MODULE_UNAVAILABLE"})
            data["animGraphNodes"] = []
        else:
            nodes = []
            for row in nodes_fn(graph) or []:
                parts = str(row).split(":", 3)
                nodes.append({"index": _num(parts[0], int) if parts else None,
                              "class": parts[1] if len(parts) > 1 else "",
                              "name": parts[2] if len(parts) > 2 else "",
                              "title": parts[3] if len(parts) > 3 else ""})
            data["animGraphNodes"] = nodes
            data["nodeCount"] = len(nodes)

    if "stateMachines" in include:
        sm_fn = _lib_helper("get_anim_state_machines")
        if graph is None or sm_fn is None:
            unavailable.append({"field": "stateMachines",
                                "reason": "ANIM_GRAPH_NOT_FOUND" if graph is None else "CPP_MODULE_UNAVAILABLE"})
            data["stateMachines"] = []
        else:
            machines = {}
            for row in sm_fn(graph) or []:
                parts = str(row).split(":", 1)
                machine = parts[0]
                state = parts[1] if len(parts) > 1 else ""
                machines.setdefault(machine, []).append(state)
            data["stateMachines"] = [{"name": k, "states": v} for k, v in machines.items()]

    if "variables" in include:
        # UBlueprint.NewVariables is protected in engine Python (same boundary as
        # blueprint.query); report the reason rather than a hollow empty list.
        data["variables"] = []
        data["variablesUnavailable"] = "NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON"
        unavailable.append({"field": "variables", "reason": "NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON"})

    data["unavailable"] = unavailable
    for u in unavailable:
        warnings.append("ANIM_BLUEPRINT_PARTIAL: %s (%s)" % (u["field"], u["reason"]))
    return HandlerResult(data, warnings)