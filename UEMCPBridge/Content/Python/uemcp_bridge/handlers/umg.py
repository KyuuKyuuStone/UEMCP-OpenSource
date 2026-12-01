"""``umg.control`` handler: UMG WidgetBlueprint asset lifecycle.

API surface probe-verified on UE 5.7.4 (2026-12-01, live editor):

* create: ``AssetTools.create_asset(name, path, WidgetBlueprint,
  WidgetBlueprintFactory)`` — returns None when the asset already exists;
* compile: ``BlueprintEditorLibrary.compile_blueprint(asset)``;
* save / delete: ``EditorAssetSubsystem.save_asset(path, False)`` /
  ``delete_asset(path)`` — both take the asset *path string*;
* list: AssetRegistry ``ARFilter(class_names=["WidgetBlueprint"])``.

Node-level widget-tree editing (add_widget / remove_widget / set_text /
list_widgets) is provided by the optional UEMCPRuntime C++ module, because UE
Python exposes neither the ``WidgetTree`` class nor ``widget_tree`` properties.
When the module is absent these actions return ``CAPABILITY_UNAVAILABLE``
(``umgTreeEdit``); asset-level operations remain pure Python.
"""

import re

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_int,
    get_str,
    get_unreal,
    runtime_lib,
)

READ_ACTIONS = {"list", "describe", "list_widgets"}
WRITE_ACTIONS = {"create", "delete", "compile", "save"}
TREE_ACTIONS = {"add_widget", "remove_widget", "set_text"}
ALL_ACTIONS = READ_ACTIONS | WRITE_ACTIONS | TREE_ACTIONS

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _subsystem():
    unreal = get_unreal()
    return unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)


def _load(asset_path):
    asset = _subsystem().load_asset(asset_path)
    if asset is None:
        raise RpcError(
            "NOT_FOUND",
            "WidgetBlueprint not found: %s" % asset_path,
            {"assetPath": asset_path},
        )
    return asset


def _asset_ref(asset_data):
    return {
        "path": "%s.%s" % (asset_data.package_name, asset_data.asset_name),
        "name": str(asset_data.asset_name),
        "packageName": str(asset_data.package_name),
    }


def _list(params):
    unreal = get_unreal()
    package_path = get_str(params, "packagePath", default="/Game", max_length=512)
    limit = get_int(params, "limit", default=50, minimum=1, maximum=200)
    offset = get_int(params, "offset", default=0, minimum=0, maximum=100000)
    registry = unreal.AssetRegistryHelpers.get_asset_registry()
    ar_filter = unreal.ARFilter(
        class_names=["WidgetBlueprint"],
        package_paths=[package_path],
        recursive_paths=True,
    )
    assets = sorted(
        registry.get_assets(ar_filter),
        key=lambda item: (str(item.package_name), str(item.asset_name)),
    )
    total = len(assets)
    window = assets[offset : offset + limit]
    return HandlerResult(
        {
            "action": "list",
            "total": total,
            "returned": len(window),
            "truncated": offset + len(window) < total,
            "widgets": [_asset_ref(item) for item in window],
        }
    )


