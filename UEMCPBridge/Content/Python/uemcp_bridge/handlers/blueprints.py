# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``blueprint.query`` handler (architecture doc section 5.10).

Node editing is not available through the UE 5.4 Python API; such requests
return ``CAPABILITY_UNAVAILABLE`` (architecture doc section 8.1).
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_bool,
    get_enum,
    get_int,
    get_list,
    get_str,
    get_unreal,
    load_asset,
)

ALL_ACTIONS = {"query", "compile"}
EDIT_ACTIONS = {
    "edit",
    "add_node",
    "add_nodes",
    "create_node",
    "connect",
    "connect_pins",
    "link",
    "disconnect",
    "disconnect_pins",
    "delete_node",
    "remove_node",
    "add_variable",
    "remove_variable",
    "edit_anim_blueprint",
    "add_state",
    "connect_state",
}
INCLUDE_VALUES = {
    "parent",
    "variables",
    "components",
    "graphs",
    "interfaces",
    "compileState",
}
DEFAULT_INCLUDE = ["parent", "variables", "graphs", "compileState"]

# EPropertyFlags (stable across UE versions).
_CPF_EDIT = 0x0000000000000001
_CPF_NET = 0x0000000000000020
_CPF_EXPOSE_ON_SPAWN = 0x0000000000000080


def _describe_exception(exc):
    message = str(exc)
    return "%s: %s" % (exc.__class__.__name__, message) if message else exc.__class__.__name__


_STRUCTURE_PROBES = (
    "parent_class",
    "new_variables",
    "ubergraph_pages",
    "function_graphs",
    "macro_graphs",
)


def _structure_diagnostics(blueprint):
    """Record what each introspection probe returned or raised.

    Used to turn a silent "empty success" into an actionable error: when the
    editor Python API exposes none of the structure properties we report the
    per-property outcome instead of returning an empty blueprint.
    """
    diagnostics = {}
    for prop in _STRUCTURE_PROBES:
        try:
            value = blueprint.get_editor_property(prop)
        except Exception as exc:
            diagnostics[prop] = {"ok": False, "error": _describe_exception(exc)}
            continue
        try:
            count = len(value) if isinstance(value, (list, tuple)) else None
        except Exception:
            count = None
        diagnostics[prop] = {"ok": True, "type": type(value).__name__, "count": count}
    return diagnostics


def _load_blueprint(path):
    unreal = get_unreal()
    asset = load_asset(path)
    if asset is None:
        raise RpcError(
            "BLUEPRINT_NOT_FOUND",
            "Blueprint not found: %s" % path,
            {"blueprintPath": path},
        )
    if not isinstance(asset, unreal.Blueprint):
        actual = ""
        try:
            actual = str(asset.get_class().get_name())
        except Exception:
            pass
        raise RpcError(
            "NOT_A_BLUEPRINT",
            "Asset is not a Blueprint: %s" % path,
            {"path": path, "actualClass": actual},
        )
    return asset


def _short_class_name(tag_value):
    """Turn an asset-registry class path into a short class name.

    ``"/Script/CoreUObject.Class'/Script/Engine.Actor'"`` -> ``"Actor"``
    """
    text = str(tag_value or "")
    if not text or text == "None":
        return ""
    if "'" in text:
        inner = text.split("'", 1)[1].rstrip("'")
        return inner.rsplit(".", 1)[-1] or inner.rsplit("/", 1)[-1]
    return text.rsplit(".", 1)[-1]


def _registry_tags(asset_path):
    """Read Asset Registry tags for a Blueprint.

    Blueprint structure properties (``ParentClass``, ``NewVariables``,
    ``UbergraphPages``...) are *protected* on ``UBlueprint`` and cannot be read
    through ``get_editor_property`` in UE 5.4/5.7 Python. The Asset Registry
    does expose a few of them as tags, which is the only supported read path we
    found (verified on UE 5.4.4: ``ParentClass`` -> ``/Script/Engine.Actor``).
    """
    unreal = get_unreal()
    tags = {}
    try:
        registry = unreal.AssetRegistryHelpers.get_asset_registry()
        assets = registry.get_assets_by_package_name(asset_path) or []
    except Exception:
        return tags
    data = None
    short_name = asset_path.rsplit("/", 1)[-1]
    for candidate in assets:
        try:
            if str(candidate.asset_name) == short_name:
                data = candidate
                break
        except Exception:
            continue
    if data is None and assets:
        data = assets[0]
    if data is None:
        return tags
    try:
        raw = dict(data.get_tags_and_values())
    except Exception:
        raw = {}
    for key in ("ParentClass", "GeneratedClass", "NativeParentClass", "BlueprintType"):
        try:
            tags[key] = str(data.get_tag_value(key))
        except Exception:
            if key in raw:
                tags[key] = str(raw[key])
    return tags


