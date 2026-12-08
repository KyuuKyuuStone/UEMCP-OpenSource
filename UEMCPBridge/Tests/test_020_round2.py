# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""0.2.0 round-2 fix self-check (no editor required).

Locks the D3RCFPS round-2 feedback fixes (UEMCP-0.2.0-修复验证与游戏交付.md):

* P1 material.params set: a setter that returns False but actually applied the
  value is verified by read-back and reported as a warning, not EXECUTION_ERROR;
  a genuine failure still raises (materials._apply_parameters / _value_matches);
* P1 actor.edit atomic: UE 5.7 transaction.cancel() does not undo spawns, so
  rollback explicitly destroys spawned actors (actors._destroy_spawned);
* P2 viewport.capture pie: native capture reports the real size (SIZE_MISMATCH),
  honest containsUMG per capture method, and pieWorldPath (viewport);
* P2 editor.status level: falls back to the PIE world when the editor world is
  None and flags isPieWorld (status._level_section);
* P0-2 level.control save_current: Niagara actors gate the save behind confirm
  and warn (levels._niagara_actors_in_world + save_current);
* P0 umg.control create: no auto-compile (heavy-scene crash); add_widget with an
  empty parentName refuses to overwrite an existing root (umg);
* P3 log.query: a whole-line pattern that matches level words hints at the
  structured ``levels`` filter (logs).

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import types
import tempfile
import shutil

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


def _fresh_unreal():
    mod = types.ModuleType("unreal")
    sys.modules["unreal"] = mod
    return mod


# ---------------------------------------------------------------------------
# 1. material read-back
# ---------------------------------------------------------------------------

def _test_material_readback(failures):
    unreal = _fresh_unreal()

    class MaterialInstanceConstant(object):
        pass

    class Name(object):
        def __init__(self, text):
            self.text = text

    class LinearColor(object):
        def __init__(self, r=0.0, g=0.0, b=0.0, a=0.0):
            self.r, self.g, self.b, self.a = r, g, b, a

    class _Mat(MaterialInstanceConstant):
        def __init__(self):
            self.values = {}
            self.setter_returns = True
            self.apply_works = True

    class MaterialEditingLibrary(object):
        @staticmethod
        def get_scalar_parameter_names(m):
            return (["Roughness"],)

        @staticmethod
        def get_vector_parameter_names(m):
            return (["Color"],)

        @staticmethod
        def get_texture_parameter_names(m):
            return ([],)

        @staticmethod
        def get_static_switch_parameter_names(m):
            return ([],)

        @staticmethod
        def get_material_instance_scalar_parameter_value(m, name):
            return m.values.get(name.text)

        @staticmethod
        def get_material_instance_vector_parameter_value(m, name):
            return m.values.get(name.text)

        @staticmethod
        def set_material_instance_scalar_parameter_value(m, name, value):
            if m.apply_works:
                m.values[name.text] = value
            return m.setter_returns

        @staticmethod
        def set_material_instance_vector_parameter_value(m, name, value):
            if m.apply_works:
                m.values[name.text] = value
            return m.setter_returns

        @staticmethod
        def update_material_instance(m):
            return None

    class SystemLibrary(object):
        @staticmethod
        def get_path_name(obj):
            return getattr(obj, "path", str(obj))

    unreal.MaterialInstanceConstant = MaterialInstanceConstant
    unreal.Name = Name
    unreal.LinearColor = LinearColor
    unreal.MaterialEditingLibrary = MaterialEditingLibrary
    unreal.SystemLibrary = SystemLibrary

    from uemcp_bridge.handlers import materials
    from uemcp_bridge.errors import RpcError

    # _value_matches unit checks
    if not materials._value_matches("scalar", 0.5, 0.5):
        failures.append("_value_matches scalar equal failed")
    if materials._value_matches("scalar", 0.5, 0.9):
        failures.append("_value_matches scalar diff should be False")
    if not materials._value_matches("staticSwitch", True, True):
        failures.append("_value_matches staticSwitch failed")
    if materials._value_matches("vector", LinearColor(1, 0, 0, 1), {"r": 0, "g": 0, "b": 0, "a": 1}):
        failures.append("_value_matches vector diff should be False")

    # setter returns False but value applied -> warning, not error
    mat = _Mat()
    mat.setter_returns = False
    mat.apply_works = True
    params = [{"name": "Color", "type": "vector", "value": LinearColor(0.65, 0.08, 0.06, 1.0)}]
    try:
        applied, warns = materials._apply_parameters(mat, params)
        if applied != ["Color"]:
            failures.append("read-back applied list wrong: %r" % applied)
        if not any("SET_RETURNED_FALSE_BUT_APPLIED" in w for w in warns):
            failures.append("read-back warning missing: %r" % warns)
        else:
            print("MATERIAL_READBACK_APPLIED ok warns=%d" % len(warns))
    except RpcError as exc:
        failures.append("read-back should not raise when applied: %s" % exc.code)

    # setter returns False and value NOT applied -> EXECUTION_ERROR
    mat2 = _Mat()
    mat2.setter_returns = False
    mat2.apply_works = False
    try:
        materials._apply_parameters(mat2, params)
        failures.append("genuine material failure did not raise")
    except RpcError as exc:
        if exc.code != "EXECUTION_ERROR":
            failures.append("genuine material failure wrong code: %s" % exc.code)
        else:
            print("MATERIAL_READBACK_FAIL ok")

    # setter returns True -> no warning
    mat3 = _Mat()
    mat3.setter_returns = True
    applied3, warns3 = materials._apply_parameters(mat3, params)
    if warns3:
        failures.append("true setter should not warn: %r" % warns3)
    else:
        print("MATERIAL_SET_TRUE ok")


