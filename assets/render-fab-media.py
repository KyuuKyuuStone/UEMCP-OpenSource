#!/usr/bin/env python3
"""Render Fab marketplace media from the approved owl identity (deterministic).

Outputs:
  fab/banner-1920x1080.png   16:9 listing banner
  fab/cover-1024.png         square cover

Identity: 01-blindbox owl on glowing glass cube (master in
../UEMCPBridge/Resources/Icon-Master-1328.png), navy #0B1220 + cyan #22D3EE.
Usage: python assets/render-fab-media.py
"""

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
import importlib.util

_spec = importlib.util.spec_from_file_location("rl", os.path.join(HERE, "render-logo.py"))
rl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rl)

OUT = os.path.join(HERE, "fab")


def banner():
    W, H = 1920, 1080
    img = Image.new("RGBA", (W, H), rl.NAVY)
    d = ImageDraw.Draw(img)
    badge = rl.rounded_badge(Image.open(rl.MASTER).convert("RGBA"), 720)
    img.paste(badge, (120, 180), badge)
    rl.wordmark(d, "UEMCP", 1330, 220, 150, rl.PAPER)
    d.rectangle([1000, 420, 1660, 428], fill=rl.ACCENT)
    f44 = rl.font(46)
    d.text((1000, 470), "MCP bridge for the Unreal Editor", font=f44, fill=rl.PAPER)
    f30 = rl.font(32)
    d.text((1000, 540), "Let any AI client build and verify your scene", font=f30, fill=rl.SLATE)
    chips = ["29 tools", "UE 5.4 / 5.7", "PIE verification loop", "MIT · free"]
    x = 1000
    f28 = rl.font(26)
    for text in chips:
        w = d.textlength(text, font=f28) + 32
        d.rounded_rectangle([x, 640, x + w, 700], radius=30, outline=rl.ACCENT, width=3)
        d.text((x + 16, 655), text, font=f28, fill=rl.PAPER)
        x += w + 18
    d.text((1000, 760), "scene · assets · materials · blueprints · UMG · input · capture", font=rl.font(26), fill=rl.SLATE)
    return img.convert("RGB")


def cover():
    S = 1024
    img = Image.new("RGBA", (S, S), rl.NAVY)
    d = ImageDraw.Draw(img)
    badge = rl.rounded_badge(Image.open(rl.MASTER).convert("RGBA"), 680)
    img.paste(badge, ((S - 680) // 2, 90), badge)
    rl.wordmark(d, "UEMCP", S / 2, 800, 120, rl.PAPER)
    f30 = rl.font(30)
    tag = "MCP bridge for the Unreal Editor"
    w = d.textlength(tag, font=f30)
    d.text(((S - w) / 2, 940), tag, font=f30, fill=rl.SLATE)
    return img.convert("RGB")


def main():
    os.makedirs(OUT, exist_ok=True)
    banner().save(os.path.join(OUT, "banner-1920x1080.png"))
    cover().save(os.path.join(OUT, "cover-1024.png"))
    print("FAB_MEDIA ok: fab/banner-1920x1080.png, fab/cover-1024.png")


if __name__ == "__main__":
    main()