_KNOWN_GRAPH_NAMES = (
    ("EventGraph", "event"),
    ("UserConstructionScript", "function"),
    ("AnimGraph", "anim"),
)


def _graph_name(graph):
    try:
        return str(graph.get_name())
    except Exception:
        return ""


def _collect_graphs(blueprint):
    """Single source of reachable ``(graph, kind)`` pairs.

    ``UBlueprint.UbergraphPages/FunctionGraphs/MacroGraphs`` are protected in
    engine Python, so besides those lists we probe well-known names through
    ``BlueprintEditorLibrary.find_graph`` (EventGraph / AnimGraph / ...).  Both
    the displayed ``graphs`` list and ``graphName`` selection derive from THIS
    one collection, so "listed == queryable by name" holds (feedback round 3
    P0-2: AnimGraph was listed but graphName=AnimGraph returned GRAPH_NOT_FOUND
    because selection only used the protected lists).
    """
    unreal = get_unreal()
    events, functions, macros = _graphs(blueprint)
    pairs = [(graph, "event") for graph in events]
    pairs += [(graph, "function") for graph in functions]
    pairs += [(graph, "macro") for graph in macros]
    seen = set()
    for graph, _kind in pairs:
        seen.add(_graph_name(graph))
    for name, kind in _KNOWN_GRAPH_NAMES:
        if name in seen:
            continue
        try:
            graph = unreal.BlueprintEditorLibrary.find_graph(blueprint, name)
        except Exception:
            continue
        if graph is None:
            continue
        pairs.append((graph, kind))
        seen.add(name)
    return pairs


def _entries_from_pairs(pairs):
    """Display entries (name/kind/nodeCount) from collected graph pairs."""
    entries = []
    for graph, kind in pairs:
        entry = {"name": _graph_name(graph), "kind": kind}
        try:
            entry["nodeCount"] = len(graph.get_editor_property("nodes"))
        except Exception:
            entry["nodeCountAvailable"] = False
        entries.append(entry)
    return entries


def _pin_type_string(pin_type):
    unreal = get_unreal()
    try:
        category = str(getattr(pin_type, "pin_category", ""))
        sub_category = str(getattr(pin_type, "pin_sub_category", ""))
        sub_object = getattr(pin_type, "pin_sub_object", None)
    except Exception:
        return ""
    if sub_object is not None:
        try:
            sub_category = str(unreal.SystemLibrary.get_path_name(sub_object)) or sub_category
        except Exception:
            pass
    if sub_category:
        return "%s:%s" % (category, sub_category)
    return category


def _variables(bp):
    variables = []
    try:
        entries = bp.get_editor_property("new_variables")
    except Exception:
        return variables
    for entry in entries or []:
        flags = 0
        try:
            flags = int(getattr(entry, "property_flags", 0) or 0)
        except Exception:
            flags = 0
        variables.append(
            {
                "name": str(getattr(entry, "var_name", "")),
                "type": _pin_type_string(getattr(entry, "var_type", None)),
                "defaultValue": str(getattr(entry, "default_value", "")),
                "instanceEditable": bool(flags & _CPF_EDIT),
                "exposeOnSpawn": bool(flags & _CPF_EXPOSE_ON_SPAWN),
                "replicated": bool(flags & _CPF_NET),
            }
        )
    return variables


def _components(bp):
    components = []
    try:
        templates = bp.get_editor_property("component_templates")
    except Exception:
        templates = []
    for template in templates or []:
        class_name = ""
        try:
            component_class = getattr(template, "component_class", None)
            class_name = str(component_class.get_name()) if component_class else ""
        except Exception:
            class_name = ""
        components.append(
            {
                "name": str(getattr(template, "component_name", "")),
                "class": class_name,
                "parent": None,
            }
        )
    return components


