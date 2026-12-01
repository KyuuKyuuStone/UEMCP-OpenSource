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

ACTIONS = {"key", "mouse_move", "mouse_button"}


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

    if not server.settings.allow_write:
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

    if action == "key":
        key = get_str(params, "key", required=True, max_length=40)
        pressed = get_bool(params, "pressed", default=True)
        ok = lib.inject_key(key, pressed)
        return HandlerResult({"action": action, "key": key, "pressed": pressed, "injected": bool(ok)})

    if action == "mouse_move":
        x = get_int(params, "x", required=True)
        y = get_int(params, "y", required=True)
        ok = lib.inject_mouse_move(x, y)
        return HandlerResult({"action": action, "x": x, "y": y, "injected": bool(ok)})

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
        {"action": action, "button": button, "pressed": pressed, "x": x, "y": y, "injected": bool(ok)}
    )