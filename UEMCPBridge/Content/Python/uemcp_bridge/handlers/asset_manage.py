# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``asset.manage`` handler (Batch 4, P1-7): asset create / import / manage.

Bounded, whitelist-driven asset pipeline so callers stop reaching for raw
``python.exec``:

* create  — AssetTools + a per-type factory (material / material_instance /
  niagara_system / sound_cue / data_asset / blueprint / widget_blueprint /
  curve_float). Blueprint-ish types are NOT auto-compiled (the UE 5.7
  heavy-scene compile crash, P0-3); the result carries ``compiled:false`` +
  ``CREATE_NOT_COMPILED`` so an empty success never looks like a ready asset.
* import  — AssetImportTask for FBX / PNG / JPG / WAV / OGG / TGA / BMP / EXR.
* rename / move / copy / delete / save — EditorAssetLibrary, with delete gated
  behind ``confirm=true`` (destructive).

All actions are writes (rpc ``WRITE_METHODS`` gates ``allowWrite``); reflection
stays off. Pure engine Python; no C++ dependency.
"""

import os
import re

from ..errors import RpcError
from . import (
    HandlerResult,
    asset_exists,
    check_keys,
    ensure_not_pie,
    get_bool,
    get_enum,
    get_str,
    get_unreal,
    load_asset,
)

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

ACTIONS = {"create", "import", "rename", "move", "copy", "delete", "save"}

# assetType -> (unreal class attr, factory attr, needs_parent_class)
_CREATE_TYPES = {
    "material": ("Material", "MaterialFactoryNew", False),
    "material_instance": ("MaterialInstanceConstant", "MaterialInstanceConstantFactoryNew", False),
    "niagara_system": ("NiagaraSystem", "NiagaraSystemFactoryNew", False),
    "sound_cue": ("SoundCue", "SoundCueFactoryNew", False),
    "curve_float": ("CurveFloat", "CurveFloatFactory", False),
    "data_asset": ("DataAsset", "DataAssetFactory", True),
    "blueprint": ("Blueprint", "BlueprintFactory", True),
    "widget_blueprint": ("WidgetBlueprint", "WidgetBlueprintFactory", False),
}

_IMPORT_EXTS = {".fbx", ".png", ".jpg", ".jpeg", ".wav", ".ogg", ".tga", ".bmp", ".exr", ".hdr"}

# Blueprint-ish creations are left uncompiled on purpose (P0-3).
_UNCOMPILED_TYPES = {"blueprint", "widget_blueprint", "data_asset"}


def _asset_library():
    unreal = get_unreal()
    lib = getattr(unreal, "EditorAssetLibrary", None)
    if lib is None:
        raise RpcError("CAPABILITY_UNAVAILABLE", "EditorAssetLibrary is not exposed",
                       {"capability": "asset.manage"})
    return lib


def _validate_name(name):
    if not _NAME_RE.match(name):
        raise RpcError("INVALID_ARGUMENT", "name must be a valid asset identifier",
                       {"issues": [{"path": "name", "code": "invalid_format",
                                    "message": "must match [A-Za-z_][A-Za-z0-9_]*"}]})


def _create(params):
    unreal = get_unreal()
    asset_type = get_enum(params, "assetType", set(_CREATE_TYPES), required=True)
    name = get_str(params, "name", required=True, min_length=1, max_length=64)
    _validate_name(name)
    package_path = get_str(params, "packagePath", default="/Game", max_length=512)
    if not package_path.startswith("/"):
        raise RpcError("INVALID_ARGUMENT", "packagePath must start with /",
                       {"issues": [{"path": "packagePath", "code": "invalid_value",
                                    "message": "must be a mount path like /Game/..."}]})
    class_attr, factory_attr, needs_parent = _CREATE_TYPES[asset_type]
    parent_class = getattr(unreal, class_attr, None)
    factory_class = getattr(unreal, factory_attr, None)
    if parent_class is None or factory_class is None:
        raise RpcError("CAPABILITY_UNAVAILABLE",
                       "Asset type %s is not creatable in this engine (missing %s/%s)"
                       % (asset_type, class_attr, factory_attr),
                       {"assetType": asset_type, "missing": factory_attr if factory_class is None else class_attr})
    factory = factory_class()
    if needs_parent:
        parent_name = get_str(params, "parentClass", default="", max_length=256)
        if asset_type == "blueprint":
            parent = getattr(unreal, parent_name, None) if parent_name else unreal.Actor
            if parent is None:
                raise RpcError("INVALID_ARGUMENT", "parentClass not found: %s" % parent_name,
                               {"parentClass": parent_name})
            factory.set_editor_property("parent_class", parent)
        elif asset_type == "data_asset":
            if not parent_name:
                raise RpcError("INVALID_ARGUMENT", "parentClass is required for data_asset",
                               {"issues": [{"path": "parentClass", "code": "required",
                                            "message": "is required"}]})
            parent = getattr(unreal, parent_name, None)
            if parent is None:
                raise RpcError("INVALID_ARGUMENT", "parentClass not found: %s" % parent_name,
                               {"parentClass": parent_name})
            factory.set_editor_property("parent_class", parent)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    # Pre-check existence: create_asset on an existing asset pops a modal
    # overwrite dialog in an interactive editor, blocking the game thread
    # (BRIDGE_TIMEOUT). Raise CONFLICT proactively instead.
    candidate = "%s/%s" % (package_path.rstrip("/"), name)
    if asset_exists(candidate):
        raise RpcError("CONFLICT", "Asset already exists: %s" % candidate,
                       {"assetPath": candidate})
    asset = tools.create_asset(name, package_path, parent_class, factory)
    if asset is None:
        raise RpcError("CONFLICT", "Asset already exists: %s/%s" % (package_path, name),
                       {"assetPath": "%s/%s" % (package_path, name)})
    path = str(asset.get_path_name())
    warnings = []
    compiled = asset_type not in _UNCOMPILED_TYPES
    if not compiled:
        warnings.append("CREATE_NOT_COMPILED: %s created but not compiled; run "
                        "blueprint/umg compile (in a clean scene) before runtime use "
                        "(P0-3 heavy-scene compile crash)." % asset_type)
    return HandlerResult({"action": "create", "assetType": asset_type, "path": path,
                          "name": name, "packageName": package_path, "compiled": compiled},
                         warnings)


def _import(params):
    unreal = get_unreal()
    file_path = get_str(params, "filePath", required=True, min_length=1, max_length=512)
    destination = get_str(params, "destinationPath", default="/Game", max_length=512)
    if not os.path.isfile(file_path):
        raise RpcError("NOT_FOUND", "Import source file not found: %s" % file_path,
                       {"filePath": file_path})
    ext = os.path.splitext(file_path)[1].lower()
    if ext not in _IMPORT_EXTS:
        raise RpcError("INVALID_ARGUMENT", "Unsupported import extension: %s" % ext,
                       {"filePath": file_path, "supported": sorted(_IMPORT_EXTS)})
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", file_path)
    task.set_editor_property("destination_path", destination)
    task.set_editor_property("automated", True)
    task.set_editor_property("save", True)
    task.set_editor_property("replace_existing", True)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    tools.import_asset_tasks([task])
    imported = task.get_editor_property("imported_object_paths") or []
    paths = [str(p) for p in imported]
    if not paths:
        raise RpcError("EXECUTION_ERROR",
                       "Import produced no asset (engine rejected the file or format)",
                       {"filePath": file_path, "reason": "imported_object_paths empty",
                        "hint": "Check the file is a valid %s; see editor log." % ext})
    return HandlerResult({"action": "import", "filePath": file_path,
                          "destinationPath": destination, "importedPaths": paths,
                          "count": len(paths)},
                         ["ASSET_IMPORTED: import_asset_tasks ran; verify the asset class/LODs as needed"])


def _rename(params):
    lib = _asset_library()
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    new_name = get_str(params, "newName", required=True, min_length=1, max_length=64)
    _validate_name(new_name)
    if not asset_exists(asset_path):
        raise RpcError("NOT_FOUND", "Asset not found: %s" % asset_path, {"assetPath": asset_path})
    package = asset_path.split(".")[0].rsplit("/", 1)[0]
    new_path = "%s/%s" % (package, new_name)
    ok = bool(lib.rename_asset(asset_path, new_path))
    if not ok:
        raise RpcError("EXECUTION_ERROR", "rename_asset returned false",
                       {"assetPath": asset_path, "newPath": new_path,
                        "reason": "rename_asset returned false"})
    return HandlerResult({"action": "rename", "path": asset_path, "newPath": new_path,
                          "renamed": True})


def _move(params):
    lib = _asset_library()
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    destination = get_str(params, "destinationPath", required=True, max_length=512)
    if not asset_exists(asset_path):
        raise RpcError("NOT_FOUND", "Asset not found: %s" % asset_path, {"assetPath": asset_path})
    name = asset_path.split(".")[0].rsplit("/", 1)[-1]
    new_path = "%s/%s" % (destination.rstrip("/"), name)
    ok = bool(lib.rename_asset(asset_path, new_path))
    if not ok:
        raise RpcError("EXECUTION_ERROR", "move (rename_asset) returned false",
                       {"assetPath": asset_path, "newPath": new_path,
                        "reason": "rename_asset returned false"})
    return HandlerResult({"action": "move", "path": asset_path, "newPath": new_path,
                          "moved": True})


def _copy(params):
    lib = _asset_library()
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    destination = get_str(params, "destinationPath", required=True, max_length=512)
    if not asset_exists(asset_path):
        raise RpcError("NOT_FOUND", "Asset not found: %s" % asset_path, {"assetPath": asset_path})
    name = asset_path.split(".")[0].rsplit("/", 1)[-1]
    new_path = "%s/%s" % (destination.rstrip("/"), name)
    dup = lib.duplicate_asset(asset_path, new_path)
    if dup is None:
        raise RpcError("EXECUTION_ERROR", "duplicate_asset returned None",
                       {"assetPath": asset_path, "newPath": new_path,
                        "reason": "duplicate_asset returned None"})
    return HandlerResult({"action": "copy", "path": asset_path,
                          "newPath": str(dup.get_path_name()), "copied": True})


def _delete(params):
    lib = _asset_library()
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    confirm = get_bool(params, "confirm", default=False)
    if not asset_exists(asset_path):
        raise RpcError("NOT_FOUND", "Asset not found: %s" % asset_path, {"assetPath": asset_path})
    if not confirm:
        raise RpcError("CONFIRMATION_REQUIRED",
                       "delete is destructive; confirm=true is required",
                       {"assetPath": asset_path, "gate": "asset.manage.delete.confirm"})
    ok = bool(lib.delete_asset(asset_path))
    if not ok:
        raise RpcError("EXECUTION_ERROR", "delete_asset returned false",
                       {"assetPath": asset_path, "reason": "delete_asset returned false"})
    return HandlerResult({"action": "delete", "path": asset_path, "deleted": True})


def _save(params):
    lib = _asset_library()
    asset_path = get_str(params, "assetPath", required=True, max_length=512)
    if not asset_exists(asset_path):
        raise RpcError("NOT_FOUND", "Asset not found: %s" % asset_path, {"assetPath": asset_path})
    ok = bool(lib.save_asset(asset_path, False))
    if not ok:
        raise RpcError("SAVE_FAILED", "save_asset returned false",
                       {"assetPath": asset_path, "reason": "save_asset returned false"})
    return HandlerResult({"action": "save", "path": asset_path, "saved": True})


def handle(server, params):
    check_keys(params, {"action", "assetType", "name", "packagePath", "parentClass",
                        "filePath", "destinationPath", "assetPath", "newName", "confirm"})
    action = get_enum(params, "action", ACTIONS, required=True)
    ensure_not_pie("asset.manage %s" % action)
    if action == "create":
        return _create(params)
    if action == "import":
        return _import(params)
    if action == "rename":
        return _rename(params)
    if action == "move":
        return _move(params)
    if action == "copy":
        return _copy(params)
    if action == "delete":
        return _delete(params)
    if action == "save":
        return _save(params)
    raise RpcError("INVALID_ARGUMENT", "Unsupported action: %s" % action, {})