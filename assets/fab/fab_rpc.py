"""UEMCP 直连 RPC 客户端（Fab 截图用）。

每次调用都重读 ~/.uemcp/bridge.json（pid/port/token 每次编辑器重启都会轮换）。
"""
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

BRIDGE = pathlib.Path.home() / ".uemcp" / "bridge.json"
PAYLOAD_DIR = pathlib.Path(r"C:\UE5_P\5.4\UEMCP\assets\fab\payloads")
PAYLOAD_DIR.mkdir(parents=True, exist_ok=True)


def discovery():
    return json.loads(BRIDGE.read_text(encoding="utf-8"))


def alive(d=None):
    """pid 存活 + port 在监听，双重校验（陈旧发现文件会骗人）。"""
    d = d or discovery()
    try:
        with urllib.request.urlopen(d["url"] + "/health", timeout=5) as r:
            body = json.load(r)
        return body.get("app") == "uemcp-bridge"
    except Exception:
        return False


def call(method, params=None, timeout=180, retries=3):
    """调用 RPC。返回 (ok, data_or_error, raw_response, duration_ms)。

    429 RATE_LIMITED 按 retryAfterMs 退避重试。
    """
    d = discovery()
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    ).encode()
    last = None
    for attempt in range(retries):
        t0 = time.time()
        req = urllib.request.Request(
            d["url"] + "/rpc",
            data=body,
            headers={"Content-Type": "application/json", "X-UEMCP-Token": d["token"]},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = json.load(r)
        except urllib.error.HTTPError as e:
            raw = json.loads(e.read().decode("utf-8", "replace"))
        except Exception as e:
            last = {"exception": str(e)}
            continue
        ms = int((time.time() - t0) * 1000)
        if "error" in raw:
            err = raw["error"]
            code = (err.get("data") or {}).get("errorCode")
            if code == "RATE_LIMITED":
                wait = ((err.get("data") or {}).get("details") or {}).get("retryAfterMs", 500)
                time.sleep(max(0.2, wait / 1000.0))
                last = raw
                continue
            return False, err, raw, ms
        return True, raw["result"]["data"], raw, ms
    return False, last, last, 0


def dump(name, payload):
    """留证：把请求/响应原样落盘（不含 token）。"""
    p = PAYLOAD_DIR / name
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def check(label, ok, data):
    if not ok:
        code = (data or {}).get("data", {}).get("errorCode") if isinstance(data, dict) else None
        print(f"  FAIL {label}: {code or data}")
    else:
        print(f"  ok   {label}")
    return ok