def _describe(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    asset = _load(asset_path)
    generated = None
    try:
        generated_class = asset.generated_class
        if generated_class is not None:
            generated = str(generated_class.get_path_name())
    except Exception:
        generated = None
    return HandlerResult(
        {
            "action": "describe",
            "path": str(asset.get_path_name()),
            "name": str(asset.get_name()),
            "className": str(asset.get_class().get_name()),
            "packageName": str(asset.get_package().get_name()),
            "generatedClass": generated,
        }
    )


def _create(params):
    unreal = get_unreal()
    name = get_str(params, "name", required=True, min_length=1, max_length=64)
    if not _NAME_RE.match(name):
        raise RpcError(
            "INVALID_ARGUMENT",
            "name must be a valid asset identifier",
            {
                "issues": [
                    {
                        "path": "name",
                        "code": "invalid_format",
                        "message": "must match [A-Za-z_][A-Za-z0-9_]*",
                    }
                ],
                "origin": "caller",
            },
        )
    package_path = get_str(params, "packagePath", default="/Game", max_length=512)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    asset = tools.create_asset(
        name, package_path, unreal.WidgetBlueprint, unreal.WidgetBlueprintFactory()
    )
    if asset is None:
        raise RpcError(
            "CONFLICT",
            "WidgetBlueprint already exists: %s/%s" % (package_path, name),
            {"assetPath": "%s/%s" % (package_path, name)},
        )
    return HandlerResult(
        {
            "action": "create",
            "path": str(asset.get_path_name()),
            "name": name,
            "packageName": package_path,
        }
    )


def _delete(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    deleted = bool(_subsystem().delete_asset(asset_path))
    if not deleted:
        raise RpcError(
            "NOT_FOUND",
            "WidgetBlueprint not found: %s" % asset_path,
            {"assetPath": asset_path},
        )
    return HandlerResult({"action": "delete", "path": asset_path, "deleted": True})


def _compile(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    asset = _load(asset_path)
    unreal = get_unreal()
    unreal.BlueprintEditorLibrary.compile_blueprint(asset)
    return HandlerResult({"action": "compile", "path": asset_path, "compiled": True})


def _save(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    _load(asset_path)
    saved = bool(_subsystem().save_asset(asset_path, False))
    return HandlerResult({"action": "save", "path": asset_path, "saved": saved})


def _require_tree_lib():
    lib = runtime_lib()
    if lib is None:
        raise RpcError(
            "CAPABILITY_UNAVAILABLE",
            "UMG widget-tree editing needs the UEMCPRuntime C++ module; "
            "asset-level operations (create/compile/save/delete) are pure Python",
            {
                "capability": "umgTreeEdit",
                "suggestion": "Build the plugin's Source/UEMCPRuntime module.",
            },
        )
    return lib


def _list_widgets(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    _load(asset_path)
    lib = _require_tree_lib()
    entries = lib.list_widgets(asset_path)
    widgets = []
    for entry in entries:
        text = str(entry)
        name, _, class_name = text.partition(":")
        widgets.append({"name": name, "className": class_name})
    return HandlerResult(
        {"action": "list_widgets", "path": asset_path, "widgets": widgets}
    )


def _add_widget(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    class_name = get_str(params, "className", required=True, max_length=256)
    widget_name = get_str(params, "widgetName", required=True, max_length=64)
    parent_name = get_str(params, "parentName", default="", max_length=64)
    if not _NAME_RE.match(widget_name):
        raise RpcError(
            "INVALID_ARGUMENT",
            "widgetName must be a valid identifier",
            {"issues": [{"path": "widgetName", "code": "invalid_format", "message": widget_name}]},
        )
    _load(asset_path)
    lib = _require_tree_lib()
    ok = lib.add_widget(asset_path, class_name, widget_name, parent_name)
    if not ok:
        raise RpcError(
            "EXECUTION_ERROR",
            "add_widget failed (bad class, duplicate name, or missing parent)",
            {"assetPath": asset_path, "className": class_name, "widgetName": widget_name, "parentName": parent_name},
        )
    return HandlerResult(
        {"action": "add_widget", "path": asset_path, "widgetName": widget_name, "className": class_name, "parentName": parent_name}
    )


def _remove_widget(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    widget_name = get_str(params, "widgetName", required=True, max_length=64)
    _load(asset_path)
    lib = _require_tree_lib()
    ok = lib.remove_widget(asset_path, widget_name)
    if not ok:
        raise RpcError(
            "NOT_FOUND",
            "Widget not found in tree: %s" % widget_name,
            {"assetPath": asset_path, "widgetName": widget_name},
        )
    return HandlerResult({"action": "remove_widget", "path": asset_path, "widgetName": widget_name})


def _set_text(params):
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    widget_name = get_str(params, "widgetName", required=True, max_length=64)
    text = get_str(params, "text", required=True, max_length=4096)
    _load(asset_path)
    lib = _require_tree_lib()
    ok = lib.set_widget_text(asset_path, widget_name, text)
    if not ok:
        raise RpcError(
            "NOT_FOUND",
            "TextBlock not found in tree: %s" % widget_name,
            {"assetPath": asset_path, "widgetName": widget_name},
        )
    return HandlerResult({"action": "set_text", "path": asset_path, "widgetName": widget_name, "text": text})


def handle(server, params):
    check_keys(
        params,
        {"action", "assetPath", "name", "packagePath", "limit", "offset",
         "className", "widgetName", "parentName", "text"},
    )
    action = get_str(params, "action", required=True, max_length=32)
    if action not in ALL_ACTIONS:
        raise RpcError(
            "INVALID_ARGUMENT",
            "action must be one of %s" % ", ".join(sorted(ALL_ACTIONS)),
            {
                "issues": [
                    {
                        "path": "action",
                        "code": "invalid_enum_value",
                        "message": "must be one of %s" % ", ".join(sorted(ALL_ACTIONS)),
                    }
                ],
                "origin": "caller",
            },
        )
    # Tree-dependent actions need the optional C++ module; report the capability
    # boundary before parameter validation so callers learn the boundary even
    # from a minimal request (consistent with the asset-level contract).
    if action in TREE_ACTIONS or action == "list_widgets":
        if runtime_lib() is None:
            raise RpcError(
                "CAPABILITY_UNAVAILABLE",
                "UMG widget-tree editing needs the UEMCPRuntime C++ module; "
                "asset-level operations (create/compile/save/delete) are pure Python",
                {
                    "capability": "umgTreeEdit",
                    "action": action,
                    "suggestion": "Build the plugin's Source/UEMCPRuntime module.",
                },
            )
    if action == "list":
        return _list(params)
    if action == "describe":
        return _describe(params)
    if action == "create":
        return _create(params)
    if action == "delete":
        return _delete(params)
    if action == "compile":
        return _compile(params)
    if action == "save":
        return _save(params)
    if action == "list_widgets":
        return _list_widgets(params)
    if action == "add_widget":
        return _add_widget(params)
    if action == "remove_widget":
        return _remove_widget(params)
    return _set_text(params)