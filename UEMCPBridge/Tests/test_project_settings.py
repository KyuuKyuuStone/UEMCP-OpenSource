# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""project.settings self-check (Batch 3, P1-8).

Locks: read returns ini config groups + writableKeys; set writes only
whitelisted scalar keys (read-back verified), rejects others with the key list,
gated by allowWrite, unavailable during PIE. Pure ini editing (no reflection).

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


class _Settings(object):
    allow_write = True


class _Server(object):
    def __init__(self, allow_write=True):
        self.settings = _Settings()
        self.settings.allow_write = allow_write


def main():
    failures = []
    from uemcp_bridge.errors import RpcError
    from uemcp_bridge.handlers import project_settings as ps

    tmp = tempfile.mkdtemp(prefix="uemcp_projset_")
    config = os.path.join(tmp, "Config")
    os.makedirs(config, exist_ok=True)
    engine_ini = os.path.join(config, "DefaultEngine.ini")
    with open(engine_ini, "w", encoding="utf-8") as fh:
        fh.write("[/Script/EngineSettings.GameMapsSettings]\nGameDefaultMap=/Game/Old.Old\n")

    ps._project_dir = lambda: tmp
    ps.is_pie_running = lambda: False

    # --- read ---
    res = ps.handle(_Server(), {"action": "read"})
    d = res.data
    if d.get("settings", {}).get("GameMapsSettings", {}).get("GameDefaultMap") != "/Game/Old.Old":
        failures.append("read GameDefaultMap wrong: %r" % d.get("settings"))
    elif "GameMapsSettings.GameDefaultMap" not in d.get("writableKeys", []):
        failures.append("writableKeys missing: %r" % d.get("writableKeys"))
    else:
        print("PROJECT_SETTINGS_READ ok groups + writableKeys")

    # --- set whitelisted key (write + read-back) ---
    res2 = ps.handle(_Server(), {"action": "set", "key": "GameMapsSettings.GameDefaultMap",
                                 "value": "/Game/Maps/New.New"})
    if not res2.data.get("written"):
        failures.append("set not written: %r" % res2.data)
    else:
        with open(engine_ini, encoding="utf-8") as fh:
            content = fh.read()
        if "GameDefaultMap=/Game/Maps/New.New" not in content:
            failures.append("ini not updated: %r" % content)
        elif "GameDefaultMap=/Game/Old.Old" in content:
            failures.append("old value not replaced: %r" % content)
        else:
            print("PROJECT_SETTINGS_SET ok written + read-back, old replaced")

    # --- set non-whitelisted key ---
    try:
        ps.handle(_Server(), {"action": "set", "key": "Evil.Key", "value": "x"})
        failures.append("non-whitelisted key did not raise")
    except RpcError as exc:
        if exc.code != "INVALID_ARGUMENT":
            failures.append("non-whitelisted wrong code: %s" % exc.code)
        elif "writableKeys" not in (exc.details or {}):
            failures.append("rejection missing writableKeys hint")
        else:
            print("PROJECT_SETTINGS_WHITELIST ok rejected + key list")

    # --- set without allowWrite ---
    try:
        ps.handle(_Server(False), {"action": "set", "key": "GameMapsSettings.GameDefaultMap", "value": "/Game/X.X"})
        failures.append("set without allowWrite did not raise")
    except RpcError as exc:
        if exc.code != "PERMISSION_DENIED":
            failures.append("no-write wrong code: %s" % exc.code)
        else:
            print("PROJECT_SETTINGS_WRITE_GATE ok PERMISSION_DENIED")

    # --- PIE gate ---
    ps.is_pie_running = lambda: True
    try:
        ps.handle(_Server(), {"action": "read"})
        failures.append("PIE did not raise")
    except RpcError as exc:
        if exc.code != "EDITOR_UNSAFE_STATE":
            failures.append("PIE wrong code: %s" % exc.code)
        else:
            print("PROJECT_SETTINGS_PIE_GATE ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("PROJECT_SETTINGS_RESULT FAIL")
        return 1
    print("PROJECT_SETTINGS_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())