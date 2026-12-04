#!/usr/bin/env python3
"""Render UEMCP brand assets from the approved owl master (01-blindbox).

Identity (user-approved 2026-12-01): 3D soft-cute blind-box baby owl perched on
a glowing glass cube (UE), AI neural orb + light arc, navy background with
cyan/violet rim light. Master: ../UEMCPBridge/Resources/Icon-Master-1328.png.

Outputs (all reproducible, Pillow only):
  logo-128.png / logo-512.png  rounded owl badge, transparent outside
  logo.svg / logo-on-dark.svg  SVG containers embedding the light/dark lockup
                               (badge + UEMCP wordmark); raster art cannot be
                               vectorized honestly, so the SVG wraps PNG data
  logo-mark.svg                SVG container embedding the badge only
  social-preview.png           1280x640 GitHub social preview (navy + owl + tagline)

Usage: python assets/render-logo.py
"""

import base64
import io
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MASTER = os.path.join(HERE, "..", "UEMCPBridge", "Resources", "Icon-Master-1328.png")

INK = (11, 18, 32, 255)        # #0B1220
PAPER = (247, 249, 252, 255)   # #F7F9FC
ACCENT = (34, 211, 238, 255)   # #22D3EE
SLATE = (124, 140, 166, 255)   # #7C8CA6
NAVY = (11, 18, 32, 255)

FONT_CANDIDATES = [
    "C:/Windows/Fonts/arablack.ttf",   # Arial Black
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
]


def font(size):
    for path in FONT_CANDIDATES:
        if os.path.isfile(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def rounded_badge(master, size, radius_ratio=0.16):
    badge = master.resize((size, size), Image.LANCZOS).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=int(size * radius_ratio), fill=255)
    badge.putalpha(mask)
    return badge


def wordmark(draw, text, cx, y, size, color):
    f = font(size)
    # manual letter spacing for a chunky wordmark
    spacing = int(size * 0.06)
    widths = [draw.textlength(ch, font=f) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=f, fill=color)
        x += w + spacing
    return total


def lockup(badge_size, word_color, canvas=512):
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    badge = rounded_badge(Image.open(MASTER).convert("RGBA"), badge_size)
    bx = (canvas - badge_size) // 2
    img.paste(badge, (bx, 24), badge)
    d = ImageDraw.Draw(img)
    wordmark(d, "UEMCP", canvas / 2, badge_size + 40, int(canvas * 0.155), word_color)
    return img


def svg_wrap(png_bytes, viewBox="0 0 512 512"):
    b64 = base64.b64encode(png_bytes).decode("ascii")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'viewBox="%s" width="512" height="512">\n'
        '  <image width="512" height="512" xlink:href="data:image/png;base64,%s"/>\n'
        '</svg>\n' % (viewBox, b64)
    )


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def social_preview():
    W, H = 1280, 640
    img = Image.new("RGBA", (W, H), NAVY)
    d = ImageDraw.Draw(img)
    badge = rounded_badge(Image.open(MASTER).convert("RGBA"), 440)
    img.paste(badge, (90, 100), badge)
    wordmark(d, "UEMCP", 880, 150, 110, PAPER)
    d.rectangle([660, 300, 1100, 306], fill=ACCENT)
    f32 = font(34)
    d.text((660, 340), "Client-agnostic MCP bridge", font=f32, fill=PAPER)
    d.text((660, 386), "for the Unreal Editor", font=f32, fill=PAPER)
    f26 = font(24)
    d.text((660, 452), "UE 5.4 / 5.7  ·  29 tools  ·  verified on both engines", font=f26, fill=SLATE)
    d.text((660, 492), "scene · assets · materials · PIE · input · capture · UMG", font=f26, fill=SLATE)
    return img.convert("RGB")


def main():
    master = Image.open(MASTER).convert("RGBA")
    badge512 = rounded_badge(master, 512)
    badge128 = rounded_badge(master, 128)
    badge512.save(os.path.join(HERE, "logo-512.png"))
    badge128.save(os.path.join(HERE, "logo-128.png"))

    light = lockup(360, INK)
    dark = lockup(360, PAPER)
    # PNG lockups for the README hero: GitHub sanitizes repo SVGs and may strip
    # embedded raster data, so the homepage references PNGs directly.
    light.save(os.path.join(HERE, "lockup-light.png"))
    dark.save(os.path.join(HERE, "lockup-dark.png"))
    with open(os.path.join(HERE, "logo.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg_wrap(png_bytes(light)))
    with open(os.path.join(HERE, "logo-on-dark.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg_wrap(png_bytes(dark)))
    with open(os.path.join(HERE, "logo-mark.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg_wrap(png_bytes(badge512)))

    social_preview().save(os.path.join(HERE, "social-preview.png"))
    print("BRAND_RENDER ok: logo-128/512.png, logo.svg, logo-on-dark.svg, logo-mark.svg, social-preview.png")


if __name__ == "__main__":
    main()