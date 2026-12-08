# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""Batteries-included helpers exposed to ``python.exec`` scripts as ``uemcp``.

These wrap the UE 5.4 editor Python API to remove the silent-failure and
non-idempotent footguns recorded in the Fighter2D feedback (06 doc):

* ``load_or_create_asset`` — idempotent create (returns the existing object
  instead of ``None`` when the asset already exists, including in-memory).
* ``save_asset`` — accepts a path *or* a UObject and always calls the
  ``EditorAssetSubsystem`` instance (class-level calls raise TypeError on 5.4).
* ``delete_asset`` / ``purge`` — delete plus a best-effort GC purge so a
  subsequent create does not collide with a lingering in-memory object.
* ``material_expressions`` / ``expression_pins`` / ``connect`` — readable node
  graph and pin names, and a connect that raises on an unknown pin instead of
  returning a silent ``False`` (the "UVs" vs "UV" sprite-sheet bug).
* ``editor_world`` / ``pie_world`` (R4 P2-9) — world accessors that work during
  PIE (``get_editor_world()`` alone can return None there); read-only intent.

Everything degrades gracefully when the optional C++ ``UEMCPRuntime`` module
is not compiled in: graph/pin introspection then falls back to whatever the
engine's ``MaterialEditingLibrary`` exposes, and reports what it could not read.
"""


def _unreal():
    import unreal

    return unreal


def _runtime_lib():
    return getattr(_unreal(), "UEMCPRuntimeLibrary", None)


def _asset_subsystem():
    unreal = _unreal()
    return unreal.get_editor_subsystem(unreal.EditorAssetSubsystem)


def _object_path(package_path, asset_name):
    package_path = str(package_path).rstrip("/")
    return "%s/%s.%s" % (package_path, asset_name, asset_name)


def load_asset(path):
    """Load an asset by object/package path; return None when absent."""
    try:
        return _asset_subsystem().load_asset(str(path))
    except Exception:
        return None


def asset_exists(path):
    try:
        return bool(_asset_subsystem().does_asset_exist(str(path)))
    except Exception:
        return False


def editor_world():
    """The editor persistent world (may be None while PIE is running)."""
    try:
        unreal = _unreal()
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    except Exception:
        return None


def pie_world():
    """R4 P2-9: the live PIE world, or None when PIE is not running.

    Read-only convenience: during PIE ``get_editor_world()`` can return None,
    which made object-level PIE debugging awkward. This returns the play world
    via ``UnrealEditorSubsystem.get_game_world()`` (the same accessor the
    bridge's runtime handlers use). PIE objects are transient — do not author
    persistent content against this world; use runtime.query for structured
    reads and the editor-side tools for authoring.
    """
    try:
        unreal = _unreal()
        return unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_game_world()
    except Exception:
        return None


def load_or_create_asset(asset_name, package_path, asset_class, factory=None):
    """Idempotent asset creation.

    Returns the existing object when the asset is already present (on disk or
    in memory), otherwise creates it with ``AssetTools.create_asset``.  Never
    returns ``None`` for an already-existing asset (the 0.1.8 footgun).  Raises
    RuntimeError when creation genuinely fails.
    """
    unreal = _unreal()
    object_path = _object_path(package_path, asset_name)
    existing = load_asset(object_path)
    if existing is not None:
        return existing
    if asset_exists(object_path) or asset_exists("%s/%s" % (str(package_path).rstrip("/"), asset_name)):
        loaded = load_asset(object_path)
        if loaded is not None:
            return loaded
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    created = tools.create_asset(str(asset_name), str(package_path), asset_class, factory)
    if created is None:
        # Last resort: the object may exist in memory under the same path.
        created = load_asset(object_path)
    if created is None:
        raise RuntimeError(
            "create_asset returned None for %s (class=%s). The name may collide "
            "with a lingering in-memory object; call uemcp.purge(path) first."
            % (object_path, getattr(asset_class, "__name__", asset_class))
        )
    return created


def save_asset(path_or_object):
    """Save an asset. Accepts a string path or a UObject; returns bool.

    Always uses the EditorAssetSubsystem *instance* (class-level calls raise
    TypeError on UE 5.4).
    """
    unreal = _unreal()
    path = path_or_object
    if not isinstance(path_or_object, str):
        try:
            path = str(unreal.SystemLibrary.get_path_name(path_or_object))
        except Exception:
            path = str(path_or_object)
    try:
        return bool(_asset_subsystem().save_asset(str(path), False))
    except Exception:
        return False


def delete_asset(path):
    try:
        return bool(_asset_subsystem().delete_asset(str(path)))
    except Exception:
        return False


def purge(path):
    """Delete an asset and force a GC pass so the name can be recreated.

    Returns True when the asset is gone afterwards.  GC is best-effort: some
    engine builds expose no synchronous collect; the delete still applies.
    """
    delete_asset(path)
    unreal = _unreal()
    for owner_name in ("SystemLibrary", "GarbageCollectionLibrary"):
        owner = getattr(unreal, owner_name, None)
        fn = getattr(owner, "collect_garbage", None) if owner else None
        if callable(fn):
            try:
                fn()
            except Exception:
                pass
            break
    return not asset_exists(path)


# ---------------------------------------------------------------------------
# Material graph introspection + validated connect
# ---------------------------------------------------------------------------


def material_expressions(material):
    """Return the node graph as a list of dicts (best-effort, read-only).

    Prefers the C++ helper (reads the protected ``Expressions`` array); falls
    back to ``MaterialEditingLibrary.get_material_expressions`` when present.
    Each entry: ``{index, class, name}``.  ``name`` is the expression's object
    name, usable to locate it again via ``find_expression``.
    """
    unreal = _unreal()
    lib = _runtime_lib()
    if lib is not None and hasattr(lib, "get_material_expressions"):
        try:
            rows = lib.get_material_expressions(material)
            out = []
            for i, row in enumerate(rows or []):
                parts = str(row).split(":", 2)
                out.append(
                    {
                        "index": i,
                        "class": parts[1] if len(parts) > 1 else "",
                        "name": parts[2] if len(parts) > 2 else str(row),
                    }
                )
            return out
        except Exception:
            pass
    mel = unreal.MaterialEditingLibrary
    fn = getattr(mel, "get_material_expressions", None)
    if callable(fn):
        try:
            exprs = fn(material)
            if isinstance(exprs, tuple):
                exprs = exprs[0] if exprs else []
            return [
                {
                    "index": i,
                    "class": str(e.get_class().get_name()),
                    "name": str(e.get_name()),
                }
                for i, e in enumerate(exprs or [])
            ]
        except Exception:
            pass
    raise RuntimeError(
        "Material graph is not readable on this build (Material.Expressions is "
        "protected and MaterialEditingLibrary.get_material_expressions is "
        "absent). Compile the UEMCPRuntime C++ module for full introspection."
    )


def find_expression(material, name):
    """Locate a material expression by object name (or ``index:N``)."""
    for entry in material_expressions(material):
        if entry["name"] == name or ("index:%d" % entry["index"]) == name:
            # Re-resolve the live object through the C++ helper when available.
            lib = _runtime_lib()
            if lib is not None and hasattr(lib, "get_material_expression_by_name"):
                obj = lib.get_material_expression_by_name(material, entry["name"])
                if obj is not None:
                    return obj
    raise RuntimeError("Material expression not found: %s" % name)


def expression_pins(expression):
    """Return ``{inputs:[...], outputs:[...]}`` pin names for an expression.

    Uses the C++ helper (reads GetInputName/GetOutputName).  Note the common
    gotcha: a TextureSample's UV input pin is named ``"UVs"`` (not ``"UV"`` or
    ``"Coordinates"``).
    """
    lib = _runtime_lib()
    if lib is not None and hasattr(lib, "get_expression_input_pins"):
        try:
            inputs = [str(x) for x in (lib.get_expression_input_pins(expression) or [])]
            outputs = [str(x) for x in (lib.get_expression_output_pins(expression) or [])]
            return {"inputs": inputs, "outputs": outputs}
        except Exception:
            pass
    raise RuntimeError(
        "Expression pin names are not readable on this build. Compile the "
        "UEMCPRuntime C++ module. Known pin: TextureSample UV input = 'UVs'."
    )


def connect(from_expression, output_name, to_expression, input_name):
    """Connect two material expressions, raising on failure instead of False.

    Validates pin names against the readable graph when possible and returns
    True on success.  On a silent engine ``False`` it raises RuntimeError with
    the available pin names so a wrong name (e.g. ``"UV"`` vs ``"UVs"``) is
    immediately diagnosable.
    """
    unreal = _unreal()
    # Pre-validate pin names when introspection is available.
    try:
        from_pins = expression_pins(from_expression)
        to_pins = expression_pins(to_expression)
        if output_name and from_pins["outputs"] and output_name not in from_pins["outputs"]:
            raise RuntimeError(
                "Unknown output pin '%s' on %s. Available outputs: %s"
                % (output_name, from_expression.get_class().get_name(), from_pins["outputs"])
            )
        if input_name and to_pins["inputs"] and input_name not in to_pins["inputs"]:
            raise RuntimeError(
                "Unknown input pin '%s' on %s. Available inputs: %s"
                % (input_name, to_expression.get_class().get_name(), to_pins["inputs"])
            )
    except RuntimeError:
        raise
    except Exception:
        pass  # introspection unavailable; fall through to the engine call

    ok = unreal.MaterialEditingLibrary.connect_material_expressions(
        from_expression, output_name, to_expression, input_name
    )
    if not ok:
        detail = ""
        try:
            detail = " Available target inputs: %s" % expression_pins(to_expression)["inputs"]
        except Exception:
            detail = " (Pin names are class-dependent: TextureSample='UVs', TextureSampleParameter2D='Coordinates'.)"
        raise RuntimeError(
            "connect_material_expressions returned False for output='%s' input='%s'.%s"
            % (output_name, input_name, detail)
        )
    return True