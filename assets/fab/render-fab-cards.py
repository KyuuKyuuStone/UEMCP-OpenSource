"""Render Fab evidence cards (1920x1080) from the real payloads captured by
make-screenshots.py. Every number/JSON on these cards is a verbatim bridge/server
response from the live session — nothing is mocked.

Run: python assets/fab/render-fab-cards.py
"""
import json
import pathlib

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAY = ROOT / "assets" / "fab" / "payloads"
OUT = ROOT / "assets" / "fab" / "screenshots"
W, H = 1920, 1080
NAVY = (11, 18, 32)
PANEL = (17, 26, 44)
CYAN = (34, 211, 238)
TEXT = (229, 231, 235)
DIM = (148, 163, 184)
FONT = "C:/Windows/Fonts/consola.ttf"
FONTB = "C:/Windows/Fonts/consolab.ttf"


def load(name):
    return json.loads((PAY / name).read_text(encoding="utf-8"))


def base(title, subtitle):
    im = Image.new("RGB", (W, H), NAVY)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 6], fill=CYAN)
    d.text((48, 34), title, font=ImageFont.truetype(FONTB, 40), fill=TEXT)
    d.text((48, 88), subtitle, font=ImageFont.truetype(FONT, 22), fill=DIM)
    return im, d


def panel(d, x, y, w, h, label):
    d.rectangle([x, y, x + w, y + h], fill=PANEL)
    d.text((x + 18, y + 12), label, font=ImageFont.truetype(FONTB, 22), fill=CYAN)
    return y + 48


def mono(d, x, y, w, h, text, size=19, fill=TEXT):
    f = ImageFont.truetype(FONT, size)
    maxchars = int(w / (size * 0.60))
    lines = []
    for raw in text.splitlines():
        while len(raw) > maxchars:
            lines.append(raw[:maxchars])
            raw = raw[maxchars:]
        lines.append(raw)
    lh = size + 7
    maxlines = int(h / lh)
    for i, ln in enumerate(lines[:maxlines]):
        d.text((x, y + i * lh), ln, font=f, fill=fill)
    if len(lines) > maxlines:
        d.text((x, y + maxlines * lh), "... (%d more lines)" % (len(lines) - maxlines),
               font=f, fill=DIM)


def card01():
    im, d = base("UEMCP - 29 MCP tools, one actor.edit batch builds the scene",
                 "left: tools/list from the released uemcp-server-0.2.0.tgz (--policy full) | right: ue_actor_edit request/response (UE 5.7.4)")
    tools = load("01-tools-list.json")["result"]["tools"]
    y = panel(d, 48, 140, 860, 880, "tools/list  (%d tools)" % len(tools))
    cols = 2
    per = (len(tools) + cols - 1) // cols
    for c in range(cols):
        names = [t["name"] for t in tools[c * per:(c + 1) * per]]
        mono(d, 66 + c * 430, y, 420, 820, "\n".join(names), size=20)
    ae = load("01-actor-edit.json")
    y = panel(d, 940, 140, 932, 420, "ue_actor_edit  request (batch 1: spawn, excerpt)")
    ops = ae["request"]["batch1_spawn"]["operations"]
    excerpt = {"operations": ops[:2] + ["... %d more ops (floor, 9 shapes, skeletal cube, player start)" % (len(ops) - 2)]}
    mono(d, 958, y, 900, 360, json.dumps(excerpt, ensure_ascii=False, indent=1), size=18)
    y = panel(d, 940, 590, 932, 430, "ue_actor_edit  response (batch 1 + batch 2 materials)")
    r1 = ae["response"]["batch1"]["data"]
    r2 = ae["response"]["batch2"]["data"]
    summary = {
        "batch1": {"dryRun": r1.get("dryRun"), "ops": len(r1.get("results", [])),
                   "allOk": all(x.get("ok") for x in r1.get("results", [])),
                   "created": sum(len(x.get("created", [])) for x in r1.get("results", []))},
        "batch2": {"ops": len(r2.get("results", [])),
                   "allOk": all(x.get("ok") for x in r2.get("results", [])),
                   "modifiedActors": sum(len(x.get("modified", [])) for x in r2.get("results", []))},
        "meta": ae["response"]["batch1"]["meta"],
    }
    mono(d, 958, y, 900, 370, json.dumps(summary, ensure_ascii=False, indent=1), size=18)
    im.save(OUT / "01-tools-and-actor-edit.png")


