# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 P1-2: UE ini array operators (+ / . / - / !) in project.check + project.settings read.

Field defect: DefaultEngine.ini had +DirectoriesToAlwaysCook=(Path="/Engine/BasicShapes")
and +DirectoriesToAlwaysCook=(Path="/Engine/EngineFonts") but project.check still
reported COOK_BASICSHAPES — the checker matched raw key prefixes (missing "+") and
the ini reader was last-wins (multiple + lines overwrote each other).

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

COOK = "/Script/UnrealEd.CookerSettings"
MAPS = "/Script/EngineSettings.GameMapsSettings"
BS = '(Path="/Engine/BasicShapes")'
FT = '(Path="/Engine/EngineFonts")'


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self):
        self.settings = _Settings()


def _write_ini(tmp, body):
    config = os.path.join(tmp, "Config")
    os.makedirs(config, exist_ok=True)
    path = os.path.join(config, "DefaultEngine.ini")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    return path


def main():
    failures = []
    from uemcp_bridge.handlers import project as pj
    from uemcp_bridge.handlers import project_settings as ps

    def check(name, cond, det=""):
        if cond:
            print("  PASS %s" % name)
        else:
            failures.append(name)
            print("  FAIL %s :: %s" % (name, det))

    # --- pure parser semantics ---
    tmp = tempfile.mkdtemp(prefix="uemcp_iniarr_")
    path = _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n+DirectoriesToAlwaysCook=%s\n" % (COOK, BS, FT))
    recs = pj._parse_ini(path)
    vals = pj._ini_array_values(recs, COOK, "DirectoriesToAlwaysCook")
    check("two + entries accumulate in order", vals == [BS, FT], repr(vals))

    path = _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n-DirectoriesToAlwaysCook=%s\n" % (COOK, BS, BS))
    vals = pj._ini_array_values(pj._parse_ini(path), COOK, "DirectoriesToAlwaysCook")
    check("- removes matching value", vals == [], repr(vals))

    path = _write_ini(tmp, "[%s]\n.DirectoriesToAlwaysCook=%s\n.DirectoriesToAlwaysCook=%s\n" % (COOK, BS, BS))
    vals = pj._ini_array_values(pj._parse_ini(path), COOK, "DirectoriesToAlwaysCook")
    check(". append-unique dedupes", vals == [BS], repr(vals))

    path = _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n!DirectoriesToAlwaysCook\n+DirectoriesToAlwaysCook=%s\n" % (COOK, BS, FT))
    vals = pj._ini_array_values(pj._parse_ini(path), COOK, "DirectoriesToAlwaysCook")
    check("! clears then + appends", vals == [FT], repr(vals))

    path = _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\nDirectoriesToAlwaysCook=%s\n" % (COOK, BS, FT))
    vals = pj._ini_array_values(pj._parse_ini(path), COOK, "DirectoriesToAlwaysCook")
    check("plain assignment replaces", vals == [FT], repr(vals))

    # scalar last-wins unchanged
    path = _write_ini(tmp, "[%s]\nGameDefaultMap=/Game/A.A\nGameDefaultMap=/Game/B.B\n" % MAPS)
    check("scalar last-wins preserved", pj._read_ini(path)[MAPS]["GameDefaultMap"] == "/Game/B.B")

    # --- project.check end-to-end (the field repro) ---
    pj._project_dir = lambda: tmp
    pj.is_pie_running = lambda: False

    def _no_unreal():
        raise RuntimeError("offline stub: no unreal")
    pj.get_unreal = _no_unreal

    _write_ini(tmp, "[%s]\nGameDefaultMap=/Game/M.M\nGlobalDefaultGameMode=/Game/BP/BP_GM.BP_GM_C\n"
                    "[%s]\n+DirectoriesToAlwaysCook=%s\n+DirectoriesToAlwaysCook=%s\n" % (MAPS, COOK, BS, FT))
    res = pj.handle(_Server(), {})
    codes = [f["code"] for f in res.data["findings"]]
    check("field repro: no COOK_BASICSHAPES with + entries", "COOK_BASICSHAPES" not in codes, repr(codes))
    check("field repro: no COOK_FONTS with + entries", "COOK_FONTS" not in codes, repr(codes))

    _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n" % (COOK, BS))
    res = pj.handle(_Server(), {})
    codes = [f["code"] for f in res.data["findings"]]
    check("missing fonts dir still reported", "COOK_FONTS" in codes and "COOK_BASICSHAPES" not in codes, repr(codes))

    _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n-DirectoriesToAlwaysCook=%s\n" % (COOK, BS, BS))
    res = pj.handle(_Server(), {})
    codes = [f["code"] for f in res.data["findings"]]
    check("removed dir warned again", "COOK_BASICSHAPES" in codes, repr(codes))

    # --- project.settings read surfaces normalized arrays ---
    ps._project_dir = lambda: tmp
    ps.is_pie_running = lambda: False
    _write_ini(tmp, "[%s]\n+DirectoriesToAlwaysCook=%s\n+DirectoriesToAlwaysCook=%s\n" % (COOK, BS, FT))
    res = ps.handle(_Server(), {"action": "read"})
    arr = res.data.get("arrays", {}).get("CookerSettings", {}).get("DirectoriesToAlwaysCook")
    check("settings read arrays normalized", arr == [BS, FT], repr(res.data.get("arrays")))
    check("settings read scalars unchanged", isinstance(res.data.get("settings", {}).get("CookerSettings"), dict))

    print("PROJECT_CHECK_ARRAYS: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())