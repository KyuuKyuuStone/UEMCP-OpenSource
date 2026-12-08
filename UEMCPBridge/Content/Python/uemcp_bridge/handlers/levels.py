# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``level.control`` handler (architecture doc section 5.4)."""

import datetime
import os
import shutil

from ..errors import RpcError
from . import (
    HandlerResult,
    actor_subsystem,
    asset_exists,
    check_keys,
    ensure_not_pie,
    get_bool,
    get_editor_world,
    get_enum,
    get_str,
    get_unreal,
    is_pie_running,
    level_subsystem,
)

READ_ACTIONS = {"get_current", "list_dirty"}
WRITE_ACTIONS = {"open", "save_current", "save_all", "new", "snapshot", "restore"}
ALL_ACTIONS = READ_ACTIONS | WRITE_ACTIONS


def _dirty_packages():
    unreal = get_unreal()
    try:
        packages = unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages()
        return list(packages or [])
    except Exception:
        return []


def _package_entries():
    entries = []
    for package in _dirty_packages():
        path = ""
        name = ""
        is_map = False
        try:
            name = str(package.get_name())
            path = str(package.get_path_name())
        except Exception:
            name = str(package)
            path = name
        try:
            is_map = bool(package.get_editor_property("is_map"))
        except Exception:
            # UPackage has no "is_map" editor property (map-ness is the
            # PKG_ContainsMap package flag), so the probe above always raises.
            # Every package from get_dirty_map_packages() is a map by
            # definition, so report the truth instead of a silent False.
            is_map = True
        entries.append({"path": path, "name": name, "isMap": is_map})
    return entries


def _current_info(previous_path=None, saved=None):
    world = get_editor_world()
    path = ""
    name = ""
    is_dirty = False
    is_partitioned = False
    if world is not None:
        try:
            path = str(world.get_path_name())
            name = str(world.get_name())
        except Exception:
            pass
        try:
            is_partitioned = bool(world.get_editor_property("world_partition"))
        except Exception:
            is_partitioned = False
        package_name = ""
        try:
            package_name = str(world.get_outer().get_name())
        except Exception:
            pass
        dirty_names = []
        for entry in _package_entries():
            dirty_names.append(entry["name"])
        is_dirty = package_name in dirty_names if package_name else False

    data = {
        "path": path,
        "name": name,
        "isDirty": is_dirty,
        "isPartitioned": is_partitioned,
    }
    if previous_path is not None:
        data["previousPath"] = previous_path
    if saved is not None:
        data["saved"] = bool(saved)
    return data


def _level_asset_exists(path):
    if asset_exists(path):
        return True
    # Level asset paths sometimes omit the object name; Accept the object path.
    if "." not in path:
        return asset_exists(path + "." + path.rsplit("/", 1)[-1])
    return False


def _niagara_actors_in_world():
    """Names of Niagara actors currently in the editor world.

    Field feedback round 2 P0-2: spawning a NiagaraActor via ``python.exec``
    and then calling ``save_current_level`` crashes UE 5.7 (stack contains
    UnrealEd / LevelEditor / PythonScriptPlugin).  The crash is engine-side and
    the plugin cannot prevent it once the save runs, so the guardrail must fire
    BEFORE the save.  We detect Niagara actors by class name and gate the save
    behind ``confirm=true`` (see ``save_current``), pointing the caller at the
    safe path: spawn Niagara at runtime from C++ instead of persisting it.
    """
    names = []
    try:
        actors = actor_subsystem().get_all_level_actors()
    except Exception:
        return names
    for actor in actors or []:
        try:
            class_name = str(actor.get_class().get_name())
        except Exception:
            continue
        if "Niagara" in class_name:
            try:
                names.append(str(actor.get_name()))
            except Exception:
                names.append(class_name)
    return names


def _level_umap_path(level_path):
    """Map a /Game/... level object path to its on-disk .umap file."""
    unreal = get_unreal()
    content_dir = str(unreal.Paths.project_content_dir())
    rel = level_path.split(".", 1)[0]
    if rel.startswith("/Game/"):
        rel = rel[len("/Game/"):]
    elif rel.startswith("/"):
        rel = rel.lstrip("/")
    return os.path.join(content_dir, rel.replace("/", os.sep) + ".umap")


def _snapshot_dir():
    unreal = get_unreal()
    return os.path.join(str(unreal.Paths.project_saved_dir()), "UEMCP", "snapshots")