def _graphs(bp):
    events = []
    functions = []
    macros = []
    try:
        for graph in bp.get_editor_property("ubergraph_pages") or []:
            events.append(graph)
    except Exception:
        pass
    try:
        for graph in bp.get_editor_property("function_graphs") or []:
            functions.append(graph)
    except Exception:
        pass
    try:
        for graph in bp.get_editor_property("macro_graphs") or []:
            macros.append(graph)
    except Exception:
        pass
    return events, functions, macros


def _interfaces(bp):
    names = []
    try:
        entries = bp.get_editor_property("implemented_interfaces")
    except Exception:
        return names
    for entry in entries or []:
        try:
            interface = getattr(entry, "interface", None)
            names.append(str(interface.get_name()) if interface else "")
        except Exception:
            continue
    return [name for name in names if name]


def _compile_state(bp):
    raw = None
    try:
        raw = bp.get_editor_property("status")
    except Exception:
        raw = None
    name = str(getattr(raw, "name", raw) or "").upper().replace("_", "")
    if "UPTODATE" in name:
        status = "up_to_date"
    elif "DIRTY" in name:
        status = "dirty"
    elif "ERROR" in name:
        status = "error"
    else:
        status = "unknown"
    return {"status": status, "errors": 0, "warnings": 0}


def _read_nodes(graph, limit):
    unreal = get_unreal()
    nodes = graph.get_editor_property("nodes")
    output = []
    for node in list(nodes or [])[:limit]:
        guid = ""
        try:
            guid = str(node.get_editor_property("node_guid"))
        except Exception:
            pass
        x = 0
        y = 0
        try:
            x = int(node.get_editor_property("node_pos_x"))
            y = int(node.get_editor_property("node_pos_y"))
        except Exception:
            pass
        title = ""
        try:
            title = str(node.get_editor_property("node_comment") or "")
        except Exception:
            title = ""
        if not title:
            try:
                title = str(node.get_name())
            except Exception:
                title = ""
        class_name = ""
        try:
            class_name = str(node.get_class().get_name())
        except Exception:
            pass

        pins = []
        try:
            raw_pins = node.get_editor_property("pins") or []
        except Exception:
            raw_pins = []
        for pin in raw_pins:
            pin_name = ""
            try:
                pin_name = str(pin.get_editor_property("pin_name"))
            except Exception:
                pass
            direction_raw = None
            try:
                direction_raw = pin.get_editor_property("direction")
            except Exception:
                pass
            direction_text = str(getattr(direction_raw, "name", direction_raw)).lower()
            direction = "input" if "input" in direction_text else "output"
            pin_type_text = ""
            try:
                pin_type_text = _pin_type_string(pin.get_editor_property("pin_type"))
            except Exception:
                pass
            linked = []
            try:
                for linked_pin in pin.get_editor_property("linked_to") or []:
                    try:
                        linked.append(str(linked_pin.get_owning_node().get_name()))
                    except Exception:
                        continue
            except Exception:
                pass
            pins.append(
                {
                    "name": pin_name,
                    "direction": direction,
                    "type": pin_type_text,
                    "linkedTo": linked,
                }
            )

        output.append(
            {
                "guid": guid,
                "class": class_name,
                "title": title,
                "x": x,
                "y": y,
                "pins": pins,
            }
        )
    return output


def _save_asset(path):
    try:
        unreal = get_unreal()
        return bool(
            unreal.get_editor_subsystem(unreal.EditorAssetSubsystem).save_asset(
                path, False
            )
        )
    except Exception:
        return False


