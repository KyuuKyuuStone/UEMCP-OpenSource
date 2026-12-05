"""Fab 截图 07-10：用我们自己的格斗游戏工程（jieTuYongDe）拍真帧。

素材来源：委托方提供的 11 个素材包（ModularFantasyCastle / RPGHeroSquad /
Hack_And_Slash_FX / UI_Template / PathOfAdventure 等），由本仓库 C++ 运行时搭场景。

流程：
  07  编辑器视口全景（level_viewport + hideEditorUI）
  08  PIE 真帧含 UMG HUD（最重要）
  09  运行时查询证据卡（逐字 JSON）
  10  闭环证据卡（pie.start -> input -> runtime.query -> capture 的 meta）

所有 payload 落盘到 assets/fab/payloads/（无令牌）。
"""
import json
import pathlib
import shutil
import time

import fab_rpc as R
from PIL import Image

ROOT = pathlib.Path(r"C:\UE5_P\5.4\UEMCP")
OUT = ROOT / "assets" / "fab" / "screenshots"
PAY = ROOT / "assets" / "fab" / "payloads"
OUT.mkdir(parents=True, exist_ok=True)
PAY.mkdir(parents=True, exist_ok=True)

TARGET = (1920, 1080)
TOOL_LOG = []          # 工具调用清单（回报用）


def log_tool(name, ok, code=None, ms=None, note=""):
    TOOL_LOG.append({"tool": name, "ok": bool(ok), "reasonCode": code,
                     "durationMs": ms, "note": note})
    flag = "ok  " if ok else "FAIL"
    print(f"  {flag} {name}" + (f"  [{code}]" if code else "") + (f"  {ms}ms" if ms else "") + (f"  {note}" if note else ""))


def strip_b64(d):
    """去掉 base64Data（体积大且不是证据）。"""
    if isinstance(d, dict):
        return {k: v for k, v in d.items() if k != "base64Data"}
    return d


