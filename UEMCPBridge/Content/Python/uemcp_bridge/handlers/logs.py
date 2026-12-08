# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``log.query``: read-only search over the project's Saved/Logs files."""

import datetime
import os
import re

from ..errors import RpcError
from . import HandlerResult, check_keys, get_int, get_list, get_str, get_unreal

LEVELS = {"Error", "Warning", "Log", "Display"}
_MAX_TEXT = 500
_LINE_TS_RE = re.compile(r"^\[(\d{4})\.(\d{2})\.(\d{2})-(\d{2})\.(\d{2})\.(\d{2}):(\d{3})\]")
# UE writes most lines as "<LogCategory>: message" with an implicit Log level.
_EXPLICIT_LEVEL_RE = re.compile(r": (Error|Warning|Display|Verbose|Log): ")
_IMPLICIT_LOG_RE = re.compile(r"(?:^|[\]])\s*Log[A-Z][A-Za-z0-9_]*: ")


def _classify_level(text):
    """Return the UE verbosity of a log line, or ``None`` when unknown.

    1. explicit ``: Error:`` / ``: Warning:`` / ``: Display:`` / ``: Verbose:``
       (and ``: Log:``) segment wins;
    2. otherwise a ``LogCategory: message`` prefix is an implicit Log line;
    3. otherwise unclassified (``None``), excluded from every level filter.
    """
    explicit = _EXPLICIT_LEVEL_RE.search(text)
    if explicit:
        return explicit.group(1)
    if _IMPLICIT_LOG_RE.search(text):
        return "Log"
    return None


def _project_dir():
    try:
        return os.path.abspath(str(get_unreal().Paths.project_dir()))
    except Exception:
        return os.getcwd()


def _logs_dir(project_dir):
    return os.path.join(project_dir, "Saved", "Logs")


def _project_name(project_dir):
    return os.path.basename(os.path.normpath(project_dir))


def _default_log_path(project_dir):
    logs_dir = _logs_dir(project_dir)
    expected = os.path.join(logs_dir, _project_name(project_dir) + ".log")
    if os.path.isfile(expected):
        return expected
    best = None
    best_mtime = -1.0
    try:
        for name in os.listdir(logs_dir):
            if not name.endswith(".log") or "-backup-" in name:
                continue
            path = os.path.join(logs_dir, name)
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            if mtime > best_mtime:
                best_mtime = mtime
                best = path
    except OSError:
        return None
    return best


def _safe_log_path(path, logs_dir):
    real = os.path.realpath(path)
    base = os.path.realpath(logs_dir)
    if real != base and not real.startswith(base + os.sep):
        raise RpcError(
            "PERMISSION_DENIED",
            "Log path escapes the project log directory",
            {"logsDir": base, "resolved": real},
        )
    return real


def _external_log_path(path):
    """Validate an explicit (e.g. packaged-game) log path: must be a readable
    ``.log`` file. Read-only diagnostic access; no project sandbox required."""
    real = os.path.realpath(path)
    if not real.lower().endswith(".log"):
        raise RpcError(
            "INVALID_ARGUMENT",
            "path must point to a .log file",
            {"issues": [{"path": "path", "code": "invalid_format", "message": "expected a .log file"}]},
        )
    if not os.path.isfile(real):
        raise RpcError(
            "NOT_FOUND",
            "Log file not found: %s" % path,
            {"path": real},
        )
    return real


_CRASH_START_RE = re.compile(r"=== Critical error: ===|Fatal error!|Unhandled Exception|Assertion failed")
_CALLSTACK_RE = re.compile(r"\[Callstack\]|0x[0-9a-fA-F]{8,}")


def _extract_crash(lines):
    """Return the fatal-error block (header + callstack) from parsed lines.

    Prefer the engine's ``=== Critical error: ===`` header; fall back to the
    first fatal-looking line. Collect the contiguous ``Error:`` / callstack
    block that follows, capped to keep the payload bounded.
    """
    start = None
    for i, item in enumerate(lines):
        if "=== Critical error: ===" in item["text"]:
            start = i
            break
    if start is None:
        for i, item in enumerate(lines):
            if _CRASH_START_RE.search(item["text"]):
                start = i
                break
    if start is None:
        return None
    block = []
    saw_callstack = False
    for item in lines[start:]:
        text = item["text"]
        is_error = "Error:" in text or "=== Critical error: ===" in text
        is_callstack = bool(_CALLSTACK_RE.search(text))
        if is_callstack:
            saw_callstack = True
        # Stop once the error/callstack block ends (a substantive non-error line
        # after we have begun collecting), but always keep the header lines.
        if block and not is_error and not is_callstack and text.strip() and saw_callstack:
            break
        block.append(text)
        if len(block) >= 80:
            break
    return {"startLine": lines[start]["lineNo"], "block": block}


