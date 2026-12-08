# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""Animation read subsystem self-check (Batch 2, P0-1 + runtime animation).

Locks the round-3 animation contract:
* animation.inspect reads Python-reachable fields and fills protected metadata
  from the C++ helper; without the helper it degrades with a reason code +
  warning (never a silent empty success).
* animation.blueprint reads AnimGraph nodes / state machines via C++; missing
  graph or module carries a reason; variables are reported protected.
* runtime.query action="animation" parses per-mesh anim state (montage /
  position / curves / state-machine states), requires actorName, gates on PIE.

Note: the C++ GetRuntimeAnimState state-machine read was live-caught crashing on
UE 5.7 (blind GetCurrentStateName index probing reinterprets non-state-machine
anim nodes). The fix enumerates only real FAnimNode_StateMachine properties;
that path is verified by Tools/verify_batch2_runtime.py on the real editor, not
by these offline stubs.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


# --- fake engine classes (isinstance targets) -------------------------------
class AnimSequence(object):
    def get_play_length(self):
        return 1.0

    def get_skeleton(self):
        return _Skel()

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "AnimSequence")


class Skeleton(object):
    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "Skeleton")


class BlendSpace(object):
    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "BlendSpace")


class AnimMontage(object):
    def get_play_length(self):
        return 2.0

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "AnimMontage")


class AnimBlueprint(object):
    def get_editor_property(self, key):
        if key == "target_skeleton":
            return _Skel()
        raise Exception("protected: %s" % key)

    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "AnimBlueprint")


class StaticMesh(object):
    def get_class(self):
        return types.SimpleNamespace(get_name=lambda: "StaticMesh")


class _Skel(object):
    pass


class _Graph(object):
    pass


class _Lib(object):
    """Canned C++ helper responses (string-encoded records)."""

    def get_anim_sequence_info(self, asset):
        return ["dataModel:ok", "numFrames:30", "frameRate:30.0",
                "boneTrackCount:5", "floatCurveCount:2", "notifyCount:1",
                "rootMotion:0", "playLength:1.0"]

    def get_anim_notifies(self, asset):
        return ["0.5:Footstep:AnimNotify_PlaySound"]

    def get_skeleton_bone_tree(self, asset):
        return ["0:root:-1", "1:spine:0", "2:head:1"]

    def get_blend_space_info(self, asset):
        return ["axis:0:Direction:-180:180", "axis:1:Speed:0:600",
                "sample:0,0:/Game/Anim/Idle.Idle"]

    def get_montage_info(self, asset):
        return ["section:Attack:0.0", "slot:DefaultSlot"]

    def get_anim_graph_nodes(self, graph):
        return ["0:AnimGraphNode_StateMachine:SM_0:Locomotion",
                "1:AnimGraphNode_SequencePlayer:Seq_0:Idle"]

    def get_anim_state_machines(self, graph):
        return ["Locomotion:Idle", "Locomotion:Run"]

    def get_runtime_anim_state(self, actor_name):
        if actor_name == "Missing":
            return []
        return ["animInstance:Mesh0:ABP_Hero_C",
                "montage:Mesh0:/Game/Anim/Attack.Attack",
                "montagePosition:Mesh0:0.5000",
                "montagePlayRate:Mesh0:1.0000",
                "montageSection:Mesh0:Attack",
                "curve:Mesh0:Speed:120.0000",
                "state:Mesh0:0:Run"]


