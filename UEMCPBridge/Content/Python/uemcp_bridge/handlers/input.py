# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``input.inject``: drive the running PIE session with key/mouse events.

Requires the optional UEMCPRuntime C++ module (UE Python exposes no input
injection API). All actions are actuations gated by ``allowWrite``. When PIE
is not running or the C++ module is absent the handler returns a clear error
instead of silently doing nothing.
"""

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_bool,
    get_enum,
    get_int,
    get_str,
    is_pie_running,
    runtime_lib,
)

ACTIONS = {"key", "mouse_move", "mouse_button", "context"}
_ACTUATION_ACTIONS = {"key", "mouse_move", "mouse_button"}

# R4 P1-3: injected:true means the event was DELIVERED to the PlayerController /
# Slate, not that gameplay consumed it. Every actuation carries this warning plus
# a context snapshot so "injected but no response" is diagnosable (focus, dead
# pawn, UI-only input mode) instead of a false positive.
_DELIVERY_WARNING = (
    "INPUT_DELIVERY_NOT_CONSUMPTION: injected=true means the event was delivered; "
    "gameplay response is not verified. Check context (foreground/viewportFocused/"
    "pawn) and confirm with runtime.query / viewport.capture."
)


def _parse_context(rows):
    """Parse GetInputContext 'key:value' lines into a typed dict."""
    ctx = {}
    ints = {"pie", "foreground", "viewportFocused", "mouseCaptureMode"}
    for row in rows or []:
        key, sep, value = str(row).partition(":")
        if not sep:
            continue
        if key in ints:
            try:
                ctx[key] = int(value)
            except ValueError:
                ctx[key] = value
        else:
            ctx[key] = value
    return ctx


def _context_snapshot(lib):
    fn = getattr(lib, "get_input_context", None)
    if fn is None:
        return None
    try:
        return _parse_context(fn())
    except Exception:
        return None


def _require_lib():
    lib = runtime_lib()
    if lib is None:
        raise RpcError(
            "CAPABILITY_UNAVAILABLE",
            "Input injection needs the UEMCPRuntime C++ module",
            {
                "capability": "inputInject",
                "suggestion": "Build the plugin's Source/UEMCPRuntime module.",
            },
        )
    return lib


def handle(server, params):
    check_keys(params, {"action", "key", "pressed", "button", "x", "y"})
    action = get_enum(params, "action", ACTIONS, required=True)

    # context is a read-only diagnostic; only actuation needs allowWrite.
    if action in _ACTUATION_ACTIONS and not server.settings.allow_write:
        raise RpcError(
            "PERMISSION_DENIED",
            "Input injection is disabled (allowWrite=false)",
            {"gate": "bridge.allowWrite", "action": action},
        )
    if not is_pie_running():
        raise RpcError(
            "EDITOR_UNSAFE_STATE",
            "Input injection requires a running PIE session",
            {"state": "noPie"},
        )

    lib = _require_lib()

    if action == "context":
        ctx = _context_snapshot(lib)
        if ctx is None:
            raise RpcError(
                "CAPABILITY_UNAVAILABLE",
                "Input context needs the UEMCPRuntime C++ module (GetInputContext)",
                {"capability": "inputContext"},
            )
        return HandlerResult({"action": action, "context": ctx})

    if action == "key":
        key = get_str(params, "key", required=True, max_length=40)
        pressed = get_bool(params, "pressed", default=True)
        ok = lib.inject_key(key, pressed)
        return HandlerResult(
            {"action": action, "key": key, "pressed": pressed, "injected": bool(ok),
             "context": _context_snapshot(lib)},
            [_DELIVERY_WARNING],
        )

    if action == "mouse_move":
        x = get_int(params, "x", required=True)
        y = get_int(params, "y", required=True)
        ok = lib.inject_mouse_move(x, y)
        return HandlerResult(
            {"action": action, "x": x, "y": y, "injected": bool(ok),
             "context": _context_snapshot(lib)},
            [_DELIVERY_WARNING],
        )

    # mouse_button
    button = get_str(params, "button", default="Left", max_length=10)
    if button not in ("Left", "Right", "Middle"):
        raise RpcError(
            "INVALID_ARGUMENT",
            "button must be Left/Right/Middle",
            {"issues": [{"path": "button", "code": "invalid_enum_value", "message": button}]},
        )
    pressed = get_bool(params, "pressed", default=True)
    x = get_int(params, "x", required=True)
    y = get_int(params, "y", required=True)
    ok = lib.inject_mouse_button(button, pressed, x, y)
    return HandlerResult(
        {"action": action, "button": button, "pressed": pressed, "x": x, "y": y,
         "injected": bool(ok), "context": _context_snapshot(lib)},
        [_DELIVERY_WARNING],
    )