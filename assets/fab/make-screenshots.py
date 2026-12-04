"""Fab store screenshots — live capture through UEMCP itself.

Phase `live`  : drives a disposable UE project over the bridge RPC (scene build via
                ue_actor_edit, PIE + UMG via ue_pie_control / ue_umg_runtime, captures via
                ue_viewport_capture) and dumps every request/response as evidence.
Phase `cards` : renders the JSON/terminal evidence cards (1920x1080) with Pillow.

Run:  python assets/fab/make-screenshots.py live
      python assets/fab/make-screenshots.py cards
Requires: a running editor with the bridge (discovery ~/.uemcp/bridge.json), Pillow.
Never touches field/game projects — point the bridge at a disposable verify project.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "assets" / "fab" / "screenshots"
PAY = ROOT / "assets" / "fab" / "payloads"
OUT.mkdir(parents=True, exist_ok=True)
PAY.mkdir(parents=True, exist_ok=True)

D = json.load(open(pathlib.Path.home() / ".uemcp" / "bridge.json"))


def call(method, params=None, timeout=180):
    req = urllib.request.Request(
        D["url"] + "/rpc",
        data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode(),
        headers={"Content-Type": "application/json", "X-UEMCP-Token": D["token"]},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode("utf-8", "replace"))


def dump(name, payload):
    (PAY / name).write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def ok(res, label):
    if "error" in res:
        print("FAIL", label, json.dumps(res["error"], ensure_ascii=False)[:400])
        sys.exit(1)
    print("ok", label)
    return res["result"]["data"]


COLORS = {
    "M_Gray": (0.35, 0.37, 0.40, 1),
    "M_Red": (0.80, 0.10, 0.12, 1),
    "M_Green": (0.10, 0.65, 0.25, 1),
    "M_Blue": (0.10, 0.35, 0.85, 1),
    "M_Amber": (0.95, 0.65, 0.10, 1),
}
SHAPES = ["Cube", "Sphere", "Cone", "Cylinder", "Cube", "Sphere", "Cone", "Cylinder", "Cube"]


def live():
    # 1 ------------------------------------------------------------- level
    res = call("level.control", {"action": "open", "levelPath": "/Game/Maps/FabShowcase",
                                 "allowDiscardUnsaved": True, "confirm": True})
    if "error" in res:
        res = call("level.control", {"action": "new", "levelPath": "/Game/Maps/FabShowcase"})
    ok(res, "level FabShowcase")

    # 2 ------------------------------------------------------------- materials
    for name, rgba in COLORS.items():
        r = call("material.params", {"action": "create_instance",
                                     "materialPath": "/Engine/BasicShapes/BasicShapeMaterial",
                                     "instancePath": "/Game/Fab/" + name})
        if "error" in r and r["error"].get("data", {}).get("errorCode") not in ("CONFLICT", "ALREADY_EXISTS"):
            ok(r, "create " + name)
        r = call("material.params", {"action": "set", "instancePath": "/Game/Fab/" + name,
                                     "parameters": [{"name": "Color", "type": "vector", "value": {"r": rgba[0], "g": rgba[1], "b": rgba[2], "a": 1}},
                                                    {"name": "Roughness", "type": "scalar", "value": 0.35}]})
        ok(r, "set " + name)

    # 3 ------------------------------------------------------------- scene via actor.edit
    q = call("actor.query", {"limit": 200}).get("result", {}).get("data", {}).get("actors", [])
    old = [a["label"] for a in q if str(a.get("label", "")).startswith("Fab_")]
    if old:
        ok(call("actor.edit", {"operations": [{"op": "delete", "selector": {"kind": "label", "value": l},
                                              "confirm": True} for l in old]}), "cleanup %d old Fab actors" % len(old))
    ops = [
        {"op": "spawn", "class": "SkyLight", "label": "Fab_Sky"},
        {"op": "spawn", "class": "SkyAtmosphere", "label": "Fab_Atmo"},
        {"op": "spawn", "class": "DirectionalLight", "label": "Fab_Key",
         "rotation": {"pitch": -50, "yaw": 35, "roll": 0}},
        {"op": "spawn", "class": "StaticMeshActor", "label": "Fab_Floor",
         "assetPath": "/Engine/BasicShapes/Plane.Plane",
         "location": {"x": 0, "y": 0, "z": 0}, "scale": {"x": 400, "y": 400, "z": 1}},
        {"op": "spawn", "class": "SkeletalMeshActor", "label": "Fab_Skel",
         "assetPath": "/Engine/EngineMeshes/SkeletalCube.SkeletalCube",
         "location": {"x": 0, "y": -520, "z": 120}},
        {"op": "spawn", "class": "PlayerStart", "label": "Fab_PlayerStart",
         "location": {"x": 430, "y": -430, "z": 200},
         "rotation": {"pitch": -12, "yaw": 135, "roll": 0}},
    ]
    matops = [{"op": "set_properties", "selector": {"kind": "label", "value": "Fab_Floor"},
               "properties": {"materials": {"0": "/Game/Fab/M_Gray"}}},
              {"op": "set_properties", "selector": {"kind": "label", "value": "Fab_Skel"},
               "properties": {"materials": {"0": "/Game/Fab/M_Blue"}}}]
    keys = ["M_Red", "M_Green", "M_Blue", "M_Amber"]
    for i, shape in enumerate(SHAPES):
        x = (i % 3 - 1) * 260
        y = (i // 3 - 1) * 260
        z = 60 + (i % 4) * 45
        label = "Fab_%s_%d" % (shape, i)
        ops.append({"op": "spawn", "class": "StaticMeshActor", "label": label,
                    "assetPath": "/Engine/BasicShapes/%s.%s" % (shape, shape),
                    "location": {"x": x, "y": y, "z": z},
                    "scale": {"x": 1.1, "y": 1.1, "z": 1.1 + (i % 3) * 0.5}})
        matops.append({"op": "set_properties", "selector": {"kind": "label", "value": label},
                       "properties": {"materials": {"0": "/Game/Fab/" + keys[i % 4]}}})
    req = {"operations": ops}
    res = call("actor.edit", req)
    data = ok(res, "actor.edit scene (%d ops)" % len(ops))
    res2 = call("actor.edit", {"operations": matops})
    ok(res2, "actor.edit materials (%d ops)" % len(matops))
    dump("01-actor-edit.json", {"tool": "ue_actor_edit",
                                "request": {"batch1_spawn": req, "batch2_materials": {"operations": matops}},
                                "response": {"batch1": res["result"], "batch2": res2["result"]}})

    # 4 ------------------------------------------------------------- light tuning (component-level)
    code = (
        "import unreal\n"
        "n=0\n"
        "for a in unreal.EditorLevelLibrary.get_all_level_actors():\n"
        "    if a.get_actor_label()=='Fab_Skel':\n"
        "        c=a.get_components_by_class(unreal.SkeletalMeshComponent)[0]\n"
        "        ab=unreal.load_class(None,'/Engine/Tutorial/SubEditors/TutorialAssets/TutorialAnimationBlueprint.TutorialAnimationBlueprint_C')\n"
        "        c.set_anim_class(ab)\n"
        "    if a.get_actor_label()=='PlayerStart':\n"
        "        a.set_actor_location_and_rotation(unreal.Vector(430,-430,200), unreal.Rotator(-12,135,0), False, False)\n"
        "    for c in a.get_components_by_class(unreal.LightComponent):\n"
        "        if isinstance(c, unreal.SkyLightComponent):\n"
        "            c.set_editor_property('real_time_capture', True)\n"
        "            c.set_editor_property('intensity', 3.0)\n"
        "            c.recapture_sky()\n"
        "        elif isinstance(c, unreal.DirectionalLightComponent):\n"
        "            c.set_editor_property('intensity', 3.0)\n"
        "        n+=1\n"
        "print('tuned', n)\n"
    )
    ok(call("python.exec", {"code": code}), "light/skel/playerstart tuning")
    ok(call("level.control", {"action": "save_current"}), "level save before PIE")

    # 5 ------------------------------------------------------------- editor capture
    cam = {"mode": "explicit", "location": {"x": 520, "y": -520, "z": 330},
           "rotation": {"pitch": -22, "yaw": 135, "roll": 0}}
    saved = pathlib.Path(D["projectDir"]) / "Saved" / "UEMCP"
    saved.mkdir(parents=True, exist_ok=True)
    res = call("viewport.capture", {"target": "level_viewport", "width": 1920, "height": 1080,
                                    "camera": cam, "hideEditorUI": True, "returnMode": "file",
                                    "path": str(saved / "fab-02-editor.png")})
    cap = ok(res, "editor capture")
    shutil.copyfile(saved / "fab-02-editor.png", OUT / "02-editor-scene.png")
    dump("05-capture.json", {"tool": "ue_viewport_capture",
                             "request": {"target": "level_viewport", "width": 1920, "height": 1080,
                                         "camera": cam, "hideEditorUI": True},
                             "response": res["result"]})

    # 6 ------------------------------------------------------------- PIE + UMG
    ok(call("pie.control", {"action": "start"}), "pie start")
    ok(call("umg.runtime", {"action": "spawn",
                            "widgetClassPath": "/Game/Verify/WBP_Runtime.WBP_Runtime_C"}), "umg spawn")
    wl = call("umg.runtime", {"action": "list"}).get("result", {}).get("data", {}).get("widgets", [])
    wname = wl[0]["name"] if wl else None
    child = None
    if wname:
        tree = call("runtime.query", {"action": "widget_tree", "widgetName": wname})
        dump("03-widget-tree.json", tree.get("result", tree))

        def walk(nodes):
            for ch in nodes or []:
                if "TextBlock" in str(ch.get("class", "")):
                    return ch.get("name")
                got = walk(ch.get("children"))
                if got:
                    return got
            return None

        data = tree.get("result", {}).get("data", {})
        child = walk(data.get("widgets") or data.get("tree") or [])
    if wname and child:
        ok(call("umg.runtime", {"action": "set_text", "widgetName": wname, "childName": child,
                                "text": "UEMCP live HUD - refreshed in PIE via ue_umg_runtime"}),
           "umg set_text")
    else:
        print("note: no TextBlock child found; HUD keeps asset default text")
    ok(call("python.exec", {"code":
        "import unreal, uemcp\n"
        "w = uemcp.pie_world()\n"
        "unreal.SystemLibrary.execute_console_command(w, 'r.SetRes 1920x1080w')\n"
        "print('pie resolution set')\n"}), "pie resize 1920x1080")
    res = call("viewport.capture", {"target": "pie", "width": 1920, "height": 1080,
                                    "hideEditorUI": True, "returnMode": "file", "strictSize": True,
                                    "path": str(saved / "fab-03-pie.png")})
    ok(res, "pie capture")
    shutil.copyfile(saved / "fab-03-pie.png", OUT / "03-pie-umg.png")

    # 7 ------------------------------------------------------------- runtime animation
    ra = call("runtime.query", {"action": "actors", "classFilter": "SkeletalMeshActor"}).get("result", {}).get("data", {}).get("actors", [])
    skel = next((a for a in ra if "Skeletal" in str(a.get("class", "")) + str(a.get("className", "")) or str(a.get("label", "")).startswith("Fab_Skel")), None)
    anim = call("runtime.query", {"action": "animation", "actorName": skel["name"]}) if skel else \
        {"error": {"message": "no skeletal actor in PIE"}}
    dump("04-runtime-animation.json", {"actor": skel, "pieActors": ra, "response": anim.get("result", anim)})
    print("animation payload saved")

    ok(call("pie.control", {"action": "stop"}), "pie stop")
    ok(call("level.control", {"action": "save_current"}), "level save")

    # 8 ------------------------------------------------------------- gates + audit evidence
    st = call("editor.status", {})
    dump("06-status.json", st.get("result", st))
    audit = pathlib.Path(D["projectDir"]) / "Saved" / "UEMCP" / "rpc-requests.jsonl"
    if audit.is_file():
        lines = audit.read_text(encoding="utf-8", errors="replace").splitlines()[-6:]
        dump("06-audit.json", {"file": "Saved/UEMCP/rpc-requests.jsonl", "lastLines": [json.loads(l) for l in lines if l.strip()]})
    settings = pathlib.Path(D["projectDir"]) / "Saved" / "UEMCP" / "bridge-settings.json"
    if settings.is_file():
        dump("06-settings.json", json.loads(settings.read_text(encoding="utf-8")))
    print("LIVE DONE")


def mcp_tools_list():
    """Real tools/list from the *released* server package (npm i -g uemcp-server-0.2.0.tgz)."""
    p = subprocess.Popen(["cmd", "/c", "uemcp", "--transport", "stdio", "--policy", "full", "--allow-console", "--allow-exec"],
                         stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                         encoding="utf-8", errors="replace")
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                    "clientInfo": {"name": "fab-screenshot", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    out, _ = p.communicate("\n".join(json.dumps(m) for m in msgs) + "\n", timeout=60)
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("id") == 2:
            return d
    return {}


if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "live"
    if phase == "live":
        live()
    elif phase == "tools":
        dump("01-tools-list.json", mcp_tools_list())
        print("tools/list saved")
    else:
        raise SystemExit("phase must be live|tools (cards rendered by render-fab-cards.py)")