#!/usr/bin/env python3
# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""R4 end-to-end regression: the full MCP-driven game-dev loop against a LIVE editor.

Suggested by the RGB_3D_GAME field report (§4.4): start → create actor → save
level → PIE → inject input → query runtime → capture → stop PIE. Run against a
DISPOSABLE project (never a carrier game project). Requires bridge-settings
allowWrite/allowExec/allowConsole and the compiled UEMCPRuntime module.

No live bridge reachable → prints E2E_SKIP and exits 0 (offline-safe).
Exit code 0 = PASS/SKIP, 1 = FAIL.
"""

import json
import os
import sys
import urllib.error
import urllib.request


def load_cfg():
    path = os.path.expanduser("~/.uemcp/bridge.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def call(cfg, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method,
                       "params": params or {}}).encode("utf-8")
    req = urllib.request.Request(cfg["url"] + "/rpc", data=body, headers={
        "Content-Type": "application/json", "X-UEMCP-Token": cfg["token"]})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        # RPC errors come back as non-200 with a JSON-RPC error envelope.
        try:
            return json.loads(exc.read())
        except Exception:
            return {"error": {"code": -32603, "message": "HTTP %s" % exc.code,
                              "data": {"errorCode": "INTERNAL"}}}


def data(r):
    res = r.get("result", {})
    return res.get("data", {}) if isinstance(res, dict) else {}


def ok(r):
    res = r.get("result", {})
    return isinstance(res, dict) and res.get("ok") is True


def main():
    cfg = load_cfg()
    if not cfg:
        print("E2E_SKIP: no bridge discovery file (~/.uemcp/bridge.json)")
        return 0
    try:
        req = urllib.request.Request(cfg["url"] + "/health",
                                     headers={"X-UEMCP-Token": cfg["token"]})
        with urllib.request.urlopen(req, timeout=5) as resp:
            health = json.loads(resp.read())
        if not health.get("ok"):
            raise RuntimeError("health not ok")
    except Exception as exc:
        print("E2E_SKIP: bridge not reachable (%s)" % exc)
        return 0

    print("E2E against %s (UE %s, pid %s)" % (
        health.get("projectDir"), health.get("ueVersion"), health.get("pid")))
    failures = []

    def step(name, r, cond=True):
        if ok(r) and cond:
            print("  PASS %s" % name)
        else:
            failures.append(name)
            print("  FAIL %s :: %s" % (name, json.dumps(r, ensure_ascii=False)[:300]))

    # 1. status
    step("editor.status", call(cfg, "editor.status", {}))

    # 2. spawn a transient actor
    r = call(cfg, "actor.edit", {"operations": [
        {"op": "spawn", "class": "StaticMeshActor",
         "assetPath": "/Engine/BasicShapes/Cube.Cube",
         "label": "E2E_Cube", "location": {"x": 0, "y": 0, "z": 100}}]})
    step("actor.edit spawn", r)

    # 3. save level (disposable project only)
    r = call(cfg, "level.control", {"action": "save_current"})
    step("level.control save_current", r)

    # 4. PIE start
    r = call(cfg, "pie.control", {"action": "start"})
    step("pie.control start", r)

    # 5. input context + injection
    r = call(cfg, "input.inject", {"action": "context"})
    step("input context", r, bool(data(r).get("context")))
    r = call(cfg, "input.inject", {"action": "key", "key": "W", "pressed": True})
    step("input key W down", r, data(r).get("injected") is True)
    call(cfg, "input.inject", {"action": "key", "key": "W", "pressed": False})

    # 6. runtime query
    r = call(cfg, "runtime.query", {"action": "actors"})
    step("runtime.query actors", r)

    # 7. capture the real PIE frame
    r = call(cfg, "viewport.capture", {"target": "pie", "returnMode": "file"})
    step("viewport.capture pie", r, bool(data(r).get("path")))

    # 8. stop PIE
    r = call(cfg, "pie.control", {"action": "stop"})
    step("pie.control stop", r)

    # 9. cleanup transient actor
    r = call(cfg, "actor.edit", {"operations": [
        {"op": "delete", "selector": {"kind": "label", "value": "E2E_Cube"}, "confirm": True}]})
    step("actor.edit delete cleanup", r)

    # 10. editor still alive
    try:
        req = urllib.request.Request(cfg["url"] + "/health",
                                     headers={"X-UEMCP-Token": cfg["token"]})
        with urllib.request.urlopen(req, timeout=5) as resp:
            alive = json.loads(resp.read()).get("ok") is True
    except Exception:
        alive = False
    step("editor alive after loop", {"result": {"ok": alive}})

    print("E2E_REGRESSION: %s (%d failures)" % ("PASS" if not failures else "FAIL", len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())