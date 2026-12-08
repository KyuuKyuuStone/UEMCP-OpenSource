# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``project.settings`` handler (Batch 3, P1-8).

Read project configuration (default map / GameMode / input / collision / cook /
renderer) from the project ini files, and write a bounded whitelist of safe
scalar config keys. Pure Python ini editing — no generic UPROPERTY reflection,
so it cannot trigger the reflection crash path. ``set`` is a write action gated
by allowWrite; only whitelisted keys are writable (everything else is rejected
with the available key list). Read is read-only.
"""

import os
import re

from ..errors import RpcError
from . import HandlerResult, check_keys, get_enum, get_str, get_unreal, is_pie_running
from .project import _project_dir, _read_ini, _parse_ini, _split_array_key, _ini_array_values

ACTIONS = {"read", "set", "array_add", "array_remove"}

# Whitelisted writable scalar keys: dotted name -> (ini file, section, key).
# These are plain config strings (map paths / class paths), low risk. Anything
# outside this map is rejected — no arbitrary ini/UPROPERTY write.
_WRITABLE = {
    "GameMapsSettings.GameDefaultMap": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings", "GameDefaultMap"),
    "GameMapsSettings.GlobalDefaultGameMode": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings", "GlobalDefaultGameMode"),
    "GameMapsSettings.EditorStartupMap": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings", "EditorStartupMap"),
    "GameMapsSettings.GameInstanceClass": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings", "GameInstanceClass"),
    "GameMapsSettings.TransitionMap": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings", "TransitionMap"),
    "RendererSettings.DefaultScreenPercentage": ("DefaultEngine.ini", "/Script/Engine.RendererSettings", "r.ScreenPercentage"),
}

# R4 P1-8: whitelisted UE ARRAY keys (append/remove with normalized read-back).
# Value format is validated per key — no arbitrary array writes.
_ARRAY_WRITABLE = {
    "CookerSettings.DirectoriesToAlwaysCook": ("DefaultEngine.ini", "/Script/UnrealEd.CookerSettings", "DirectoriesToAlwaysCook"),
}
_ARRAY_VALUE_RE = {
    "CookerSettings.DirectoriesToAlwaysCook": re.compile(r'^\(Path="[^"]+"\)$'),
}

# Read groups surfaced by action=read (section -> ini file).
_READ_SECTIONS = {
    "GameMapsSettings": ("DefaultEngine.ini", "/Script/EngineSettings.GameMapsSettings"),
    "CookerSettings": ("DefaultEngine.ini", "/Script/UnrealEd.CookerSettings"),
    "RendererSettings": ("DefaultEngine.ini", "/Script/Engine.RendererSettings"),
    "InputSettings": ("DefaultInput.ini", "/Script/Engine.InputSettings"),
    "CollisionProfile": ("DefaultEngine.ini", "/Script/Engine.CollisionProfile"),
    "ProjectSettings": ("DefaultGame.ini", "/Script/EngineSettings.GeneralProjectSettings"),
}


def _write_ini_key(path, section, key, value):
    """Set section/key in an ini file, preserving all other lines. Creates the
    section/file when absent. Returns True when written."""
    lines = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    out = []
    in_section = False
    section_found = False
    key_written = False
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            # leaving the target section: append the key if it was missing
            if in_section and not key_written:
                out.append("%s=%s" % (key, value))
                key_written = True
            in_section = stripped[1:-1].strip() == section
            if in_section:
                section_found = True
            out.append(raw)
            continue
        if in_section and "=" in stripped and not stripped.startswith((";", "#")):
            k, _, _v = stripped.partition("=")
            if k.strip() == key:
                out.append("%s=%s" % (key, value))
                key_written = True
                continue
        out.append(raw)
    if in_section and not key_written:
        out.append("%s=%s" % (key, value))
        key_written = True
    if not section_found:
        if out and out[-1].strip():
            out.append("")
        out.append("[%s]" % section)
        out.append("%s=%s" % (key, value))
        key_written = True
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out) + "\n")
    return key_written


def _append_ini_array_line(path, section, key, value, op="+"):
    """Append '<op>key=value' to a section (creating section/file when absent)."""
    lines = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.read().splitlines()
    out = []
    in_section = False
    section_found = False
    appended = False
    entry = "%s%s=%s" % (op, key, value)
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_section and not appended:
                out.append(entry)
                appended = True
            in_section = stripped[1:-1].strip() == section
            if in_section:
                section_found = True
        out.append(raw)
    if in_section and not appended:
        out.append(entry)
        appended = True
    if not section_found:
        if out and out[-1].strip():
            out.append("")
        out.append("[%s]" % section)
        out.append(entry)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(out) + "\n")


def _remove_ini_array_lines(path, section, key, value):
    """Remove project-local '+key=value' / '.key=value' lines matching value.
    Returns the number of lines removed. Other lines are preserved."""
    if not os.path.isfile(path):
        return 0
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        lines = handle.read().splitlines()
    targets = {"+%s=%s" % (key, value), ".%s=%s" % (key, value)}
    out = []
    in_section = False
    removed = 0
    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            in_section = stripped[1:-1].strip() == section
            out.append(raw)
            continue
        if in_section and stripped in targets:
            removed += 1
            continue
        out.append(raw)
    if removed:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(out) + "\n")
    return removed


def handle(server, params):
    check_keys(params, {"action", "key", "value"})
    action = get_enum(params, "action", ACTIONS, required=True)
    if is_pie_running():
        raise RpcError("EDITOR_UNSAFE_STATE", "project.settings is not available while PIE is running",
                       {"state": "pie"})
    project_dir = _project_dir()
    config_dir = os.path.join(project_dir, "Config")

    if action == "read":
        groups = {}
        arrays = {}
        for name, (ini_file, section) in _READ_SECTIONS.items():
            path = os.path.join(config_dir, ini_file)
            records = _parse_ini(path)
            groups[name] = _read_ini(path).get(section, {})
            # R4 P1-2: normalized UE array values (+ / . / - / ! applied in file
            # order), surfaced separately because settings values are scalars.
            bases = []
            for sec, key, _value in records:
                if sec != section:
                    continue
                op, base = _split_array_key(key)
                if op and base not in bases:
                    bases.append(base)
            if bases:
                arrays[name] = {b: _ini_array_values(records, section, b) for b in bases}
        return HandlerResult({"projectDir": project_dir, "settings": groups,
                              "arrays": arrays,
                              "writableKeys": sorted(_WRITABLE),
                              "arrayWritableKeys": sorted(_ARRAY_WRITABLE)})

    # write actions: set / array_add / array_remove (rpc gate enforces allowWrite)
    if not server.settings.allow_write:
        raise RpcError("PERMISSION_DENIED", "project.settings write actions need allowWrite=true",
                       {"gate": "bridge.allowWrite"})
    key = get_str(params, "key", required=True, max_length=128)
    value = get_str(params, "value", required=True, max_length=512)

    if action in ("array_add", "array_remove"):
        if key not in _ARRAY_WRITABLE:
            raise RpcError(
                "INVALID_ARGUMENT",
                "array key is not writable: %s" % key,
                {"key": key, "arrayWritableKeys": sorted(_ARRAY_WRITABLE),
                 "hint": "Only whitelisted UE array keys support array_add/array_remove."},
            )
        pattern = _ARRAY_VALUE_RE.get(key)
        if pattern is not None and not pattern.match(value):
            raise RpcError(
                "INVALID_ARGUMENT",
                "value does not match the required entry format for %s: %r" % (key, value),
                {"key": key, "expectedFormat": pattern.pattern},
            )
        ini_file, section, ini_key = _ARRAY_WRITABLE[key]
        path = os.path.join(config_dir, ini_file)
        records = _parse_ini(path)
        current = _ini_array_values(records, section, ini_key)
        config_ref = "Config/%s [%s] %s" % (ini_file, section, ini_key)
        if action == "array_add":
            if value in current:
                return HandlerResult({"key": key, "value": value, "written": False,
                                      "alreadyPresent": True, "array": current,
                                      "config": config_ref})
            try:
                _append_ini_array_line(path, section, ini_key, value)
            except Exception as exc:
                raise RpcError("EXECUTION_ERROR", "Failed to append ini array entry: %s" % exc,
                               {"key": key, "reason": str(exc)})
            after = _ini_array_values(_parse_ini(path), section, ini_key)
            if value not in after:
                raise RpcError("EXECUTION_ERROR", "ini array append read-back mismatch",
                               {"key": key, "expected": value, "actual": after})
            return HandlerResult({"key": key, "value": value, "written": True,
                                  "array": after, "config": config_ref},
                                 ["PROJECT_SETTINGS_INI_WRITE: restart editor / recompile for some settings to take effect"])
        # array_remove
        if value not in current:
            return HandlerResult({"key": key, "value": value, "written": False,
                                  "alreadyAbsent": True, "array": current,
                                  "config": config_ref})
        try:
            removed = _remove_ini_array_lines(path, section, ini_key, value)
            if removed == 0:
                # entry inherited from base config: write a '-' tombstone (UE semantics)
                _append_ini_array_line(path, section, ini_key, value, op="-")
        except Exception as exc:
            raise RpcError("EXECUTION_ERROR", "Failed to remove ini array entry: %s" % exc,
                           {"key": key, "reason": str(exc)})
        after = _ini_array_values(_parse_ini(path), section, ini_key)
        if value in after:
            raise RpcError("EXECUTION_ERROR", "ini array remove read-back mismatch",
                           {"key": key, "expectedAbsent": value, "actual": after})
        return HandlerResult({"key": key, "value": value, "written": True,
                              "removed": True, "array": after, "config": config_ref},
                             ["PROJECT_SETTINGS_INI_WRITE: restart editor / recompile for some settings to take effect"])

    # action == set (scalar whitelist)
    if key not in _WRITABLE:
        raise RpcError(
            "INVALID_ARGUMENT",
            "key is not writable: %s" % key,
            {"key": key, "writableKeys": sorted(_WRITABLE),
             "hint": "Only whitelisted scalar config keys are writable; no arbitrary ini/UPROPERTY write."},
        )
    ini_file, section, ini_key = _WRITABLE[key]
    path = os.path.join(config_dir, ini_file)
    try:
        _write_ini_key(path, section, ini_key, value)
    except Exception as exc:
        raise RpcError("EXECUTION_ERROR", "Failed to write ini: %s" % exc,
                       {"key": key, "reason": str(exc)})
    # read back to verify
    written = _read_ini(path).get(section, {}).get(ini_key, "")
    if written != value:
        raise RpcError("EXECUTION_ERROR", "ini write read-back mismatch",
                       {"key": key, "expected": value, "actual": written})
    return HandlerResult({"key": key, "value": value, "written": True,
                          "config": "Config/%s [%s] %s" % (ini_file, section, ini_key)},
                         ["PROJECT_SETTINGS_INI_WRITE: restart editor / recompile for some settings to take effect"])