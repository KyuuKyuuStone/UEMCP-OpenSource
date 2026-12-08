# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``project.check``: read-only pre-packaging readiness checks.

Surfaces the configuration / scene issues that otherwise only show up after a
cook+pack cycle (black scene from unbuilt static lighting, missing default map
or GameMode, engine assets referenced by code that are not in the cook dirs).
Pure Python; never mutates the project.
"""

import os
import re

from ..errors import RpcError
from . import HandlerResult, check_keys, get_unreal, is_pie_running

_MAX_FINDINGS = 200

# UE ini array operators: + append, . append-unique, - remove, ! clear.
_ARRAY_OPS = ("+", "-", ".", "!")


def _project_dir():
    return os.path.abspath(str(get_unreal().Paths.project_dir()))


def _parse_ini(path):
    """Ordered (section, key, value) records. UE array keys keep their operator
    prefix and their file order — both matter for +/. /- /! semantics."""
    records = []
    if not os.path.isfile(path):
        return records
    current = None
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for raw in handle:
            line = raw.strip()
            if not line or line.startswith(";") or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = line[1:-1].strip()
                continue
            if current is None:
                continue
            if "=" not in line:
                # operator-only lines (e.g. "!DirectoriesToAlwaysCook" clears)
                if line[0] in _ARRAY_OPS and len(line) > 1:
                    records.append((current, line, ""))
                continue
            key, _, value = line.partition("=")
            records.append((current, key.strip(), value.strip()))
    return records


def _read_ini(path):
    """Minimal UE .ini reader: {section: {key: value}} (last value wins).
    Scalar view only — array keys need _ini_array_values on _parse_ini records."""
    sections = {}
    for section, key, value in _parse_ini(path):
        sections.setdefault(section, {})[key] = value
    return sections


def _split_array_key(key):
    if key and key[0] in _ARRAY_OPS:
        return key[0], key[1:]
    return "", key


def _ini_array_values(records, section, base):
    """Apply UE array operators in file order and return the resulting list.
    + appends, . appends-unique, - removes matching values, ! clears, and a
    plain (operator-less) assignment replaces the array."""
    values = []
    for sec, key, value in records:
        if sec != section:
            continue
        op, name = _split_array_key(key)
        if name != base:
            continue
        if op == "!":
            values = []
        elif op == "-":
            values = [v for v in values if v != value]
        elif op == ".":
            if value not in values:
                values.append(value)
        elif op == "+":
            values.append(value)
        else:
            values = [value]
    return values


def _finding(severity, code, message, **extra):
    item = {"severity": severity, "code": code, "message": message}
    item.update(extra)
    return item


def handle(server, params):
    check_keys(params, {})
    if is_pie_running():
        raise RpcError(
            "EDITOR_UNSAFE_STATE",
            "project.check is not available while PIE is running",
            {"state": "pie"},
        )

    project_dir = _project_dir()
    config_dir = os.path.join(project_dir, "Config")
    engine_ini = _read_ini(os.path.join(config_dir, "DefaultEngine.ini"))
    game_ini = _read_ini(os.path.join(config_dir, "DefaultGame.ini"))
    findings = []

    # 1. Default map + GameMode.
    maps = engine_ini.get("/Script/EngineSettings.GameMapsSettings", {})
    default_map = maps.get("GameDefaultMap", "")
    if not default_map:
        findings.append(_finding(
            "error", "NO_DEFAULT_MAP",
            "GameDefaultMap is not set; a packaged build will not know which map to load.",
            config="Config/DefaultEngine.ini [/Script/EngineSettings.GameMapsSettings] GameDefaultMap"))
    game_mode = maps.get("GlobalDefaultGameMode", "")
    if not game_mode:
        findings.append(_finding(
            "warning", "NO_DEFAULT_GAMEMODE",
            "GlobalDefaultGameMode is not set; gameplay logic may not spawn in a packaged build.",
            config="Config/DefaultEngine.ini [/Script/EngineSettings.GameMapsSettings] GlobalDefaultGameMode"))

    # 2. Cook directories for engine assets referenced by code (LoadObject).
    # UE writes these as array entries (+DirectoriesToAlwaysCook=...), possibly
    # several lines; normalize the operators instead of matching raw key prefixes.
    engine_records = _parse_ini(os.path.join(config_dir, "DefaultEngine.ini"))
    cook_dirs = _ini_array_values(
        engine_records, "/Script/UnrealEd.CookerSettings", "DirectoriesToAlwaysCook")
    cook_blob = " ".join(cook_dirs)
    if "/Engine/BasicShapes" not in cook_blob:
        findings.append(_finding(
            "warning", "COOK_BASICSHAPES",
            "Code that LoadObject's /Engine/BasicShapes (Cube/Plane/BasicShapeMaterial) needs "
            "DirectoriesToAlwaysCook=(Path=\"/Engine/BasicShapes\") or those assets are stripped in a cook.",
            config="Config/DefaultEngine.ini [/Script/UnrealEd.CookerSettings]"))
    if "/Engine/EngineFonts" not in cook_blob:
        findings.append(_finding(
            "info", "COOK_FONTS",
            "Native UMG text that loads /Engine/EngineFonts/Roboto needs that dir cooked for packaged fonts.",
            config="Config/DefaultEngine.ini [/Script/UnrealEd.CookerSettings]"))

    # 3. Static-mobility lights in the current level (unbuilt lighting => black scene).
    static_lights = []
    try:
        unreal = get_unreal()
        subsystem = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        for actor in subsystem.get_all_level_actors():
            class_name = actor.get_class().get_name()
            if "Light" not in class_name:
                continue
            try:
                comp = actor.get_component_by_class(unreal.LightComponent)
                if comp is not None:
                    mobility = comp.get_editor_property("mobility")
                    if str(mobility) == "STATIC" or getattr(mobility, "value", None) == 0:
                        static_lights.append(str(actor.get_name()))
            except Exception:
                continue
    except Exception:
        pass
    if static_lights:
        findings.append(_finding(
            "warning", "STATIC_LIGHTS",
            "Static-mobility lights need built lighting; without it a packaged scene renders black. "
            "Use Movable lights for runtime-only scenes, or build lighting before packaging.",
            actors=static_lights[:50]))

    # 4. Python plugin runtime reminder (editor Python does not exist in a packaged game).
    findings.append(_finding(
        "info", "RUNTIME_LOGIC_CPP",
        "Editor Python (and this bridge) does not run in a packaged game. Runtime gameplay logic "
        "and native UMG must be C++/Blueprint; the bridge authors the scene, not the shipped logic."))

    errors = sum(1 for f in findings if f["severity"] == "error")
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    return HandlerResult(
        {
            "projectDir": project_dir,
            "ok": errors == 0,
            "errorCount": errors,
            "warningCount": warnings,
            "findings": findings[:_MAX_FINDINGS],
        }
    )