# ---------------------------------------------------------------------------
# 2. atomic rollback destroys spawned actors
# ---------------------------------------------------------------------------

def _test_atomic_rollback(failures):
    _fresh_unreal()
    from uemcp_bridge.handlers import actors

    destroyed = []
    live = {"A": object(), "B": object()}

    def _fake_resolve(sel):
        path = sel["value"]
        key = path.rsplit(":", 1)[-1]
        if key not in live:
            raise RuntimeError("gone")
        return live[key]

    class _Sub(object):
        def destroy_actor(self, actor):
            for key, value in list(live.items()):
                if value is actor:
                    destroyed.append(key)
                    del live[key]
                    return True
            return False

    actors.resolve_actor = _fake_resolve
    actors.actor_subsystem = lambda: _Sub()

    results = [
        {"ok": True, "op": "spawn", "created": [{"objectPath": "/Game/L.L:A"}]},
        {"ok": True, "op": "spawn", "created": [{"objectPath": "/Game/L.L:B"}]},
        {"ok": False, "op": "spawn", "created": []},
    ]
    leftover = actors._destroy_spawned(results)
    if leftover != 0 or sorted(destroyed) != ["A", "B"] or live:
        failures.append("rollback did not destroy all spawns: leftover=%s destroyed=%r live=%r"
                        % (leftover, destroyed, list(live)))
    else:
        print("ATOMIC_ROLLBACK_DESTROY ok destroyed=%r" % destroyed)

    # a spawn that cannot be resolved counts as leftover (rolledBack=False)
    live2 = {"A": object()}
    destroyed2 = []

    def _resolve_missing(sel):
        raise RuntimeError("cannot resolve")

    class _SubFail(object):
        def destroy_actor(self, actor):
            return False

    actors.resolve_actor = _resolve_missing
    actors.actor_subsystem = lambda: _SubFail()
    leftover2 = actors._destroy_spawned(
        [{"ok": True, "op": "spawn", "created": [{"objectPath": "/Game/L.L:X"}]}]
    )
    if leftover2 != 1:
        failures.append("unresolvable spawn should count leftover=1, got %s" % leftover2)
    else:
        print("ATOMIC_ROLLBACK_LEFTOVER ok")


# ---------------------------------------------------------------------------
# 3. viewport native PIE capture: size / UMG / pieWorldPath
# ---------------------------------------------------------------------------

