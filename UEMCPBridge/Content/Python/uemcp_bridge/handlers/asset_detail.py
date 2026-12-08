# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``asset.detail`` handler (Batch 3, P1-5).

Structured read-only metadata for any asset: identity (class/path/package),
disk size, readable properties (C++ ExportText, never invokes functions), and
optional dependency/referencer lists from the asset registry. Without the C++
module the identity + registry relations still return and properties carry a
reason code (never a silent empty success).
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_bool,
    get_str,
    get_unreal,
    load_asset,
    runtime_lib,
)
from .assets import (
    _registry,
    _check_registry_ready,
    _ensure_asset_search,
    _dependency_options,
    _collect_relations,
)


def handle(server, params):
    check_keys(
        params,
        {"assetPath", "includeProperties", "includeDependencies", "includeReferencers"},
    )
    path = get_str(params, "assetPath", required=True, max_length=512)
    include_properties = get_bool(params, "includeProperties", default=True)
    include_dependencies = get_bool(params, "includeDependencies", default=False)
    include_referencers = get_bool(params, "includeReferencers", default=False)

    asset = load_asset(path)
    if asset is None:
        raise RpcError("ASSET_NOT_FOUND", "Asset not found: %s" % path, {"assetPath": path})

    unreal = get_unreal()
    path_name = str(asset.get_path_name())
    package_name = path_name.rsplit(".", 1)[0] if "." in path_name else path_name
    cls = asset.get_class()
    data = {
        "assetPath": path,
        "objectPath": path_name,
        "packageName": package_name,
        "assetName": str(asset.get_name()),
        "class": str(cls.get_name()),
        "classPath": str(cls.get_path_name()),
    }
    unavailable = []
    warnings = []

    # Disk size from the registry tag (best-effort; 0 when unavailable).
    registry = _registry()
    _check_registry_ready(registry)
    _ensure_asset_search(registry)
    disk_size = 0
    try:
        ad = registry.get_asset_by_object_path(unreal.SoftObjectPath(path), True)
        disk_size = int(ad.get_tag_value("AssetFileSize") or 0)
    except Exception:
        disk_size = 0
    data["diskSize"] = disk_size

    if include_properties:
        lib = runtime_lib()
        if lib is not None and hasattr(lib, "get_asset_properties"):
            properties = []
            for row in lib.get_asset_properties(asset) or []:
                name, _, rest = str(row).partition(":")
                ptype, _, value = rest.partition(":")
                properties.append({"name": name, "type": ptype, "value": value})
            data["properties"] = properties
            data["propertyCount"] = len(properties)
        else:
            data["properties"] = []
            data["propertyCount"] = 0
            unavailable.append({"field": "properties", "reason": "CPP_MODULE_UNAVAILABLE"})

    if include_dependencies or include_referencers:
        options, option_warnings = _dependency_options({})
        warnings.extend(option_warnings)
        deps, refs = _collect_relations(
            registry, options, package_name,
            include_dependencies, include_referencers, warnings,
        )
        if include_dependencies:
            data["dependencies"] = deps
        if include_referencers:
            data["referencers"] = refs

    data["unavailable"] = unavailable
    for u in unavailable:
        warnings.append("ASSET_DETAIL_PARTIAL: %s (%s)" % (u["field"], u["reason"]))
    return HandlerResult(data, warnings)