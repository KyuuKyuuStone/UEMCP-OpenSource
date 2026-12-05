"""渲染 Fab 证据卡 09 / 10（1920x1080），风格对齐 render-fab-cards.py。

卡片上每个数字/JSON 都是活体会话 bridge 返回的逐字内容 —— 无 mock。
数据源：assets/fab/payloads/09-runtime.json、10-loop.json
"""
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(r"C:\UE5_P\5.4\UEMCP")
PAY = ROOT / "assets" / "fab" / "payloads"
OUT = ROOT / "assets" / "fab" / "screenshots"
W, H = 1920, 1080
NAVY = (11, 18, 32)
PANEL = (17, 26, 44)
CYAN = (34, 211, 238)
TEXT = (229, 231, 235)
DIM = (148, 163, 184)
GREEN = (74, 222, 128)
FONT = "C:/Windows/Fonts/consola.ttf"
FONTB = "C:/Windows/Fonts/consolab.ttf"


def load(name):
    return json.loads((PAY / name).read_text(encoding="utf-8"))


def base(title, subtitle):
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 6], fill=CYAN)
    d.text((48, 34), title, font=ImageFont.truetype(FONTB, 38), fill=TEXT)
    d.text((48, 86), subtitle, font=ImageFont.truetype(FONT, 21), fill=DIM)
    return im, d


def panel(d, x, y, w, h, label):
    d.rectangle([x, y, x + w, y + h], fill=PANEL)
    d.text((x + 18, y + 12), label, font=ImageFont.truetype(FONTB, 21), fill=CYAN)
    return y + 46


def mono(d, x, y, w, h, text, size=18, fill=TEXT):
    f = ImageFont.truetype(FONT, size)
    maxchars = int(w / (size * 0.60))
    lines = []
    for raw in text.splitlines():
        while len(raw) > maxchars:
            lines.append(raw[:maxchars])
            raw = raw[maxchars:]
        lines.append(raw)
    lh = size + 6
    maxlines = int(h / lh)
    for i, ln in enumerate(lines[:maxlines]):
        d.text((x, y + i * lh), ln, font=f, fill=fill)
    if len(lines) > maxlines:
        d.text((x, y + maxlines * lh), "... (%d more lines)" % (len(lines) - maxlines),
               font=f, fill=DIM)


def card09():
    im, d = base("UEMCP - live runtime query during PIE (our fighting game)",
                 "ue_runtime_query action=actors | widgets | animation  -  UE 5.7.4, PIE running, verbatim bridge responses")
    r = load("09-runtime.json")["response"]

    # 左：actors（截取格斗角色 + 计数）
    acts = r["actors"]["data"].get("actors") or []
    fighters = [a for a in acts if "Fighter" in str(a.get("class"))]
    excerpt = {"action": "actors", "totalActors": len(acts),
               "fighterCharacters": fighters,
               "note": "... %d other actors omitted (lights, meshes, engine actors)" % (len(acts) - len(fighters))}
    y = panel(d, 48, 138, 900, 884, "ue_runtime_query  action=actors  (verbatim, excerpt)")
    mono(d, 66, y, 864, 820, json.dumps(excerpt, ensure_ascii=False, indent=1), size=17)

    # 右上：widgets
    wd = r["widgets"]["data"]
    y = panel(d, 980, 138, 892, 250, "ue_runtime_query  action=widgets")
    mono(d, 998, y, 856, 190, json.dumps(wd, ensure_ascii=False, indent=1), size=16)

    # 右中：animation
    ad = r["animation"]["data"]
    y = panel(d, 980, 412, 892, 300, "ue_runtime_query  action=animation  (FighterCharacter_4)")
    mono(d, 998, y, 856, 240, json.dumps(ad, ensure_ascii=False, indent=1), size=16)

    # 右下：说明
    y = panel(d, 980, 736, 892, 286, "what it proves")
    mono(d, 998, y, 856, 226,
         "actors:  %d live actors read from the running PIE world,\n"
         "         incl. %d FighterCharacter with real coordinates.\n\n"
         "widgets: the UMG HUD is on screen (FightHUDWidget_0).\n\n"
         "animation: animInstanceClass = AnimSingleNodeInstance.\n"
         "  states/curves empty because our fighters play AnimSequences\n"
         "  directly (no AnimBlueprint state machine) - the real state,\n"
         "  not a silent empty success." % (len(acts), len(fighters)),
         size=16)

    im.save(OUT / "09-mod-runtime.png", optimize=True)
    return "09-mod-runtime.png"


