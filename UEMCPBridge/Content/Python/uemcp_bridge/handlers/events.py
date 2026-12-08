# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``event.wait_for`` handler (Batch 4, P1-10): bounded event/completion surface.

Polls the project log for a marker (regex) until it appears or a timeout
elapses, so a caller can wait for an async operation (console command, PIE
event, cook step) to leave a trace instead of fire-and-forget guessing. This is
the bounded event primitive of P1-10; structured results already carry a
requestId for correlation (see rpc meta).

Read-only (file I/O only); runs on the HTTP thread (ThreadingHTTPServer) so the
bounded poll never blocks the game thread. Returns found:true + the matching
line, or found:false + reason TIMEOUT (never a silent empty success).
"""

import os
import re
import time

from ..errors import RpcError
from . import HandlerResult, check_keys, get_int, get_str
from .logs import _default_log_path, _safe_log_path

_MAX_TIMEOUT_MS = 30000
_MAX_TEXT = 500


def handle(server, params):
    check_keys(params, {"marker", "timeoutMs", "pollIntervalMs", "path"})
    marker = get_str(params, "marker", required=True, min_length=1, max_length=200)
    try:
        regex = re.compile(marker)
    except re.error as exc:
        raise RpcError("INVALID_ARGUMENT", "marker is not a valid regex: %s" % exc,
                       {"issues": [{"path": "marker", "code": "invalid_format", "message": str(exc)}]})
    timeout_ms = get_int(params, "timeoutMs", default=5000, minimum=1, maximum=_MAX_TIMEOUT_MS)
    poll_ms = get_int(params, "pollIntervalMs", default=250, minimum=50, maximum=5000)
    explicit_path = get_str(params, "path", default=None, max_length=1024)

    # event.wait_for runs on the HTTP thread (off the game thread), so it must
    # NOT call unreal API (Paths.project_dir() needs the game thread). Use the
    # project dir the server already resolved at startup.
    project_dir = getattr(server, "project_dir", "") or ""
    if explicit_path:
        log_path = explicit_path if os.path.isfile(explicit_path) else None
        if log_path is None:
            raise RpcError("NOT_FOUND", "Log file not found: %s" % explicit_path, {"path": explicit_path})
    else:
        if not project_dir:
            raise RpcError("NOT_FOUND", "Server project dir unavailable", {})
        log_path = _default_log_path(project_dir)
        if not log_path or not os.path.isfile(log_path):
            raise RpcError("NOT_FOUND", "No log file found for the current project",
                           {"projectDir": project_dir})
        log_path = _safe_log_path(log_path, os.path.join(project_dir, "Saved", "Logs"))

    # Start from the current end of file so we wait for NEW lines, not history.
    try:
        start_size = os.path.getsize(log_path)
    except OSError:
        start_size = 0
    deadline = time.monotonic() + timeout_ms / 1000.0
    offset = start_size
    polls = 0
    while True:
        polls += 1
        try:
            with open(log_path, "r", encoding="utf-8", errors="replace") as fh:
                fh.seek(offset)
                chunk = fh.read()
                offset = fh.tell()
        except OSError:
            chunk = ""
        for raw in chunk.splitlines():
            text = raw.rstrip("\r\n")
            if regex.search(text):
                return HandlerResult({"found": True, "marker": marker, "logPath": log_path,
                                      "line": text[:_MAX_TEXT], "polls": polls,
                                      "elapsedMs": int((time.monotonic() - (deadline - timeout_ms / 1000.0)) * 1000)})
        if time.monotonic() >= deadline:
            return HandlerResult({"found": False, "marker": marker, "logPath": log_path,
                                  "reason": "TIMEOUT", "polls": polls, "timeoutMs": timeout_ms},
                                 ["EVENT_WAIT_TIMEOUT: marker not seen within timeoutMs; "
                                  "the operation may still be running or logged elsewhere."])
        time.sleep(poll_ms / 1000.0)