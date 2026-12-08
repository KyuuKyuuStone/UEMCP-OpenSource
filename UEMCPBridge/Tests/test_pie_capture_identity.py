# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""P2-12: PIE native capture returns the captured window/viewport identity.

Locks ``_capture_pie_native`` populating ``captureTarget`` from the C++
``get_pie_viewport_identity`` helper ("viewport=WxH;title=<window title>") so a
caller with several editors open can confirm which PIE window was grabbed.
Degrades to an empty string when the helper is absent (never raises).

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile
import types
import zlib

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


def make_png(path, width=8, height=6):
    raw = b"".join(b"\x00" + bytes((40, 80, 120)) * width for _ in range(height))

    def chunk(tag, data):
        return (len(data).to_bytes(4, "big") + tag + data
                + (zlib.crc32(tag + data) & 0xFFFFFFFF).to_bytes(4, "big"))

    ihdr = (width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([8, 2, 0, 0, 0]))
    payload = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(payload)


class _Lib(object):
    def __init__(self, with_identity=True):
        self._identity = with_identity

    def capture_pie_viewport(self, target_path):
        # (ok, width, height, method) — composite path that includes UMG.
        return (True, 8, 6, "slate_window_crop")

    def get_pie_viewport_identity(self):
        if not self._identity:
            raise AttributeError("no identity helper")
        return "viewport=8x6;title=MyGame PIE"


class _World(object):
    def get_path_name(self):
        return "/Game/Maps/L_Test.L_Test"


def main():
    failures = []
    from uemcp_bridge.handlers import viewport

    tmp = tempfile.mkdtemp(prefix="uemcp_pie_id_")
    png = os.path.join(tmp, "pie.png")
    make_png(png)

    viewport.get_game_world = lambda: _World()

    # --- with identity helper ---
    viewport.runtime_lib = lambda: _Lib(True)
    res = viewport._capture_pie_native(png, 8, 6, "png", "file", False, None, [])
    if res is None:
        failures.append("native capture returned None with a valid lib+file")
    else:
        d = res.data
        if d.get("captureTarget") != "viewport=8x6;title=MyGame PIE":
            failures.append("captureTarget wrong: %r" % d.get("captureTarget"))
        elif d.get("pieWorldPath") != "/Game/Maps/L_Test.L_Test":
            failures.append("pieWorldPath wrong: %r" % d.get("pieWorldPath"))
        elif d.get("containsUMG") is not True:
            failures.append("slate_window_crop should report containsUMG=True")
        else:
            print("PIE_IDENTITY ok captureTarget=%s" % d["captureTarget"])

    # --- identity helper absent -> empty string, no raise ---
    viewport.runtime_lib = lambda: _Lib(False)
    res2 = viewport._capture_pie_native(png, 8, 6, "png", "file", False, None, [])
    if res2 is None:
        failures.append("native capture returned None when identity helper absent")
    elif res2.data.get("captureTarget") != "":
        failures.append("missing identity should degrade to empty: %r" % res2.data.get("captureTarget"))
    else:
        print("PIE_IDENTITY_DEGRADE ok empty captureTarget, capture still succeeds")

    # --- P2-12: returnMode=image inlines base64; file does not ---
    import base64 as _b64
    from uemcp_bridge.handlers import HandlerResult
    with open(png, "rb") as fh:
        raw = fh.read()
    res_img = viewport._attach_image_data(HandlerResult({"path": png}, []), "image")
    if res_img.data.get("base64Data") != _b64.b64encode(raw).decode("ascii"):
        failures.append("returnMode=image base64 mismatch: %r" % res_img.data.get("base64Data"))
    else:
        print("PIE_IMAGE_INLINE ok base64 matches file bytes")
    res_file = viewport._attach_image_data(HandlerResult({"path": png}, []), "file")
    if "base64Data" in res_file.data:
        failures.append("returnMode=file should not inline base64")
    else:
        print("PIE_IMAGE_FILE ok no base64 for file mode")
    # over-limit degrades with a warning (shrink the limit for the test)
    old_limit = viewport._INLINE_IMAGE_LIMIT
    viewport._INLINE_IMAGE_LIMIT = 1
    res_big = viewport._attach_image_data(HandlerResult({"path": png}, []), "image")
    viewport._INLINE_IMAGE_LIMIT = old_limit
    if "base64Data" in res_big.data or not any("IMAGE_TOO_LARGE_FOR_INLINE" in w for w in res_big.warnings):
        failures.append("over-limit should degrade with warning: %r" % res_big.warnings)
    else:
        print("PIE_IMAGE_OVERLIMIT ok degrade + warning")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("PIE_CAPTURE_IDENTITY_RESULT FAIL")
        return 1
    print("PIE_CAPTURE_IDENTITY_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())