def _parse_line_time(line):
    match = _LINE_TS_RE.match(line)
    if not match:
        return None
    try:
        return datetime.datetime(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3)),
            int(match.group(4)),
            int(match.group(5)),
            int(match.group(6)),
            int(match.group(7)) * 1000,
        )
    except ValueError:
        return None


def _parse_since(value):
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError as exc:
        raise RpcError(
            "INVALID_ARGUMENT",
            "since must be an ISO-8601 timestamp: %s" % exc,
            {"issues": [{"path": "since", "code": "invalid_format", "message": str(exc)}]},
        )
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def handle(server, params):
    check_keys(params, {"pattern", "levels", "since", "limit", "offset", "path", "crashOnly"})
    pattern = get_str(params, "pattern", default=None, max_length=200)
    explicit_path = get_str(params, "path", default=None, max_length=1024)
    crash_only = params.get("crashOnly", False)
    if not isinstance(crash_only, bool):
        raise RpcError(
            "INVALID_ARGUMENT",
            "crashOnly must be a boolean",
            {"issues": [{"path": "crashOnly", "code": "invalid_type", "message": "must be a boolean"}]},
        )
    levels = get_list(params, "levels", default=[], item_type=str, max_items=4)
    for level in levels:
        if level not in LEVELS:
            raise RpcError(
                "INVALID_ARGUMENT",
                "levels must contain only Error/Warning/Log/Display",
                {
                    "issues": [
                        {
                            "path": "levels",
                            "code": "invalid_enum_value",
                            "message": "unsupported level %r" % level,
                        }
                    ]
                },
            )
    since = get_str(params, "since", default=None, max_length=64)
    since_dt = _parse_since(since) if since else None
    limit = get_int(params, "limit", default=200, minimum=1, maximum=2000)
    offset = get_int(params, "offset", default=0, minimum=0)

    regex = None
    if pattern:
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise RpcError(
                "INVALID_ARGUMENT",
                "pattern is not a valid regular expression: %s" % exc,
                {
                    "issues": [
                        {"path": "pattern", "code": "invalid_format", "message": str(exc)}
                    ]
                },
            )

    project_dir = _project_dir()
    logs_dir = _logs_dir(project_dir)
    if explicit_path:
        log_path = _external_log_path(explicit_path)
    else:
        log_path = _default_log_path(project_dir)
        if not log_path or not os.path.isfile(log_path):
            raise RpcError(
                "NOT_FOUND",
                "No log file found for the current project",
                {
                    "projectDir": project_dir,
                    "logsDir": logs_dir,
                    "expected": os.path.join(logs_dir, _project_name(project_dir) + ".log"),
                },
            )
        log_path = _safe_log_path(log_path, logs_dir)

    scanned = 0
    matched = 0
    unclassified = 0
    selected = []
    all_lines = [] if crash_only else None
    with open(log_path, "r", encoding="utf-8", errors="replace") as handle_file:
        for line_no, raw in enumerate(handle_file, 1):
            scanned += 1
            text = raw.rstrip("\r\n")
            if all_lines is not None:
                all_lines.append({"lineNo": line_no, "text": text[:_MAX_TEXT]})
            if since_dt is not None:
                line_time = _parse_line_time(text)
                if line_time is not None and line_time < since_dt:
                    continue
            if regex is not None and not regex.search(text):
                continue
            level = _classify_level(text)
            if level is None:
                # Unclassified lines never satisfy an explicit level filter,
                # but they are still counted so callers can see the gap.
                unclassified += 1
            if levels and level not in levels:
                continue
            matched += 1
            if matched <= offset:
                continue
            if len(selected) >= limit:
                continue
            selected.append(
                {"lineNo": line_no, "level": level, "text": text[:_MAX_TEXT]}
            )

    data = {
        "logPath": log_path,
        "scannedLines": scanned,
        "matched": matched,
        "unclassified": unclassified,
        "truncated": matched > offset + len(selected),
        "lines": selected,
    }
    if crash_only:
        data["crash"] = _extract_crash(all_lines)
    warnings = []
    if regex is not None and not levels and re.search(
        r"Error|Warning|Display", pattern, re.IGNORECASE
    ):
        # ``pattern`` is a whole-line regex, so "Error|Warning" also matches
        # ordinary Log lines that merely contain those words (e.g.
        # ``GetLastError=126``).  Point callers at the structured verbosity
        # filter instead (field feedback round 2 P3).
        warnings.append(
            'PATTERN_MATCHES_LEVEL_WORDS: pattern is a whole-line regex and also '
            'hits Log lines containing those words. Use levels=["Error","Warning"] '
            "for structured verbosity filtering (pattern still narrows the text)."
        )
    return HandlerResult(data, warnings)