def _test_viewport_pie(failures):
    _fresh_unreal()
    from uemcp_bridge.handlers import viewport

    tmp = tempfile.mkdtemp(prefix="uemcp_r2_vp_")
    try:
        # minimal valid 1x1 PNG so _png_stats / hashing succeed
        png = os.path.join(tmp, "shot.png")
        import zlib
        import struct

        def _chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

        ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
        raw = b"\x00\xff\x00\x00"  # filter 0 + one RGB pixel
        with open(png, "wb") as fh:
            fh.write(b"\x89PNG\r\n\x1a\n")
            fh.write(_chunk(b"IHDR", ihdr))
            fh.write(_chunk(b"IDAT", zlib.compress(raw)))
            fh.write(_chunk(b"IEND", b""))

        class _World(object):
            def get_path_name(self):
                return "/Game/Maps/L_Dustfall.L_Dustfall"

        viewport.get_game_world = lambda: _World()

        # case A: composite gamelayer, actual size differs from requested
        class _LibA(object):
            def capture_pie_viewport(self, path):
                shutil.copyfile(png, path)
                return (True, 723, 720, "slate_gamelayer")

        viewport.runtime_lib = lambda: _LibA()
        res = viewport._capture_pie_native(
            os.path.join(tmp, "a.png"), 1280, 720, "png", "image", False, None, []
        )
        if res is None:
            failures.append("native capture A returned None")
        else:
            d = res.data
            if d.get("width") != 723 or d.get("height") != 720:
                failures.append("native size not actual: %r" % (d.get("width"), d.get("height")))
            if d.get("containsUMG") is not True:
                failures.append("gamelayer should containsUMG=True")
            if d.get("captureMethod") != "slate_gamelayer":
                failures.append("captureMethod wrong: %r" % d.get("captureMethod"))
            if d.get("pieWorldPath") != "/Game/Maps/L_Dustfall.L_Dustfall":
                failures.append("pieWorldPath missing: %r" % d.get("pieWorldPath"))
            if not any("SIZE_MISMATCH" in w for w in res.warnings):
                failures.append("SIZE_MISMATCH warning missing: %r" % res.warnings)
            else:
                print("VIEWPORT_PIE_SIZE ok 723x720 containsUMG=True")

        # case B: backbuffer path -> UMG not guaranteed
        class _LibB(object):
            def capture_pie_viewport(self, path):
                shutil.copyfile(png, path)
                return (True, 1280, 720, "readpixels")

        viewport.runtime_lib = lambda: _LibB()
        resB = viewport._capture_pie_native(
            os.path.join(tmp, "b.png"), 1280, 720, "png", "image", False, None, []
        )
        if resB is None:
            failures.append("native capture B returned None")
        else:
            if resB.data.get("containsUMG") is not False:
                failures.append("readpixels should containsUMG=False")
            if not any("UMG_NOT_GUARANTEED" in w for w in resB.warnings):
                failures.append("UMG_NOT_GUARANTEED warning missing")
            if any("SIZE_MISMATCH" in w for w in resB.warnings):
                failures.append("matching size should not warn SIZE_MISMATCH")
            else:
                print("VIEWPORT_PIE_UMG_HONEST ok")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------------
# 4. editor.status level PIE fallback
# ---------------------------------------------------------------------------

def _test_status_pie_level(failures):
    _fresh_unreal()
    from uemcp_bridge.handlers import status

    class _World(object):
        def get_path_name(self):
            return "/Game/Maps/L_Dustfall.L_Dustfall"

        def get_name(self):
            return "L_Dustfall"

        def get_outer(self):
            return types.SimpleNamespace(get_name=lambda: "L_Dustfall")

        def get_editor_property(self, key):
            return None

    status.get_editor_world = lambda: None
    status.get_game_world = lambda: _World()
    status._dirty_package_names = lambda: []

    section = status._level_section()
    if section.get("isPieWorld") is not True:
        failures.append("status level isPieWorld not True: %r" % section)
    elif section.get("name") != "L_Dustfall":
        failures.append("status level PIE name wrong: %r" % section)
    else:
        print("STATUS_PIE_LEVEL ok name=%s" % section["name"])

    # editor world present -> not a PIE world
    status.get_editor_world = lambda: _World()
    status.get_game_world = lambda: None
    section2 = status._level_section()
    if section2.get("isPieWorld") is not False:
        failures.append("editor world should isPieWorld=False: %r" % section2)
    else:
        print("STATUS_EDITOR_LEVEL ok")


# ---------------------------------------------------------------------------
# 5. level.control save_current Niagara gate
# ---------------------------------------------------------------------------

