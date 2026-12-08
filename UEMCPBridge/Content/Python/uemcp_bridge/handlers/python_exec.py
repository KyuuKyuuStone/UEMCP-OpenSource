# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``python.exec`` handler (architecture doc section 5.9).

The gate check (``allowExec``) happens in ``rpc.py`` before the job is queued.
Execution cannot be interrupted: the request timeout only bounds the HTTP
wait, matching the architecture contract.

Stdout reliability (0.2.0, Fighter2D feedback P0): UE's Python plugin routes
the builtin ``print`` through its own output device, so a plain
``contextlib.redirect_stdout`` frequently captures nothing for multi-line
scripts.  To make capture deterministic we inject a ``print`` into the exec
globals that writes straight into our buffer (name resolution finds it before
the builtin), *and* keep the ``sys.stdout``/``sys.stderr`` redirect for code
that writes through ``sys`` directly.  A ``resultExpression`` is still the
most reliable way to return a value; when neither stdout nor a result is
produced the response carries a hint instead of a silent empty string.
"""

import contextlib
import io
import sys
import time
import traceback

from ..errors import RpcError
from ..serialization import NotSerializable, to_jsonable
from . import HandlerResult, check_keys, get_bool, get_enum, get_int, get_str, get_unreal

_MAX_CAPTURE_CHARS = 1024 * 1024


def _truncate(text):
    if len(text) <= _MAX_CAPTURE_CHARS:
        return text
    return text[:_MAX_CAPTURE_CHARS] + "\n...[truncated]"


def _make_print(buffer):
    """A ``print`` replacement that always lands in ``buffer``.

    Mirrors the builtin signature (``sep``/``end``/``file``/``flush``) so user
    code behaves identically; ``file`` is honoured when it is a real stream,
    otherwise output goes to the capture buffer.
    """

    def _print(*args, **kwargs):
        sep = kwargs.get("sep", " ")
        end = kwargs.get("end", "\n")
        target = kwargs.get("file", None)
        text = sep.join(str(a) for a in args) + end
        if target is not None and hasattr(target, "write"):
            try:
                target.write(text)
                return
            except Exception:
                pass
        buffer.write(text)

    return _print


def handle(server, params):
    check_keys(
        params, {"code", "mode", "resultExpression", "timeoutMs", "captureOutput"}
    )
    code = get_str(
        params, "code", min_length=1, max_length=65536, required=True
    )
    mode = get_enum(params, "mode", {"exec", "eval"}, default="exec")
    result_expression = get_str(
        params, "resultExpression", max_length=4096
    )
    get_int(params, "timeoutMs", default=10000, minimum=1000, maximum=120000)
    capture_output = get_bool(params, "captureOutput", default=True)

    if not server.settings.allow_exec:
        raise RpcError(
            "EXEC_DISABLED",
            "Python execution is disabled (allowExec=false)",
            {"gate": "bridge.allowExec"},
        )

    unreal = get_unreal()
    stdout = io.StringIO()
    stderr = io.StringIO()
    # ``print`` is injected into the exec globals so capture does not depend on
    # how UE wires sys.stdout.  ``uemcp`` exposes idempotent asset/material
    # helpers for scene-building scripts (see helpers.py).
    from .. import helpers as _helpers

    # R4: also register the helpers as an importable "uemcp" module so
    # `import uemcp` works exactly like the scope-injected name (field AIs
    # naturally write the import; it used to raise ModuleNotFoundError).
    sys.modules.setdefault("uemcp", _helpers)

    scope = {
        "__name__": "__uemcp__",
        "unreal": unreal,
        "print": _make_print(stdout),
        "uemcp": _helpers,
    }
    started = time.monotonic()
    value = None

    try:
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            if mode == "eval":
                value = eval(compile(code, "<uemcp>", "eval"), scope)
            else:
                exec(compile(code, "<uemcp>", "exec"), scope)
                if result_expression:
                    value = eval(
                        compile(result_expression, "<uemcp-result>", "eval"), scope
                    )
    except SyntaxError as exc:
        # eval mode only accepts a single expression; imports/statements must
        # use exec.  Give an actionable message instead of a bare traceback.
        hint = (
            "mode='eval' accepts a single expression only (no import/assignment/"
            "statements). Use mode='exec' for multi-line code, optionally with "
            "resultExpression to return a value."
            if mode == "eval"
            else "Syntax error in submitted code."
        )
        detail = traceback.format_exc()
        raise RpcError(
            "PYTHON_ERROR",
            "%s: %s" % (exc.__class__.__name__, exc.msg),
            {
                "traceback": _truncate(detail),
                "origin": "caller",
                "stage": "python.exec",
                "hint": hint,
            },
        )
    except Exception:
        detail = traceback.format_exc()
        raise RpcError(
            "PYTHON_ERROR",
            detail.strip().splitlines()[-1] if detail.strip() else "Python error",
            {
                "traceback": _truncate(detail),
                "origin": "caller",
                "stage": "python.exec",
            },
        )

    duration_ms = int((time.monotonic() - started) * 1000)

    try:
        serialized = to_jsonable(value)
    except NotSerializable as exc:
        raise RpcError(
            "RESULT_NOT_SERIALIZABLE",
            "Execution result cannot be serialized: %s" % exc,
            {"reason": str(exc)},
        )

    out_text = _truncate(stdout.getvalue()) if capture_output else ""
    err_text = _truncate(stderr.getvalue()) if capture_output else ""

    warnings = []
    if capture_output and not out_text and serialized is None and mode == "exec":
        warnings.append(
            "NO_OUTPUT: code produced no captured stdout and no result. "
            "Pass resultExpression to return a value, or write diagnostics to a "
            "file under Saved/ and read it back."
        )

    return HandlerResult(
        {
            "mode": mode,
            "result": serialized,
            "stdout": out_text,
            "stderr": err_text,
            "durationMs": duration_ms,
            "timedOut": False,
        },
        warnings,
    )