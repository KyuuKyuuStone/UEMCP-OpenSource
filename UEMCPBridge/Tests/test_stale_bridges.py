# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""P2-11 stale bridge sweep + instance listing self-check (no editor).

Locks feedback round 3:
* cleanup_stale_bridges() scans ALL per-project bridges/<hash>.json entries and
  retires provably-dead owners (other projects' leftovers were never cleaned);
* conservative: a live or undeterminable owner is never touched;
* list_instances() lists only live, non-stale instances (read-only).

Exit code 0 = PASS, 1 = FAIL.
"""

import os
import sys
import tempfile

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
PLUGIN_DIR = os.path.dirname(TESTS_DIR)
PYTHON_DIR = os.path.join(PLUGIN_DIR, "Content", "Python")

HOME_DIR = tempfile.mkdtemp(prefix="uemcp_sweep_home_")
os.environ["USERPROFILE"] = HOME_DIR
os.environ["HOME"] = HOME_DIR
if PYTHON_DIR not in sys.path:
    sys.path.insert(0, PYTHON_DIR)

from uemcp_bridge import discovery  # noqa: E402


def _write_entry(project_dir, pid, token="t", stale=False):
    record = {
        "schemaVersion": 1,
        "pid": pid,
        "projectDir": discovery.normalize_project_dir(project_dir),
        "port": 18778,
        "token": token,
        "ueVersion": "5.7.4-stub",
        "pluginVersion": "0.2.0",
    }
    if stale:
        record["stale"] = True
    path = discovery.project_file_path(project_dir)
    discovery.write_json_atomic(path, record)
    return path


def main():
    failures = []
    live = os.getpid()
    dead = 999999  # provably gone (pid_alive patched below)
    other_live = 424242

    # Deterministic liveness: only `live` and `other_live` are alive.
    alive_set = {live, other_live}
    discovery.pid_alive = lambda pid: int(pid) in alive_set if str(pid).isdigit() else False

    p_dead = _write_entry("C:/Proj/Dead", dead)
    p_live = _write_entry("C:/Proj/Live", live)
    p_other = _write_entry("C:/Proj/OtherLive", other_live)
    p_stale = _write_entry("C:/Proj/AlreadyStale", dead, stale=True)

    # list_instances: only the two live, non-stale entries
    inst = discovery.list_instances()
    dirs = sorted(i["projectDir"] for i in inst)
    if dirs != ["C:/Proj/Live", "C:/Proj/OtherLive"]:
        failures.append("list_instances wrong: %r" % dirs)
    else:
        print("LIST_INSTANCES ok %r" % dirs)

    # sweep: dead entries removed, live untouched
    result = discovery.cleanup_stale_bridges()
    removed = set(result["removed"])
    if str(p_dead) not in removed:
        failures.append("dead entry not removed: %r" % result)
    elif str(p_stale) not in removed:
        failures.append("already-stale dead entry not removed: %r" % result)
    elif not os.path.isfile(str(p_live)):
        failures.append("live entry was removed (must never touch)")
    elif not os.path.isfile(str(p_other)):
        failures.append("other live entry was removed (must never touch)")
    else:
        print("SWEEP_DEAD_REMOVED ok removed=%d" % len(removed))

    # conservative: undeterminable owner (pid_alive True) is never touched
    discovery.pid_alive = lambda pid: True  # cannot prove stale
    p_undet = _write_entry("C:/Proj/Undeterminable", 515151)
    res2 = discovery.cleanup_stale_bridges()
    if not os.path.isfile(str(p_undet)):
        failures.append("undeterminable owner removed (violates conservative policy)")
    elif res2["removed"]:
        failures.append("sweep removed entries when none provably dead: %r" % res2)
    else:
        print("SWEEP_CONSERVATIVE ok")

    if failures:
        for f in failures:
            print("FAIL: %s" % f)
        print("STALE_BRIDGES_RESULT FAIL")
        return 1
    print("STALE_BRIDGES_RESULT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())