def _test_levels_niagara(failures):
    _fresh_unreal()
    from uemcp_bridge.handlers import levels
    from uemcp_bridge.errors import RpcError

    class _Actor(object):
        def __init__(self, name, cls):
            self._name, self._cls = name, cls

        def get_name(self):
            return self._name

        def get_class(self):
            return types.SimpleNamespace(get_name=lambda: self._cls)

    actors = [_Actor("Torch_1", "NiagaraActor"), _Actor("Floor", "StaticMeshActor")]
    saved = []

    class _ActorSub(object):
        def get_all_level_actors(self):
            return actors

    class _LevelSub(object):
        def save_current_level(self):
            saved.append(True)
            return True

    levels.actor_subsystem = lambda: _ActorSub()
    levels.level_subsystem = lambda: _LevelSub()
    levels.ensure_not_pie = lambda *a, **k: None
    levels.get_editor_world = lambda: None
    levels._package_entries = lambda: []

    class _Settings(object):
        allow_write = True

    class _Server(object):
        settings = _Settings()

    # no confirm -> gated
    try:
        levels.handle(_Server(), {"action": "save_current"})
        failures.append("Niagara save without confirm did not raise")
    except RpcError as exc:
        if exc.code != "CONFIRMATION_REQUIRED":
            failures.append("Niagara gate wrong code: %s" % exc.code)
        elif "Torch_1" not in (exc.details or {}).get("niagaraActors", []):
            failures.append("Niagara gate missing actor list: %r" % exc.details)
        elif saved:
            failures.append("Niagara gate should not save before confirm")
        else:
            print("LEVELS_NIAGARA_GATE ok")

    # confirm -> saves + warns
    res = levels.handle(_Server(), {"action": "save_current", "confirm": True})
    if not saved:
        failures.append("confirmed Niagara save did not save")
    elif not any("NIAGARA_SAVE_RISK" in w for w in res.warnings):
        failures.append("confirmed Niagara save missing warning: %r" % res.warnings)
    else:
        print("LEVELS_NIAGARA_CONFIRM ok")

    # no Niagara -> normal save, no gate
    actors[:] = [_Actor("Floor", "StaticMeshActor")]
    saved[:] = []
    res2 = levels.handle(_Server(), {"action": "save_current"})
    if not saved or res2.warnings:
        failures.append("clean save broken: saved=%r warns=%r" % (saved, res2.warnings))
    else:
        print("LEVELS_CLEAN_SAVE ok")


# ---------------------------------------------------------------------------
# 6. umg create no auto-compile + add_widget root guard
# ---------------------------------------------------------------------------

