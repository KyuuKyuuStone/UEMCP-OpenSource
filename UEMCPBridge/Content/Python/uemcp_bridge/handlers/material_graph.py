# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``material.graph`` handler (0.2.0, Fighter2D feedback P1).

Read-only node/pin introspection plus a validated ``connect`` that reports an
unknown pin name instead of the engine's silent ``False`` (the "UVs" vs "UV"
sprite-sheet bug). Prefers the C++ ``UEMCPRuntime`` helpers; ``connect`` also
works without them (it just cannot pre-validate pin names).
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_enum,
    get_str,
    get_unreal,
    load_asset,
    runtime_lib,
)

ACTIONS = {"nodes", "pins", "connect"}


def _load_material(path):
    unreal = get_unreal()
    asset = load_asset(path)
    if asset is None:
        raise RpcError("MATERIAL_NOT_FOUND", "Material not found: %s" % path, {"path": path})
    if not isinstance(asset, unreal.Material):
        raise RpcError(
            "NOT_A_MATERIAL",
            "Asset is not a UMaterial: %s" % path,
            {"path": path},
        )
    return asset


def _expression_by_name(material, name):
    lib = runtime_lib()
    if lib is not None and hasattr(lib, "get_material_expression_by_name"):
        expr = lib.get_material_expression_by_name(material, name)
        if expr is not None:
            return expr
    raise RpcError(
        "NOT_FOUND",
        "Material expression not found: %s" % name,
        {"expressionName": name},
    )


def _pins(expr):
    lib = runtime_lib()
    if lib is None or not hasattr(lib, "get_expression_input_pins"):
        raise RpcError(
            "CAPABILITY_UNAVAILABLE",
            "Pin introspection requires the UEMCPRuntime C++ module",
            {"capability": "material.graph"},
        )
    inputs = [str(x) for x in (lib.get_expression_input_pins(expr) or [])]
    outputs = [str(x) for x in (lib.get_expression_output_pins(expr) or [])]
    return {"inputs": inputs, "outputs": outputs}


def handle(server, params):
    check_keys(
        params,
        {"action", "materialPath", "expressionName", "fromExpression",
         "outputName", "toExpression", "inputName"},
    )
    action = get_enum(params, "action", ACTIONS, required=True)
    material_path = get_str(params, "materialPath", max_length=512, required=True)
    material = _load_material(material_path)

    if action == "nodes":
        lib = runtime_lib()
        if lib is None or not hasattr(lib, "get_material_expressions"):
            raise RpcError(
                "CAPABILITY_UNAVAILABLE",
                "Node introspection requires the UEMCPRuntime C++ module",
                {"capability": "material.graph"},
            )
        nodes = []
        for row in lib.get_material_expressions(material) or []:
            parts = str(row).split(":", 2)
            nodes.append(
                {
                    "index": int(parts[0]) if parts[0].isdigit() else len(nodes),
                    "class": parts[1] if len(parts) > 1 else "",
                    "name": parts[2] if len(parts) > 2 else str(row),
                }
            )
        return HandlerResult({"materialPath": material_path, "count": len(nodes), "nodes": nodes})

    if action == "pins":
        name = get_str(params, "expressionName", max_length=256, required=True)
        expr = _expression_by_name(material, name)
        pins = _pins(expr)
        return HandlerResult(
            {"materialPath": material_path, "expressionName": name,
             "inputs": pins["inputs"], "outputs": pins["outputs"]}
        )

    if action == "connect":
        if not server.settings.allow_write:
            raise RpcError(
                "PERMISSION_DENIED",
                "Connecting expressions is a write (allowWrite=false)",
                {"gate": "bridge.allowWrite"},
            )
        from_name = get_str(params, "fromExpression", max_length=256, required=True)
        to_name = get_str(params, "toExpression", max_length=256, required=True)
        output_name = get_str(params, "outputName", default="", max_length=128) or ""
        input_name = get_str(params, "inputName", default="", max_length=128) or ""
        from_expr = _expression_by_name(material, from_name)
        to_expr = _expression_by_name(material, to_name)

        # Pre-validate pin names when introspection is available.
        lib = runtime_lib()
        if lib is not None and hasattr(lib, "get_expression_input_pins"):
            from_pins = _pins(from_expr)
            to_pins = _pins(to_expr)
            if output_name and from_pins["outputs"] and output_name not in from_pins["outputs"]:
                raise RpcError(
                    "INVALID_ARGUMENT",
                    "Unknown output pin '%s'" % output_name,
                    {"expressionName": from_name, "availableOutputs": from_pins["outputs"]},
                )
            if input_name and to_pins["inputs"] and input_name not in to_pins["inputs"]:
                raise RpcError(
                    "INVALID_ARGUMENT",
                    "Unknown input pin '%s' on %s; available inputs: %s"
                    % (input_name, to_name, to_pins["inputs"]),
                    {
                        "expressionName": to_name,
                        "availableInputs": to_pins["inputs"],
                        "hint": "Pin names are class-dependent: MaterialExpressionTextureSample "
                                "uses 'UVs'; TextureSampleParameter2D uses 'Coordinates'.",
                    },
                )

        unreal = get_unreal()
        ok = unreal.MaterialEditingLibrary.connect_material_expressions(
            from_expr, output_name, to_expr, input_name
        )
        if not ok:
            detail = {}
            try:
                detail["availableInputs"] = _pins(to_expr)["inputs"]
            except Exception:
                detail["hint"] = "Pin names are class-dependent (TextureSample='UVs', TextureSampleParameter2D='Coordinates')."
            raise RpcError(
                "EXECUTION_ERROR",
                "connect_material_expressions returned False (output='%s', input='%s')"
                % (output_name, input_name),
                detail,
            )
        unreal.MaterialEditingLibrary.recompile_material(material)
        return HandlerResult(
            {"materialPath": material_path, "connected": True,
             "fromExpression": from_name, "toExpression": to_name,
             "outputName": output_name, "inputName": input_name}
        )

    raise RpcError("INVALID_ARGUMENT", "Unsupported action: %s" % action, {})