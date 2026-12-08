# Copyright (c) 2026 KyuuKyuuStone.
# SPDX-License-Identifier: MIT
"""``console.command`` handler (architecture doc section 5.8).

R4 P1-7: ``captureOutput:true`` captures the SYNCHRONOUS log output via the
UEMCPRuntime C++ helper (scoped FOutputDevice on GLog). Without the module the
command still runs fire-and-forget and the response says so honestly
(``outputAvailable:false`` + ``OUTPUT_CAPTURE_UNSUPPORTED``). Async command
output always lands in the normal log — use log.query / event.wait_for.
"""

import time

from ..errors import RpcError
from . import (
    HandlerResult,
    check_keys,
    get_bool,
    get_enum,
    get_int,
    get_str,
    get_unreal,
    get_editor_world,
    get_game_world,
    runtime_lib,
)

# Single source of truth for the permanent deny list on the bridge side.
# The server/shared copy (architecture section 5.8) is documentation only; do
# not duplicate maintenance of this table elsewhere.
PERMANENTLY_DENIED = {
    "quit",
    "exit",
    "restart",
    "shutdown",
    "reconnect",
    "open",
    "exec",
    "py",
    "python",
    "delete",
    "rm",
    "crash",
    "bugit",
}


def _first_token(command):
    parts = command.strip().split()
    return parts[0].lower() if parts else ""


def _is_allowed(command, allowlist):
    first = _first_token(command)
    if not first:
        return False
    if first in PERMANENTLY_DENIED:
        return False
    lowered = command.strip().lower()
    for prefix in allowlist:
        text = str(prefix).strip().lower()
        if text and lowered.startswith(text):
            return True
    return False


def handle(server, params):
    check_keys(params, {"command", "worldContext", "timeoutMs", "captureOutput"})
    command = get_str(
        params, "command", min_length=1, max_length=2000, required=True
    )
    world_context = get_enum(
        params, "worldContext", {"editor", "pie"}, default="editor"
    )
    get_int(params, "timeoutMs", default=5000, minimum=1000, maximum=30000)
    capture_output = get_bool(params, "captureOutput", default=False)

    if not server.settings.allow_console:
        raise RpcError(
            "PERMISSION_DENIED",
            "Console commands are disabled (allowConsole=false)",
            {"gate": "bridge.allowConsole"},
        )

    if not _is_allowed(command, server.settings.console_allowlist):
        first = _first_token(command)
        permanently_denied = first in PERMANENTLY_DENIED
        raise RpcError(
            "COMMAND_NOT_ALLOWED",
            "Console command is not allowed: %s" % command,
            {
                "command": command,
                "origin": "caller",
                "reason": (
                    "permanently_denylisted" if permanently_denied
                    else "not_in_allowlist"
                ),
                "allowlist": list(server.settings.console_allowlist),
                "permanentlyDenied": sorted(PERMANENTLY_DENIED),
                "hint": (
                    "This command is permanently denied for safety."
                    if permanently_denied else
                    "Only allowlisted prefixes run. Add the prefix to "
                    "bridge-settings.json consoleAllowlist (restart to apply), "
                    "or use an allowed command. LiveCoding.Compile is allowed."
                ),
            },
        )

    if world_context == "pie":
        context = get_game_world()
        if context is None:
            raise RpcError(
                "EDITOR_UNSAFE_STATE",
                "PIE world is not available",
                {"state": "pie_not_running"},
            )
    else:
        context = get_editor_world()
        if context is None:
            raise RpcError(
                "EDITOR_UNSAFE_STATE",
                "Editor world is not available",
                {"state": "no_editor_world"},
            )

    unreal = get_unreal()
    started = time.monotonic()
    warnings = []
    output = None
    output_available = False

    capture_fn = None
    if capture_output:
        lib = runtime_lib()
        if lib is not None:
            capture_fn = getattr(lib, "exec_console_with_capture", None)

    try:
        if capture_fn is not None:
            rows = [str(r) for r in (capture_fn(context, command) or [])]
            if rows and rows[0].startswith("error:"):
                raise RpcError(
                    "EXECUTION_ERROR",
                    "Console capture failed: %s" % rows[0],
                    {"command": command, "reason": rows[0]},
                )
            output = []
            for row in rows:
                category, _, rest = row.partition(":")
                verbosity, _, message = rest.partition(":")
                output.append({"category": category, "verbosity": verbosity, "message": message})
            output_available = True
            warnings.append(
                "CONSOLE_OUTPUT_SYNC_ONLY: captured output is the synchronous log of this call; "
                "async command output appears later in log.query / event.wait_for."
            )
        else:
            unreal.SystemLibrary.execute_console_command(context, command)
            if capture_output:
                warnings.append("OUTPUT_CAPTURE_UNSUPPORTED")
    except RpcError:
        raise
    except Exception as exc:
        raise RpcError(
            "INTERNAL", "Console command failed: %s" % exc, {"command": command, "reason": str(exc)}
        )
    duration_ms = int((time.monotonic() - started) * 1000)

    return HandlerResult(
        {
            "command": command,
            "dispatched": True,
            "output": output,
            "outputAvailable": output_available,
            "durationMs": duration_ms,
        },
        warnings,
    )