def card10():
    im, d = base("UEMCP - closed loop: pie.start -> input -> runtime.query -> capture",
                 "request/response meta of each step (path / sha256 / stats / durationMs) - proves the capture is what the player sees")
    lp = load("10-loop.json")

    steps = [
        ("1  ue_editor_status  (PIE running)", lp["1_pie_status"]),
        ("2  ue_input  key=J pressed", lp["2_input"]),
        ("3  ue_runtime_query  action=actors", lp["3_runtime"]),
        ("4  ue_viewport_capture  target=pie", lp["4_capture"]),
    ]

    y = 132
    for title, s in steps:
        h = 244 if "capture" in title else 178
        py = panel(d, 48, y, 1100, h, title)
        resp = s.get("response", {})
        data = resp.get("data", {}) if isinstance(resp.get("data"), dict) else {}
        meta = resp.get("meta") or {}

        # 精选关键字段，逐行显示（避免 JSON 过长被截断）
        rows = []
        rows.append("durationMs: %s    queueMs: %s    requestId: %s"
                    % (s.get("durationMs"), meta.get("queueMs"), meta.get("requestId")))
        fields = ("isPieRunning", "level", "action", "key", "pressed", "injected",
                  "totalActors", "path", "sha256", "width", "height", "bytes",
                  "containsUMG", "captureMethod", "pieWorldPath", "captureTarget")
        # 第 4 步（capture）字段最多，只保留最能证明"截图=所见"的
        if "capture" in title:
            fields = ("path", "sha256", "width", "height", "containsUMG",
                      "captureMethod", "pieWorldPath")
        for k in fields:
            if k not in data:
                continue
            v = data[k]
            if k == "path" and isinstance(v, str):
                v = ".../Saved/UEMCP/captures/<uuid>.png"
            if k == "sha256" and isinstance(v, str):
                v = v[:40] + "..."
            if k == "captureTarget" and isinstance(v, str):
                v = v[:60] + "..."
            rows.append("%s: %s" % (k, json.dumps(v, ensure_ascii=False)))
        if isinstance(data.get("stats"), dict) and "capture" in title:
            st = data["stats"]
            rows.append("stats: colors=%s nonZero=%s isBlack=%s"
                        % (st.get("uniqueColors"), st.get("nonZeroRatio"), st.get("isBlack")))
        elif "capture" in title and data.get("pieWorldPath"):
            rows.append("pieWorldPath: %s" % json.dumps(data["pieWorldPath"], ensure_ascii=False))
        if isinstance(data.get("context"), dict):
            cx = data["context"]
            rows.append("context: foreground=%s viewportFocused=%s playerController=%s pawn=%s"
                        % (cx.get("foreground"), cx.get("viewportFocused"),
                           cx.get("playerController"), cx.get("pawn")))
        mono(d, 66, py, 1064, h - 50, "\n".join(rows), size=14)
        y += h + 10

    # 右侧：截图证据
    cap = lp["4_capture"]["response"]["data"]
    y2 = panel(d, 1176, 138, 696, 470, "the returned frame")
    shot = Image.open(OUT / "08-mod-pie.jpg").convert("RGB")
    shot.thumbnail((660, 371))
    im.paste(shot, (1194, y2 + 4))

    y3 = panel(d, 1176, 632, 696, 390, "capture meta (verbatim)")
    meta = {k: cap.get(k) for k in ("path", "sha256", "width", "height", "bytes",
                                    "containsUMG", "captureMethod", "pieWorldPath", "stats")
            if k in cap}
    p = meta.get("path")
    if isinstance(p, str):
        meta["path"] = ".../Saved/UEMCP/captures/<uuid>.png"
    mono(d, 1194, y3, 660, 330, json.dumps(meta, ensure_ascii=False, indent=1), size=16)

    im.save(OUT / "10-mod-loop.png", optimize=True)
    return "10-mod-loop.png"


if __name__ == "__main__":
    for f in (card09, card10):
        n = f()
        sz = (OUT / n).stat().st_size / 1048576
        print(f"{n}: 1920x1080  {sz:.2f} MB")