def handle(server, params):
    check_keys(
        params,
        {
            "action",
            "levelPath",
            "templatePath",
            "partitioned",
            "allowDiscardUnsaved",
            "confirm",
            "snapshotPath",
        },
    )
    action = get_enum(params, "action", ALL_ACTIONS, required=True)
    level_path = get_str(params, "levelPath", max_length=512)
    template_path = get_str(params, "templatePath", max_length=512)
    partitioned = get_bool(params, "partitioned", default=False)
    allow_discard = get_bool(params, "allowDiscardUnsaved", default=False)
    confirm = get_bool(params, "confirm", default=False)
    snapshot_path = get_str(params, "snapshotPath", max_length=512)

    if action == "get_current":
        return HandlerResult(_current_info())

    if action == "list_dirty":
        return HandlerResult({"packages": _package_entries()})

    if action in WRITE_ACTIONS:
        ensure_not_pie("level %s" % action)

    subsystem = level_subsystem()

    if action == "open":
        if not level_path:
            raise RpcError(
                "INVALID_ARGUMENT",
                "levelPath is required for action 'open'",
                {"issues": [{"path": "levelPath", "code": "required", "message": "is required"}]},
            )
        previous = _current_info()["path"]
        dirty = _package_entries()
        if dirty:
            if not allow_discard:
                raise RpcError(
                    "UNSAVED_CHANGES",
                    "%d dirty package(s); set allowDiscardUnsaved=true to discard"
                    % len(dirty),
                    {"dirtyPackages": [item["path"] or item["name"] for item in dirty]},
                )
            if not confirm:
                raise RpcError(
                    "CONFIRMATION_REQUIRED",
                    "Opening a level discards unsaved changes; confirm=true is required",
                    {"dirtyPackages": [item["path"] or item["name"] for item in dirty]},
                )
        if not _level_asset_exists(level_path):
            raise RpcError(
                "LEVEL_NOT_FOUND",
                "Level not found: %s" % level_path,
                {"levelPath": level_path},
            )
        try:
            opened = bool(subsystem.load_level(level_path))
        except Exception as exc:
            raise RpcError(
                "LEVEL_LOAD_FAILED",
                "Failed to load level %s: %s" % (level_path, exc),
                {"levelPath": level_path, "reason": str(exc)},
            )
        if not opened:
            raise RpcError(
                "LEVEL_LOAD_FAILED",
                "Failed to load level %s" % level_path,
                {"levelPath": level_path, "reason": "load_level returned false"},
            )
        return HandlerResult(_current_info(previous_path=previous))

    if action == "save_current":
        warnings = []
        niagara = _niagara_actors_in_world()
        if niagara and not confirm:
            raise RpcError(
                "CONFIRMATION_REQUIRED",
                "Level contains %d Niagara actor(s); saving can crash UE 5.7 "
                "(field feedback round 2 P0-2). Spawn Niagara at runtime from "
                "C++ instead of persisting it, or pass confirm=true to save "
                "anyway." % len(niagara),
                {
                    "niagaraActors": niagara[:20],
                    "niagaraCount": len(niagara),
                    "gate": "level.save_current.niagaraSaveRisk",
                },
            )
        if niagara:
            warnings.append(
                "NIAGARA_SAVE_RISK: %d Niagara actor(s) present; save proceeded "
                "because confirm=true. If the editor crashes, spawn Niagara at "
                "runtime from C++ instead of persisting it via the bridge."
                % len(niagara)
            )
        try:
            saved = bool(subsystem.save_current_level())
        except Exception as exc:
            raise RpcError(
                "SAVE_FAILED", "Failed to save current level: %s" % exc, {"reason": str(exc)}
            )
        if not saved:
            raise RpcError(
                "SAVE_FAILED",
                "save_current_level returned false",
                {"reason": "save_current_level returned false"},
            )
        return HandlerResult(_current_info(saved=True), warnings)

    if action == "save_all":
        if not confirm:
            raise RpcError(
                "CONFIRMATION_REQUIRED",
                "save_all overwrites every dirty package; confirm=true is required",
                {"dirtyPackages": [item["path"] or item["name"] for item in _package_entries()]},
            )
        warnings = []
        niagara = _niagara_actors_in_world()
        if niagara:
            warnings.append(
                "NIAGARA_SAVE_RISK: %d Niagara actor(s) present; save_all can "
                "crash UE 5.7 (field feedback round 2 P0-2). If the editor "
                "crashes, spawn Niagara at runtime from C++ instead of "
                "persisting it via the bridge." % len(niagara)
            )
        try:
            saved = bool(subsystem.save_all_dirty_levels())
        except Exception as exc:
            raise RpcError(
                "SAVE_FAILED", "Failed to save dirty levels: %s" % exc, {"reason": str(exc)}
            )
        if not saved:
            raise RpcError(
                "SAVE_FAILED",
                "save_all_dirty_levels returned false",
                {"reason": "save_all_dirty_levels returned false"},
            )
        return HandlerResult(_current_info(saved=True), warnings)

    if action == "new":
        if not level_path:
            raise RpcError(
                "INVALID_ARGUMENT",
                "levelPath is required for action 'new'",
                {"issues": [{"path": "levelPath", "code": "required", "message": "is required"}]},
            )
        previous = _current_info()["path"]
        try:
            if template_path:
                created = bool(subsystem.new_level_from_template(level_path, template_path))
            else:
                created = bool(subsystem.new_level(level_path, partitioned))
        except Exception as exc:
            raise RpcError(
                "LEVEL_LOAD_FAILED",
                "Failed to create level %s: %s" % (level_path, exc),
                {"levelPath": level_path, "reason": str(exc)},
            )
        if not created:
            raise RpcError(
                "LEVEL_LOAD_FAILED",
                "Failed to create level %s" % level_path,
                {"levelPath": level_path, "reason": "new_level returned false"},
            )
        return HandlerResult(_current_info(previous_path=previous))

    if action == "snapshot":
        # P2-13: persist a recoverable disk checkpoint of the current level
        # before risky bulk writes. Saves the level, then copies its .umap into
        # Saved/UEMCP/snapshots/. Restore copies it back and reloads.
        info = _current_info()
        cur_path = info.get("path") or ""
        if not cur_path:
            raise RpcError("EDITOR_UNSAFE_STATE", "No current level to snapshot", {})
        try:
            subsystem.save_current_level()
        except Exception as exc:
            raise RpcError("SAVE_FAILED", "Cannot save level before snapshot: %s" % exc,
                           {"levelPath": cur_path, "reason": str(exc)})
        src = _level_umap_path(cur_path)
        if not os.path.isfile(src):
            raise RpcError("SAVE_FAILED", "Level .umap not found on disk after save",
                           {"levelPath": cur_path, "expected": src})
        snap_dir = _snapshot_dir()
        os.makedirs(snap_dir, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.splitext(os.path.basename(src))[0]
        dest = os.path.join(snap_dir, "%s_%s.umap" % (base, stamp))
        try:
            shutil.copy2(src, dest)
        except Exception as exc:
            raise RpcError("SAVE_FAILED", "Cannot copy snapshot: %s" % exc, {"reason": str(exc)})
        return HandlerResult({"snapshotPath": os.path.abspath(dest), "levelPath": cur_path,
                              "saved": True, "bytes": os.path.getsize(dest)},
                             ["LEVEL_SNAPSHOT: recoverable checkpoint saved; restore via action=restore"])

    if action == "restore":
        if not snapshot_path:
            raise RpcError("INVALID_ARGUMENT", "snapshotPath is required for action 'restore'",
                           {"issues": [{"path": "snapshotPath", "code": "required", "message": "is required"}]})
        if not level_path:
            raise RpcError("INVALID_ARGUMENT", "levelPath (restore target) is required for action 'restore'",
                           {"issues": [{"path": "levelPath", "code": "required", "message": "is required"}]})
        if not os.path.isfile(snapshot_path):
            raise RpcError("LEVEL_NOT_FOUND", "Snapshot not found: %s" % snapshot_path,
                           {"snapshotPath": snapshot_path})
        dest = _level_umap_path(level_path)
        try:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(snapshot_path, dest)
        except Exception as exc:
            raise RpcError("LEVEL_LOAD_FAILED", "Cannot restore snapshot: %s" % exc,
                           {"snapshotPath": snapshot_path, "reason": str(exc)})
        try:
            opened = bool(subsystem.load_level(level_path))
        except Exception as exc:
            raise RpcError("LEVEL_LOAD_FAILED", "Restored file but reload failed: %s" % exc,
                           {"levelPath": level_path, "reason": str(exc)})
        if not opened:
            raise RpcError("LEVEL_LOAD_FAILED", "Restored file but load_level returned false",
                           {"levelPath": level_path})
        return HandlerResult(_current_info(), ["LEVEL_RESTORED: snapshot copied back and reloaded"])

    raise RpcError("INVALID_ARGUMENT", "Unsupported action: %s" % action, {})
