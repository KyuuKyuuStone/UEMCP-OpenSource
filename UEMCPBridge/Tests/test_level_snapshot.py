# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""level.control snapshot/restore self-check (Batch 3, P2-13).

Locks: snapshot saves the level + copies its .umap to Saved/UEMCP/snapshots;
restore copies a snapshot back over the target .umap and reloads. Uses real
temp files for the copy; the editor subsystem is stubbed.

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile
import types

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)


class _Subsystem(object):
    def __init__(self):
        self.saved = 0
        self.loaded = []

    def save_current_level(self):
        self.saved += 1
        return True

    def load_level(self, path):
        self.loaded.append(path)
        return True


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self):
        self.settings = _Settings()


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import levels

    tmp = tempfile.mkdtemp(prefix="uemcp_snap_")
    content = os.path.join(tmp, "Content")
    saved = os.path.join(tmp, "Saved")
    os.makedirs(os.path.join(content, "Maps"), exist_ok=True)
    os.makedirs(saved, exist_ok=True)
    umap = os.path.join(content, "Maps", "L_Test.umap")
    with open(umap, "wb") as fh:
        fh.write(b"ORIGINAL_LEVEL_BYTES")

    mod = types.ModuleType("unreal")
    mod.Paths = types.SimpleNamespace(
        project_content_dir=lambda: content,
        project_saved_dir=lambda: saved)
    sys.modules["unreal"] = mod

    sub = _Subsystem()
    levels.get_unreal = lambda: mod
    levels.level_subsystem = lambda: sub
    levels.ensure_not_pie = lambda *a, **k: None
    levels._current_info = lambda previous_path=None, saved=None: {"path": "/Game/Maps/L_Test.L_Test", "name": "L_Test"}

    # --- snapshot ---
    res = levels.handle(_Server(), {"action": "snapshot"})
    d = res.data
    snap = d.get("snapshotPath")
    if not d.get("saved") or sub.saved != 1:
        failures.append("snapshot did not save level: %r" % d)
    elif not snap or not os.path.isfile(snap):
        failures.append("snapshot file missing: %r" % snap)
    else:
        with open(snap, "rb") as fh:
            if fh.read() != b"ORIGINAL_LEVEL_BYTES":
                failures.append("snapshot bytes mismatch")
            else:
                print("LEVEL_SNAPSHOT ok saved + copied to %s" % os.path.basename(snap))

    # --- corrupt the live level, then restore ---
    with open(umap, "wb") as fh:
        fh.write(b"CORRUPTED")
    res2 = levels.handle(_Server(), {"action": "restore", "snapshotPath": snap,
                                     "levelPath": "/Game/Maps/L_Test"})
    if "/Game/Maps/L_Test" not in sub.loaded:
        failures.append("restore did not reload level: %r" % sub.loaded)
    else:
        with open(umap, "rb") as fh:
            if fh.read() != b"ORIGINAL_LEVEL_BYTES":
                failures.append("restore did not recover original bytes")
            else:
                print("LEVEL_RESTORE ok original bytes recovered + reloaded")

    # --- restore requires snapshotPath ---
    try:
        levels.handle(_Server(), {"action": "restore", "levelPath": "/Game/Maps/L_Test"})
        failures.append("restore without snapshotPath did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("restore no-snap wrong code: %s" % exc.code)
        else:
            print("LEVEL_RESTORE_ARGS ok")

    # --- restore missing snapshot file ---
    try:
        levels.handle(_Server(), {"action": "restore", "snapshotPath": os.path.join(tmp, "nope.umap"),
                                  "levelPath": "/Game/Maps/L_Test"})
        failures.append("restore missing file did not raise")
    except RpcError as exc:
        if exc.code != "LEVEL_NOT_FOUND":
            failures.append("restore missing wrong code: %s" % exc.code)
        else:
            print("LEVEL_RESTORE_NOT_FOUND ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("LEVEL_SNAPSHOT_RESULT FAIL")
        return 1
    print("LEVEL_SNAPSHOT_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())