def _test_umg_round2(failures):
    unreal = _fresh_unreal()
    from uemcp_bridge.handlers import umg
    from uemcp_bridge.errors import RpcError

    compile_calls = []
    store = {}

    class _Asset(object):
        def __init__(self, path):
            self._path = path

        def get_path_name(self):
            return self._path

        def get_name(self):
            return self._path.rsplit(".", 1)[-1]

    class _Tools(object):
        def create_asset(self, name, package_path, cls, factory=None):
            path = "%s/%s.%s" % (package_path.rstrip("/"), name, name)
            if path in store:
                return None
            obj = _Asset(path)
            store[path] = obj
            return obj

    class AssetToolsHelpers(object):
        @staticmethod
        def get_asset_tools():
            return _Tools()

    class _AssetSub(object):
        def load_asset(self, path):
            return store.get(path)

        def save_asset(self, path, only_dirty=False):
            return True

        def delete_asset(self, path):
            return store.pop(path, None) is not None

    sub = _AssetSub()

    class EditorAssetSubsystem(object):
        pass

    class BlueprintEditorLibrary(object):
        @staticmethod
        def compile_blueprint(asset):
            compile_calls.append(asset.get_path_name())

    class WidgetBlueprint(object):
        pass

    class WidgetBlueprintFactory(object):
        pass

    unreal.AssetToolsHelpers = AssetToolsHelpers
    unreal.EditorAssetSubsystem = EditorAssetSubsystem
    unreal.BlueprintEditorLibrary = BlueprintEditorLibrary
    unreal.WidgetBlueprint = WidgetBlueprint
    unreal.WidgetBlueprintFactory = WidgetBlueprintFactory
    unreal.get_editor_subsystem = lambda cls: sub

    class _Settings(object):
        allow_write = True

    class _Server(object):
        settings = _Settings()

    # create -> compiled False, warning, and NO compile call
    res = umg.handle(_Server(), {"action": "create", "name": "WBP_R2", "packagePath": "/Game/UI"})
    if res.data.get("compiled") is not False:
        failures.append("create should report compiled=False: %r" % res.data)
    elif compile_calls:
        failures.append("create must not auto-compile: %r" % compile_calls)
    elif not any("CREATE_NOT_COMPILED" in w for w in res.warnings):
        failures.append("create missing CREATE_NOT_COMPILED warning: %r" % res.warnings)
    else:
        print("UMG_CREATE_NO_AUTOCOMPILE ok")

    # add_widget with empty parentName on a tree that already has a root
    asset_path = "/Game/UI/WBP_R2.WBP_R2"

    class _Lib(object):
        def get_widget_tree_state(self, path):
            return "ok"

        def list_widgets(self, path):
            return ["OverlayRoot:CanvasPanel"]

        def resolve_widget_class(self, name):
            return "/Script/UMG." + name

        def has_widget(self, path, name):
            return name == "OverlayRoot"

        def add_widget(self, path, cls, name, parent):
            return True

    umg.runtime_lib = lambda: _Lib()
    try:
        umg.handle(_Server(), {
            "action": "add_widget", "assetPath": asset_path,
            "className": "TextBlock", "widgetName": "NewText", "parentName": "",
        })
        failures.append("add_widget empty parent on existing root did not raise")
    except RpcError as exc:
        issues = (exc.details or {}).get("issues", [])
        if exc.code != "INVALID_ARGUMENT" or not any(i.get("code") == "root_exists" for i in issues):
            failures.append("root guard wrong error: %s %r" % (exc.code, exc.details))
        else:
            print("UMG_ROOT_GUARD ok")

    # add_widget with a valid parent succeeds
    res2 = umg.handle(_Server(), {
        "action": "add_widget", "assetPath": asset_path,
        "className": "TextBlock", "widgetName": "NewText", "parentName": "OverlayRoot",
    })
    if res2.data.get("widgetName") != "NewText":
        failures.append("add_widget with parent failed: %r" % res2.data)
    else:
        print("UMG_ADD_WITH_PARENT ok")


# ---------------------------------------------------------------------------
# 7. log.query level-word pattern hint
# ---------------------------------------------------------------------------

def _test_log_hint(failures):
    _fresh_unreal()
    from uemcp_bridge.handlers import logs

    tmp = tempfile.mkdtemp(prefix="uemcp_r2_log_")
    try:
        logs_dir = os.path.join(tmp, "Saved", "Logs")
        os.makedirs(logs_dir)
        log_path = os.path.join(logs_dir, os.path.basename(tmp) + ".log")
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write("[2026.12.03-13.00.00:000]LogWindows: GetLastError=126\n")
            fh.write("[2026.12.03-13.00.01:000]LogTemp: Error: real failure\n")
        logs._project_dir = lambda: tmp

        class _Server(object):
            pass

        res = logs.handle(_Server(), {"pattern": "Error|Warning"})
        if not any("PATTERN_MATCHES_LEVEL_WORDS" in w for w in res.warnings):
            failures.append("log pattern hint missing: %r" % res.warnings)
        else:
            print("LOG_PATTERN_HINT ok matched=%d" % res.data["matched"])

        # structured levels filter excludes the GetLastError Log line
        res2 = logs.handle(_Server(), {"levels": ["Error"]})
        texts = [ln["text"] for ln in res2.data["lines"]]
        if any("GetLastError" in t for t in texts):
            failures.append("levels filter let a Log line through: %r" % texts)
        elif not any("real failure" in t for t in texts):
            failures.append("levels filter dropped the real Error: %r" % texts)
        elif res2.warnings:
            failures.append("levels-only query should not hint: %r" % res2.warnings)
        else:
            print("LOG_LEVELS_FILTER ok lines=%d" % len(texts))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    failures = []
    _test_material_readback(failures)
    _test_atomic_rollback(failures)
    _test_viewport_pie(failures)
    _test_status_pie_level(failures)
    _test_levels_niagara(failures)
    _test_umg_round2(failures)
    _test_log_hint(failures)

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("FIXES_020_R2_RESULT FAIL")
        return 1
    print("FIXES_020_R2_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())