def fit_1920(src_path, dst_path, note=""):
    """缩放到 1920x1080。返回 (是否缩放, 原始尺寸, 说明)。"""
    im = Image.open(src_path).convert("RGB")
    orig = im.size
    if orig == TARGET:
        im.save(dst_path, optimize=True)
        return False, orig, "原生 1920x1080，无需缩放"
    # 等比缩放后居中裁切到 16:9，避免拉伸变形
    tw, th = TARGET
    scale = max(tw / orig[0], th / orig[1])
    nw, nh = round(orig[0] * scale), round(orig[1] * scale)
    im2 = im.resize((nw, nh), Image.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    im2 = im2.crop((left, top, left + tw, top + th))
    im2.save(dst_path, optimize=True)
    kind = "缩小" if scale < 1 else "放大"
    return True, orig, f"LANCZOS {kind} {orig[0]}x{orig[1]} -> 1920x1080（等比+居中裁切）{note}"


def clean_lights():
    """只保留一盏 DirectionalLight，消除 ForwardShadingPriority 橙字警告。"""
    code = """
import unreal
w = uemcp.pie_world()
log = []
for a in unreal.GameplayStatics.get_all_actors_of_class(w, unreal.Actor):
    for c in a.get_components_by_class(unreal.DirectionalLightComponent):
        nm = c.get_name()
        if nm == 'KeyLight':
            c.set_active(True); c.set_visibility(True, True); c.set_hidden_in_game(False, True)
            log.append('ON  ' + nm)
        else:
            c.set_active(False); c.set_visibility(False, True); c.set_hidden_in_game(True, True)
            log.append('OFF ' + nm)
"""
    ok, d, raw, ms = R.call("python.exec", {"code": code, "mode": "exec", "resultExpression": "log"})
    log_tool("python.exec(只保留单盏DirectionalLight)", ok, ms=ms,
             note=str(d.get("result")) if ok else "")
    return ok


# =====================================================================
# 07 编辑器视口全景
# =====================================================================
def shot07():
    print("\n=== 07-mod-editor.png ===")
    # 确保不在 PIE
    ok, d, raw, ms = R.call("pie.control", {"action": "stop"})
    log_tool("ue_pie_control(stop)", ok, ms=ms)
    time.sleep(2)

    ok, d, raw, ms = R.call("viewport.capture", {
        "target": "level_viewport", "hideEditorUI": True, "format": "png"})
    log_tool("ue_viewport_capture(level_viewport,hideEditorUI)", ok,
             code=(d or {}).get("data", {}).get("errorCode") if not ok else None, ms=ms)
    if not ok:
        return False
    data = strip_b64(d)
    R.dump("07-capture.json", {"request": {"tool": "ue_viewport_capture",
             "params": {"target": "level_viewport", "hideEditorUI": True, "format": "png"}},
             "response": {"data": data, "meta": raw.get("result", {}).get("meta")}})
    scaled, orig, note = fit_1920(data["path"], OUT / "07-mod-editor.png")
    print("  ->", note)
    TOOL_LOG[-1]["note"] = note
    TOOL_LOG[-1]["origSize"] = list(orig)
    TOOL_LOG[-1]["scaled"] = scaled
    return True


# =====================================================================
# 08 PIE 真帧 + UMG HUD（最重要）
# =====================================================================
def shot08():
    print("\n=== 08-mod-pie.png ===")
    ok, d, raw, ms = R.call("pie.control", {"action": "start"})
    log_tool("ue_pie_control(start)", ok, ms=ms)
    if not ok:
        return False
    R.dump("08-pie-start.json", {"request": {"tool": "ue_pie_control", "params": {"action": "start"}},
                                 "response": {"data": d, "meta": raw.get("result", {}).get("meta")}})
    time.sleep(8)   # 等场景生成 + 静态网格编译

    clean_lights()
    time.sleep(2)

    # 用 ue_umg_runtime 刷新 HUD 文本，体现运行时能力
    ok, d, raw, ms = R.call("umg.runtime", {"action": "list"})
    log_tool("ue_umg_runtime(list)", ok, ms=ms, note=f"widgets={len(d.get('widgets', [])) if ok else 0}")
    widgets = (d or {}).get("widgets") or []
    R.dump("08-umg-list.json", {"request": {"tool": "ue_umg_runtime", "params": {"action": "list"}},
                                "response": {"data": d, "meta": raw.get("result", {}).get("meta")}})

    if widgets:
        wname = widgets[0].get("name") or widgets[0].get("widgetName")
        for action, params in [
            ("set_text", {"action": "set_text", "widgetName": wname, "text": "SCORE 1200"}),
        ]:
            ok2, d2, raw2, ms2 = R.call("umg.runtime", params)
            log_tool(f"ue_umg_runtime({action})", ok2,
                     code=(d2 or {}).get("data", {}).get("errorCode") if not ok2 else None,
                     ms=ms2, note=f"widget={wname}")

    # 推进到战斗阶段（开场 1.8s 后进入 Fight，FIGHT! 横幅 1s 后消失）
    time.sleep(3)

    ok, d, raw, ms = R.call("viewport.capture", {"target": "pie", "format": "png"})
    log_tool("ue_viewport_capture(target=pie)", ok,
             code=(d or {}).get("data", {}).get("errorCode") if not ok else None, ms=ms)
    if not ok:
        return False
    data = strip_b64(d)
    R.dump("08-capture.json", {"request": {"tool": "ue_viewport_capture", "params": {"target": "pie", "format": "png"}},
             "response": {"data": data, "meta": raw.get("result", {}).get("meta")}})
    print("  containsUMG:", data.get("containsUMG"), "| method:", data.get("captureMethod"))
    scaled, orig, note = fit_1920(data["path"], OUT / "08-mod-pie.png")
    print("  ->", note)
    TOOL_LOG[-1]["note"] = note
    TOOL_LOG[-1]["origSize"] = list(orig)
    TOOL_LOG[-1]["scaled"] = scaled
    return True


# =====================================================================
# 09 运行时查询证据卡
# =====================================================================
def shot09():
    print("\n=== 09-mod-runtime.png ===")
    result = {}
    for action in ("actors", "widgets", "animation"):
        ok, d, raw, ms = R.call("runtime.query", {"action": action})
        log_tool(f"ue_runtime_query(action={action})", ok,
                 code=(d or {}).get("data", {}).get("errorCode") if not ok else None, ms=ms)
        if ok:
            result[action] = {"data": d, "meta": raw.get("result", {}).get("meta")}
            n = d.get("actors") or d.get("widgets") or d.get("components") or []
            print(f"    {action}: {len(n) if isinstance(n, list) else '?'} 条")
    R.dump("09-runtime.json", {"request": {"tool": "ue_runtime_query", "params": {"action": "actors|widgets|animation"}},
                               "response": result})
    return bool(result)


# =====================================================================
# 10 闭环证据卡
# =====================================================================
def shot10():
    print("\n=== 10-mod-loop.png ===")
    loop = {}
    # 1) 已在 PIE（08 启动的）
    ok, d, raw, ms = R.call("editor.status", {"sections": ["editor", "level"]})
    log_tool("ue_editor_status(确认PIE运行)", ok, ms=ms)
    loop["1_pie_status"] = {"request": {"tool": "ue_editor_status", "params": {"sections": ["editor", "level"]}},
                            "response": {"data": d, "meta": raw.get("result", {}).get("meta")}}

    # 2) 输入注入
    ok, d, raw, ms = R.call("input.inject", {"action": "key", "key": "J", "pressed": True})
    log_tool("ue_input(key=J)", ok, code=(d or {}).get("data", {}).get("errorCode") if not ok else None, ms=ms)
    loop["2_input"] = {"request": {"tool": "ue_input", "params": {"action": "key", "key": "J", "pressed": True}},
                       "response": {"data": d, "meta": raw.get("result", {}).get("meta")}}
    time.sleep(1)

    # 3) 运行时查询
    ok, d, raw, ms = R.call("runtime.query", {"action": "actors"})
    log_tool("ue_runtime_query(actors)", ok, ms=ms)
    loop["3_runtime"] = {"request": {"tool": "ue_runtime_query", "params": {"action": "actors"}},
                         "response": {"data": d, "meta": raw.get("result", {}).get("meta")}}

    # 4) 再截一帧
    ok, d, raw, ms = R.call("viewport.capture", {"target": "pie", "format": "png"})
    log_tool("ue_viewport_capture(输入后再截)", ok, ms=ms)
    if ok:
        data = strip_b64(d)
        loop["4_capture"] = {"request": {"tool": "ue_viewport_capture", "params": {"target": "pie", "format": "png"}},
                             "response": {"data": data, "meta": raw.get("result", {}).get("meta")}}
        print("  输入后截图:", data.get("width"), "x", data.get("height"), "| sha256:", str(data.get("sha256"))[:16])
    R.dump("10-loop.json", loop)
    return True


if __name__ == "__main__":
    print("bridge alive:", R.alive())
    d = R.discovery()
    print("工程:", d["projectDir"], "| 引擎:", d["ueVersion"])
    shot07()
    shot08()
    shot09()
    shot10()
    R.dump("tool-log.json", TOOL_LOG)
    print("\n=== 工具调用清单 ===")
    for t in TOOL_LOG:
        print(f"  {t['tool']:52s} ok={t['ok']} {t.get('reasonCode') or ''} {t.get('durationMs') or ''}ms {t.get('note') or ''}")