def handle(server, params):
    action = params.get("action")
    if action in EDIT_ACTIONS:
        ue_version = getattr(server, "ue_version", "") or "this engine"
        raise RpcError(
            "CAPABILITY_UNAVAILABLE",
            "Blueprint node editing is not exposed by UE %s editor Python "
            "(engine API limitation, not an installation problem)" % ue_version,
            {
                "capability": "blueprintNodeEdit",
                "action": action,
                "ueVersion": ue_version,
                "suggestion": "Node create/connect/delete moved to the dedicated "
                              "blueprint.edit method (ue_blueprint_edit, 0.2.0 Batch 4 "
                              "P1-6) backed by the UEMCPRuntime C++ module. Use "
                              "action=add_node/connect/disconnect/delete_node there "
                              "(allowWrite + confirm=true); blueprint.query stays read-only.",
            },
        )

    check_keys(
        params,
        {
            "action",
            "blueprintPath",
            "include",
            "graphName",
            "includeNodes",
            "nodeLimit",
            "save",
        },
    )
    action = get_enum(params, "action", ALL_ACTIONS, required=True)
    blueprint_path = get_str(
        params, "blueprintPath", max_length=512, required=True
    )
    include = get_list(
        params, "include", default=DEFAULT_INCLUDE, max_items=len(INCLUDE_VALUES),
        item_type=str,
    )
    for index, value in enumerate(include):
        if value not in INCLUDE_VALUES:
            raise RpcError(
                "INVALID_ARGUMENT",
                "include[%d] must be one of %s"
                % (index, ", ".join(sorted(INCLUDE_VALUES))),
                {
                    "issues": [
                        {
                            "path": "include[%d]" % index,
                            "code": "invalid_enum_value",
                            "message": "must be one of %s" % ", ".join(sorted(INCLUDE_VALUES)),
                        }
                    ]
                },
            )
    graph_name = get_str(params, "graphName", max_length=256)
    include_nodes = get_bool(params, "includeNodes", default=False)
    node_limit = get_int(params, "nodeLimit", default=500, minimum=1, maximum=2000)
    save = get_bool(params, "save", default=False)

    if save and not server.settings.allow_write:
        raise RpcError(
            "PERMISSION_DENIED",
            "Saving is disabled (allowWrite=false)",
            {"gate": "bridge.allowWrite"},
        )

    blueprint = _load_blueprint(blueprint_path)
    unreal = get_unreal()
    warnings = []

    if action == "compile":
        try:
            unreal.BlueprintEditorLibrary.compile_blueprint(blueprint)
        except Exception as exc:
            raise RpcError(
                "COMPILE_FAILED",
                "Blueprint compilation raised: %s" % exc,
                {"blueprintPath": blueprint_path, "errors": [str(exc)], "warnings": []},
            )
        state = _compile_state(blueprint)
        if state["status"] == "error":
            raise RpcError(
                "COMPILE_FAILED",
                "Blueprint still has compile errors: %s" % blueprint_path,
                {"blueprintPath": blueprint_path, "errors": [], "warnings": []},
            )
        saved = False
        if save:
            saved = _save_asset(blueprint_path)
            if not saved:
                warnings.append("SAVE_FAILED: save_asset returned false")
        return HandlerResult(
            {
                "blueprintPath": blueprint_path,
                "compileState": state,
                "saved": saved,
            },
            warnings,
        )

    # action == "query"
    data = {"blueprintPath": blueprint_path}
    structure_errors = {}
    registry_tags = _registry_tags(blueprint_path)

    if "parent" in include:
        try:
            parent = blueprint.get_editor_property("parent_class")
            data["parentClass"] = str(parent.get_name()) if parent else ""
        except Exception as exc:
            data["parentClass"] = ""
            structure_errors["parent_class"] = _describe_exception(exc)
        if not data["parentClass"]:
            # Engine Python marks UBlueprint.ParentClass as protected; the Asset
            # Registry tag is the supported read path (verified on 5.4.4).
            fallback = _short_class_name(registry_tags.get("ParentClass"))
            if fallback:
                data["parentClass"] = fallback
                data["parentClassSource"] = "asset-registry"
            else:
                warnings.append("PARENT_CLASS_UNAVAILABLE")

    if registry_tags.get("GeneratedClass"):
        data["generatedClass"] = _short_class_name(registry_tags.get("GeneratedClass"))
    else:
        try:
            generated = blueprint.generated_class()
            if generated:
                data["generatedClass"] = str(generated.get_name())
        except Exception as exc:
            structure_errors["generated_class"] = _describe_exception(exc)

    if registry_tags.get("BlueprintType"):
        data["blueprintType"] = registry_tags["BlueprintType"]

    if "variables" in include:
        data["variables"] = _variables(blueprint)
        if not data["variables"]:
            # UBlueprint.NewVariables is protected in engine Python; report the
            # reason instead of an empty list that looks like "no variables".
            data["variablesUnavailable"] = "NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON"

    if "components" in include:
        data["components"] = _components(blueprint)
        warnings.append("COMPONENT_HIERARCHY_NOT_EXPOSED")

    # Single source of reachable graphs (protected lists + name-discovered).
    # The display list and graphName selection both derive from it, so every
    # graph listed under "graphs" is queryable by name (feedback round 3 P0-2).
    graph_pairs = _collect_graphs(blueprint)
    graph_entries = _entries_from_pairs(graph_pairs)

    selected_graphs = graph_pairs if ("graphs" in include or include_nodes) else []

    if graph_name is not None:
        matching = [
            (graph, kind)
            for graph, kind in graph_pairs
            if _graph_name(graph) == graph_name
        ]
        if not matching:
            # Last resort: ask the engine directly for a name outside the
            # known-name probe that find_graph can still resolve.
            try:
                direct = unreal.BlueprintEditorLibrary.find_graph(blueprint, graph_name)
            except Exception:
                direct = None
            if direct is not None:
                matching = [(direct, "discovered")]
        if not matching:
            raise RpcError(
                "GRAPH_NOT_FOUND",
                "Graph not found: %s" % graph_name,
                {
                    "blueprintPath": blueprint_path,
                    "graphName": graph_name,
                    "availableGraphs": [entry["name"] for entry in graph_entries],
                },
            )
        selected_graphs = matching

    if "graphs" in include:
        data["graphs"] = graph_entries
        if not graph_entries:
            data["graphsUnavailable"] = "GRAPH_LISTS_PROTECTED_IN_ENGINE_PYTHON"
        else:
            data["graphsDiscovery"] = "known-names-only"

    # An "empty success" is worse than an error: callers cannot tell a blueprint
    # with no structure from one we failed to introspect. Parent class and
    # generated class now come from Asset Registry tags; if even those are
    # missing, report what the API actually did instead of a hollow payload.
    if (
        not data.get("parentClass")
        and not data.get("generatedClass")
        and not data.get("graphs")
    ):
        raise RpcError(
            "UNSUPPORTED",
            "Blueprint structure introspection returned nothing for %s: neither the "
            "Asset Registry tags nor the editor Python API exposed any structure"
            % blueprint_path,
            {
                "blueprintPath": blueprint_path,
                "diagnostics": _structure_diagnostics(blueprint),
                "observedErrors": structure_errors,
                "hint": "This is an engine Python API limitation, not a missing asset. "
                        "Compile action and asset search still work.",
            },
        )

    if "interfaces" in include:
        data["interfaces"] = _interfaces(blueprint)

    if "compileState" in include:
        data["compileState"] = _compile_state(blueprint)

    if include_nodes:
        target_graphs = selected_graphs or graph_pairs
        nodes = []
        read_error = None
        try:
            for graph, _kind in target_graphs:
                nodes.extend(_read_nodes(graph, node_limit))
        except Exception as exc:
            read_error = exc
            nodes = []
            warnings.append("NODE_INSPECTION_UNSTABLE: %s" % exc)
        data["nodes"] = nodes[:node_limit]
        data["nodeCount"] = len(data["nodes"])
        # Capability reflects ACTUAL reads, not "the call did not throw"
        # (feedback round 3 P1-4: AnimGraph returned nodes=[] yet the flag was
        # True).  True only when nodes were really read; otherwise False + a
        # reason code so an empty read is never mistaken for a success.
        if nodes:
            server.capabilities["blueprintNodeRead"] = True
        else:
            server.capabilities["blueprintNodeRead"] = False
            # An empty read is never a silent success: report the reason whether
            # the nodes property returned [] or raised (AnimGraph nodes are
            # protected in engine Python and raise on access).
            data["nodesUnavailable"] = "NODES_PROTECTED_IN_ENGINE_PYTHON"
            if read_error is None:
                warnings.append(
                    "NODES_PROTECTED_IN_ENGINE_PYTHON: no nodes were read for this "
                    "graph (engine Python does not expose them, e.g. AnimGraph, or "
                    "the graph is genuinely empty); nodeCount=0 is a real empty read."
                )

    saved = False
    if save:
        saved = _save_asset(blueprint_path)
        data["saved"] = saved
        if not saved:
            warnings.append("SAVE_FAILED: save_asset returned false")

    return HandlerResult(data, warnings)