def _install_unreal(with_lib=True):
    mod = types.ModuleType("unreal")
    mod.AnimSequence = AnimSequence
    mod.Skeleton = Skeleton
    mod.BlendSpace = BlendSpace
    mod.AnimMontage = AnimMontage
    mod.AnimBlueprint = AnimBlueprint
    mod.SystemLibrary = types.SimpleNamespace(get_path_name=lambda o: "/Game/Skel.Skel")
    mod.BlueprintEditorLibrary = types.SimpleNamespace(
        find_graph=lambda bp, name: _Graph() if name == "AnimGraph" else None)
    if with_lib:
        mod.UEMCPRuntimeLibrary = _Lib()
    sys.modules["unreal"] = mod
    return mod


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self):
        self.settings = _Settings()
        self.capabilities = {}


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import animation, runtime

    # --- inspect AnimSequence WITH C++ helper ---
    _install_unreal(True)
    seq = AnimSequence()
    animation.load_asset = lambda path: seq
    res = animation.handle_inspect(_Server(), {"assetPath": "/Game/Anim/Run.Run"})
    d = res.data
    if d.get("numFrames") != 30 or d.get("frameRate") != 30.0:
        failures.append("seq frames/rate wrong: %r" % d)
    elif d.get("notifyCount") != 1 or not d.get("notifies"):
        failures.append("seq notifies missing: %r" % d)
    elif d.get("unavailable"):
        failures.append("seq with lib should have no unavailable: %r" % d.get("unavailable"))
    else:
        print("INSPECT_SEQ_CPP ok frames=30 notifies=%d" % len(d["notifies"]))

    # --- inspect AnimSequence WITHOUT helper -> reason + warning, playLength kept ---
    _install_unreal(False)
    animation.load_asset = lambda path: AnimSequence()
    res = animation.handle_inspect(_Server(), {"assetPath": "/Game/Anim/Run.Run"})
    d = res.data
    if d.get("playLength") != 1.0:
        failures.append("seq python playLength lost: %r" % d)
    elif not any(u["reason"] == "CPP_MODULE_UNAVAILABLE" for u in d.get("unavailable", [])):
        failures.append("seq no-lib missing CPP_MODULE_UNAVAILABLE: %r" % d.get("unavailable"))
    elif not any("ANIM_METADATA_PARTIAL" in w for w in res.warnings):
        failures.append("seq no-lib missing warning: %r" % res.warnings)
    else:
        print("INSPECT_SEQ_DEGRADE ok playLength=1.0 reason+warning")

    # --- inspect Skeleton WITH helper ---
    _install_unreal(True)
    animation.load_asset = lambda path: Skeleton()
    res = animation.handle_inspect(_Server(), {"assetPath": "/Game/Skel.Skel"})
    if res.data.get("boneCount") != 3 or len(res.data.get("bones", [])) != 3:
        failures.append("skeleton bone tree wrong: %r" % res.data)
    else:
        print("INSPECT_SKELETON ok boneCount=3")

    # --- inspect unsupported class ---
    animation.load_asset = lambda path: StaticMesh()
    try:
        animation.handle_inspect(_Server(), {"assetPath": "/Game/Mesh.Mesh"})
        failures.append("unsupported class did not raise")
    except RpcError as exc:
        if exc.code != "UNSUPPORTED_ANIM_CLASS":
            failures.append("unsupported wrong code: %s" % exc.code)
        else:
            print("INSPECT_UNSUPPORTED ok UNSUPPORTED_ANIM_CLASS")

    # --- blueprint WITH graph + helper ---
    _install_unreal(True)
    animation.load_asset = lambda path: AnimBlueprint()
    res = animation.handle_blueprint(_Server(), {"blueprintPath": "/Game/ABP.ABP"})
    d = res.data
    if d.get("nodeCount") != 2 or len(d.get("animGraphNodes", [])) != 2:
        failures.append("blueprint nodes wrong: %r" % d)
    elif not d.get("stateMachines") or d["stateMachines"][0]["name"] != "Locomotion":
        failures.append("blueprint state machines wrong: %r" % d.get("stateMachines"))
    elif d.get("variablesUnavailable") != "NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON":
        failures.append("blueprint variables reason missing: %r" % d)
    else:
        print("BLUEPRINT_CPP ok nodes=2 machines=Locomotion variables-protected")

    # --- blueprint WITHOUT helper -> nodes/stateMachines reason ---
    _install_unreal(False)
    animation.load_asset = lambda path: AnimBlueprint()
    res = animation.handle_blueprint(_Server(), {"blueprintPath": "/Game/ABP.ABP"})
    reasons = {u["field"]: u["reason"] for u in res.data.get("unavailable", [])}
    if reasons.get("animGraphNodes") != "CPP_MODULE_UNAVAILABLE":
        failures.append("blueprint no-lib nodes reason wrong: %r" % reasons)
    elif reasons.get("stateMachines") != "CPP_MODULE_UNAVAILABLE":
        failures.append("blueprint no-lib machines reason wrong: %r" % reasons)
    else:
        print("BLUEPRINT_DEGRADE ok reasons present")

    # --- runtime animation action ---
    _install_unreal(True)
    runtime.is_pie_running = lambda: True
    runtime.runtime_lib = lambda: _Lib()
    res = runtime.handle(_Server(), {"action": "animation", "actorName": "Hero"})
    d = res.data
    if d.get("count") != 1:
        failures.append("runtime anim mesh count wrong: %r" % d)
    else:
        mesh = d["meshes"][0]
        if mesh.get("animInstanceClass") != "ABP_Hero_C":
            failures.append("runtime anim class wrong: %r" % mesh)
        elif mesh.get("montage", {}).get("position") != 0.5:
            failures.append("runtime montage position wrong: %r" % mesh.get("montage"))
        elif not mesh.get("states") or mesh["states"][0]["state"] != "Run":
            failures.append("runtime state wrong: %r" % mesh.get("states"))
        elif not mesh.get("curves") or mesh["curves"][0]["name"] != "Speed":
            failures.append("runtime curves wrong: %r" % mesh.get("curves"))
        else:
            print("RUNTIME_ANIM ok class+montage+state+curves")

    # runtime animation requires actorName
    try:
        runtime.handle(_Server(), {"action": "animation"})
        failures.append("runtime anim without actorName did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("runtime anim no-name wrong code: %s" % exc.code)
        else:
            print("RUNTIME_ANIM_NAME_REQUIRED ok")

    # runtime animation actor not found
    try:
        runtime.handle(_Server(), {"action": "animation", "actorName": "Missing"})
        failures.append("runtime anim missing actor did not raise")
    except RpcError as exc:
        if exc.code != "ACTOR_NOT_FOUND":
            failures.append("runtime anim missing wrong code: %s" % exc.code)
        else:
            print("RUNTIME_ANIM_NOT_FOUND ok")

    # runtime animation PIE gate
    runtime.is_pie_running = lambda: False
    try:
        runtime.handle(_Server(), {"action": "animation", "actorName": "Hero"})
        failures.append("runtime anim without PIE did not raise")
    except RpcError as exc:
        if exc.code != "PIE_NOT_RUNNING":
            failures.append("runtime anim no-PIE wrong code: %s" % exc.code)
        else:
            print("RUNTIME_ANIM_PIE_GATE ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("ANIMATION_RESULT FAIL")
        return 1
    print("ANIMATION_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())