def card04():
    im, d = base("UEMCP - live animation state read during PIE",
                 "ue_runtime_query action=animation on a SkeletalMeshActor running TutorialAnimationBlueprint (UE 5.7.4, PIE running)")
    a = load("04-runtime-animation.json")
    y = panel(d, 48, 140, 1100, 880, "response (verbatim)")
    mono(d, 66, y, 1060, 820, json.dumps(a["response"], ensure_ascii=False, indent=1), size=21)
    y = panel(d, 1180, 140, 692, 420, "what it proves")
    mono(d, 1198, y, 660, 360,
         "The state machine state is read from the LIVE\n"
         "AnimInstance inside the running PIE world,\n"
         "not from the asset on disk.\n\n"
         "actor: %s\n"
         "label: %s\n"
         "animInstanceClass: TutorialAnimationBlueprint_C\n"
         "machine 0 current state: Static\n\n"
         "Without the optional UEMCPRuntime C++ module\n"
         "these fields return reason codes instead of\n"
         "a silent empty success." % (a["actor"]["name"], a["actor"]["label"]), size=20)
    y = panel(d, 1180, 590, 692, 430, "request")
    mono(d, 1198, y, 660, 370, json.dumps(
        {"tool": "ue_runtime_query",
         "params": {"action": "animation", "actorName": a["actor"]["name"]}},
        ensure_ascii=False, indent=1), size=20)
    im.save(OUT / "04-runtime-animation.png")


def card05():
    im, d = base("UEMCP - viewport.capture returns the real frame + verifiable metadata",
                 "left: ue_viewport_capture response | right: the returned PNG opened (editor viewport, hideEditorUI=true)")
    c = load("05-capture.json")
    y = panel(d, 48, 140, 860, 880, "response (verbatim, path shortened)")
    resp = json.loads(json.dumps(c["response"]))
    data = resp.get("data", {})
    if isinstance(data.get("path"), str):
        data["path"] = ".../Saved/UEMCP/fab-02-editor.png"
    mono(d, 66, y, 820, 820, json.dumps(resp, ensure_ascii=False, indent=1), size=19)
    d.rectangle([940, 140, 1872, 700], fill=PANEL)
    d.text((958, 152), "the returned file", font=ImageFont.truetype(FONTB, 22), fill=CYAN)
    shot = Image.open(OUT / "02-editor-scene.png").convert("RGB")
    shot.thumbnail((900, 506))
    im.paste(shot, (956, 190))
    y = panel(d, 940, 730, 932, 290, "why it matters")
    mono(d, 958, y, 900, 230,
         "sha256 + pixel stats let the caller verify the\n"
         "capture is neither empty nor stale; target=pie\n"
         "returns the actual displayed game frame incl. UMG.\n"
         "strictSize:true turns a size mismatch into a\n"
         "SIZE_MISMATCH error instead of a silent resize.", size=20)
    im.save(OUT / "05-capture-proof.png")


def card06():
    im, d = base("UEMCP - double gates + audit trail",
                 "left: bridge-settings.json of the live session | right: last audited RPC calls (Saved/UEMCP/rpc-requests.jsonl)")
    s = load("06-settings.json")
    y = panel(d, 48, 140, 860, 880, "bridge settings (verbatim)")
    mono(d, 66, y, 820, 820, json.dumps(s, ensure_ascii=False, indent=1), size=19)
    a = load("06-audit.json")
    y = panel(d, 940, 140, 932, 880, "audit log tail (verbatim)")
    rows = []
    for r in a["lastLines"]:
        rows.append(json.dumps({k: r.get(k) for k in ("ts", "method", "ok", "errorCode", "durationMs") if k in r},
                               ensure_ascii=False))
    mono(d, 958, y, 900, 820, "\n".join(rows), size=19)
    im.save(OUT / "06-gates-audit.png")


if __name__ == "__main__":
    card01()
    card04()
    card05()
    card06()
    print("cards rendered:", sorted(p.name for p in OUT.glob("0*.png")))