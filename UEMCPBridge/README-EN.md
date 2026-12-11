<!-- Copyright (c) 2026 KyuuKyuuStone. -->
# UEMCP Bridge - Unreal Engine 5 editor plugin (English documentation)

> Unreal and Unreal Engine are trademarks or registered trademarks of Epic Games, Inc. in the United States and elsewhere. This project is an independent, community-developed tool and is not affiliated with, endorsed by, or sponsored by Epic Games, Inc. "Unreal" is used solely to describe compatibility with Unreal Engine. All other trademarks are the property of their respective owners.

This is the English version of the packaged documentation. The package also ships the Chinese
documents `README.md`, `AI-USAGE-GUIDE.md` and `COMPAT-UE57.md`; the full reference material,
the source code and the self-check suite live in the public repository:
<https://github.com/KyuuKyuuStone/UEMCP-OpenSource>

---

## 1. What this product is

UEMCP turns the Unreal Editor you already have open into a tool surface for any MCP client
(Claude Code, Cursor, or your own HTTP/stdio client). It is **editor-only** and **local-first**:
the bridge binds to `127.0.0.1`, every write is gated on both the server policy and the bridge
settings, and every call is audited.

This package contains the **editor-side bridge only**:

| Folder / file | What it is |
| --- | --- |
| `UEMCPBridge.uplugin` | Plugin descriptor (engine version pinned for this download) |
| `Config/FilterPlugin.ini` | Declares the extra files distributed with the plugin |
| `Content/Python/` | Bridge core: HTTP JSON-RPC server, game-thread dispatcher, permission gates, 30 RPC methods |
| `Source/UEMCPRuntime/` | Optional C++ editor module (compiled by the engine on first load) |
| `Resources/Icon128.png` | Plugin icon |
| `README.md`, `README-EN.md`, `AI-USAGE-GUIDE.md`, `COMPAT-UE57.md` | Documentation |

The **MCP server (Node.js) is not bundled** in this package - see section 5. The maintainer
tooling (`Tools/`, `Tests/`) is not distributed either; it stays in the source repository.

---

## 2. Requirements

- **Unreal Engine 5.4, 5.7 or 5.8.** One package per engine version; use the download that
  matches your engine.
- **Engine plugins that must be enabled in your project:** `PythonScriptPlugin` and
  `EditorScriptingUtilities`. Both ship with Unreal Engine.
- **Node.js 20 or newer** - only for the MCP server (section 5).
- **Optional:** the matching engine C++ toolchain (Visual Studio 2022 on Windows) so the
  optional module `UEMCPRuntime` can compile on first editor load. Without it the plugin still
  runs; the affected actions report `CAPABILITY_UNAVAILABLE` instead of failing silently.

Live-verified on Windows with UE 5.4.4, 5.7.4 and 5.8.4. The code is platform-neutral, but
macOS and Linux were not live-verified.

---

## 3. Install the plugin

1. Unzip the download and copy the `UEMCPBridge` folder into `<YourProject>/Plugins/`
   (create the folder if it does not exist).
2. Enable `UEMCPBridge` in your project, together with `PythonScriptPlugin` and
   `EditorScriptingUtilities`.
3. Launch the editor. `Content/Python/init_unreal.py` starts the bridge after the first Slate
   tick:
   - it listens on `127.0.0.1:18778`; if the port is taken it tries `18779`-`18788`, then a
     system-assigned port;
   - it writes the discovery files `~/.uemcp/bridges/<projectHash>.json` and
     `~/.uemcp/bridge.json`;
   - it removes them and releases the port on a clean editor exit.
4. Check that it is alive:

   ```bash
   curl -s http://127.0.0.1:18778/health
   ```

   The response contains `app=uemcp-bridge`, `ueVersion`, `port`, `pid`, `capabilities`,
   `rateLimit`, `pluginVersion`, `buildHash` and `sourcePath`.

A startup failure never blocks the editor. Look for `[UEMCP]` lines in `Saved/Logs/*.log`.

---

## 4. Bridge configuration

The bridge reads its configuration **once at startup** from
`<YourProject>/Saved/UEMCP/bridge-settings.json` (restart the editor after changing it).
Environment variables win over the file.

| Key | Environment variable | Default | Meaning |
| --- | --- | --- | --- |
| `port` | `UEMCP_BRIDGE_PORT` | `18778` | Bridge HTTP port |
| `allowWrite` | `UEMCP_BRIDGE_ALLOW_WRITE` | `false` | Enables write operations (actor/asset/blueprint/UMG edits, PIE start/stop, input injection) |
| `allowExec` | `UEMCP_BRIDGE_ALLOW_EXEC` | `false` | Enables `python.exec` (unsandboxed editor Python) |
| `allowConsole` | `UEMCP_BRIDGE_ALLOW_CONSOLE` | `false` | Enables console commands (allow-listed prefixes only) |
| `allowReflection` | `UEMCP_BRIDGE_ALLOW_REFLECTION` | `false` | Enables generic UE reflection (`object.call` / `object.reflect`). Keep it off unless you are doing deliberate diagnostics: a bad class path can crash the editor on UE 5.7 |
| `requestTimeoutMs` | `UEMCP_BRIDGE_REQUEST_TIMEOUT_MS` | `30000` | Per-request timeout (clamped to 1-120 s) |
| `searchTimeoutMs` | `UEMCP_BRIDGE_SEARCH_TIMEOUT_MS` | `20000` | Asset search timeout |
| `maxQueueSize` | `UEMCP_BRIDGE_MAX_QUEUE_SIZE` | `64` | Game-thread job queue depth |
| `rateLimitEnabled` | `UEMCP_BRIDGE_RATE_LIMIT_ENABLED` | `true` | Global token-bucket limiter |
| `rateLimitPerSecond` | `UEMCP_BRIDGE_RATE_LIMIT_PER_SECOND` | `30` | Tokens replenished per second |
| `rateLimitBurst` | `UEMCP_BRIDGE_RATE_LIMIT_BURST` | `30` | Bucket capacity |
| `consoleAllowlist` | - | built-in list | Console command prefixes that may run |

Example:

```json
{
  "allowWrite": true,
  "allowConsole": false,
  "allowExec": false,
  "allowReflection": false
}
```

---

## 5. Install the MCP server (separate free download)

The Node.js MCP server is **not part of this package**. Download it from the project's releases
page and install it locally:

<https://github.com/KyuuKyuuStone/UEMCP-OpenSource/releases/tag/v0.2.0>

```bash
npm i -g ./uemcp-server-0.2.0.tgz
```

- Requires Node.js 20 or newer.
- The tarball is self-contained: it declares **no npm dependencies** and the install does not
  contact the npm registry.
- The server finds the running bridge through the discovery file, so no URL or token is needed.
  To override discovery use `--bridge-url`, `--bridge-token` or `--project`.

---

## 6. Connect a client

| Transport | Endpoint / command |
| --- | --- |
| Streamable HTTP | `http://127.0.0.1:18777/mcp` |
| Legacy SSE | `http://127.0.0.1:18777/sse` |
| stdio | `uemcp --transport stdio` |

Server options (unknown options are rejected):

| Option | Environment variable | Default | Meaning |
| --- | --- | --- | --- |
| `--transport http\|stdio` | - | `http` | Transport |
| `--port <n>` | `UEMCP_HTTP_PORT` | `18777` | HTTP port |
| `--policy read-only\|standard\|full` | `UEMCP_POLICY` | `read-only` | Which tools are exposed |
| `--allow-destructive` | `UEMCP_ALLOW_DESTRUCTIVE=1` | off | Exposes destructive tools |
| `--allow-console` | `UEMCP_ALLOW_CONSOLE=1` | off | Exposes `ue_console_command` |
| `--allow-exec` | `UEMCP_ALLOW_EXEC=1` | off | Exposes `ue_python_exec` |
| `--bridge-url <url>` | `UEMCP_BRIDGE_URL` | discovery | Bridge endpoint override |
| `--bridge-token <token>` | `UEMCP_BRIDGE_TOKEN` | discovery | Bridge token override |
| `--project <dir>` | `UEMCP_PROJECT` | discovery | Project directory hint |
| `--auth-token <token>` | - | none | Requires a token on the HTTP transport |
| `--disable-legacy-sse` | - | off | Disables `/sse` |
| `--session-ttl-ms`, `--session-sweep-ms`, `--max-sessions` | - | - | HTTP session pool tuning |

---

## 7. Safety model

- **Read-only by default.** A write needs both the server policy (`--policy standard` or higher)
  and the bridge gate (`allowWrite`). Console, Python and reflection are separate opt-ins.
- **Audit.** Every call is appended to `<YourProject>/Saved/UEMCP/rpc-requests.jsonl`.
- **Transport security.** The bridge requires a token (32 random bytes, constant-time compare),
  binds to loopback only and validates the `Host` and `Origin` headers.
- **Rate limiting and queueing.** 30 requests/s with a burst of 30; game-thread queue depth 64;
  rejections happen before a job is queued, so a rejected call never causes an editor side effect.
- **Honesty.** Unsupported operations return explicit errors or reason codes - never a silent
  empty success. Without the optional C++ module the affected actions report
  `CAPABILITY_UNAVAILABLE`.

---

## 8. What the agent can do (29 MCP tools / 30 RPC methods)

| Tool | Purpose |
| --- | --- |
| `ue_editor_status` | Editor, current level, selection, viewport camera, capabilities and policy overview |
| `ue_actor_query` | Query actors by class / name / tag / folder, paginated |
| `ue_actor_edit` | Batch spawn / delete / transform / duplicate / select, controlled property edits (transactions, rollback, dry run) |
| `ue_level_control` | Inspect the current level and dirty packages; open / save / create levels |
| `ue_asset_search` | Search assets by path / name / class; dependencies and reverse references |
| `ue_asset_detail` | Structured read-only asset metadata (class, package, size, readable properties, optional dependency lists) |
| `ue_asset_manage` | Asset pipeline: create / import / rename / move / copy / delete / save with existence pre-checks |
| `ue_material_params` | Read material and instance parameters; set instance parameters; create instances |
| `ue_material_graph` | Material node-graph introspection (nodes / pins) and validated pin connection |
| `ue_blueprint` | Blueprint structure inspection and compile |
| `ue_blueprint_edit` | Whitelisted blueprint graph-node editing (add / connect / disconnect / delete) behind a double gate |
| `ue_umg_control` | WidgetBlueprint asset lifecycle and widget-tree editing |
| `ue_umg_runtime` | Refresh or spawn widgets that are already on screen during PIE |
| `ue_pie_control` | Start / stop / restart / status for a real PIE session |
| `ue_input` | Inject keys and mouse input into a running PIE session; read-only input-target diagnostics |
| `ue_runtime_query` | Read live PIE state: actors, actor state, widgets, widget tree, animation |
| `ue_viewport_capture` | Capture the level viewport or the real PIE frame (including UMG) to PNG/JPEG with hash and stats |
| `ue_animation_inspect` | AnimSequence / Skeleton / BlendSpace / AnimMontage metadata |
| `ue_animation_blueprint` | AnimBlueprint introspection (target skeleton, AnimGraph nodes, state machines, variables) |
| `ue_project_check` | Pre-packaging readiness checks (default map, game mode, cook directories, static lights) |
| `ue_project_settings` | Read project configuration; write allow-listed scalar keys and arrays with read-back |
| `ue_set_property` | Safe primitive property writes with type validation and read-back |
| `ue_log_query` | Search the editor log by regex / verbosity / time window |
| `ue_event_wait` | Bounded wait for a log marker (never a silent timeout) |
| `ue_policy_explain` | Lists which tools the current policy exposes and why |
| `ue_reflect` | List callable functions on an object or actor (reflection gate) |
| `ue_call_function` | Call any `BlueprintCallable` function by name (reflection gate + write gate) |
| `ue_console_command` | Run allow-listed console commands (hidden by default) |
| `ue_python_exec` | Run Python on the editor game thread (hidden by default) |

---

## 9. Optional C++ module `UEMCPRuntime`

The Python core works on its own. The optional editor module adds the engine entry points that
UE Python does not expose:

- PIE viewport capture of the real displayed frame, including the UMG overlay;
- key / mouse injection and input-target diagnostics;
- live runtime queries (actors, widgets, widget tree, animation state);
- UMG widget-tree editing and runtime widget refresh;
- material graph introspection and validated pin connection;
- blueprint graph-node editing;
- console output capture and protected asset/animation fields.

When the module is missing, the affected actions return `CAPABILITY_UNAVAILABLE` with a reason
code; asset-level work stays pure Python.

---

## 10. Known limitations

- Editor process only: no packaged-game runtime, no offline `.uasset` parsing.
- No actor editing while PIE is running (stop PIE first).
- Material node creation / deletion is not supported (introspection and connect are).
- AnimBlueprint graph editing is read-only.
- Blueprint node editing is limited to whitelisted node types
  (knot / comment / variable get / variable set / call function / event).
- No asset export, no Slate UI automation, no Sequencer or Niagara editing, no remote
  multiplayer services.

---

## 11. Troubleshooting

1. **A backup folder can shadow the new plugin.** Every directory under `Plugins/` that
   contains a `.uplugin` file is scanned. If you keep an upgrade backup, rename its descriptor
   (for example `UEMCPBridge.uplugin.bak`) or move the backup out of `Plugins/`. A log line
   saying `second location will be ignored` means the editor may still be running the old code.
2. **Verify which build is loaded.** Compare `buildHash` and `sourcePath` in
   `GET /health`, not just `pluginVersion`.
3. **Configuration changes need a restart.** `bridge-settings.json` is read once at startup.
4. **Two Python bindings that mislead:**
   `unreal.GameplayStatics.project_world_to_screen` returns a `Vector2D`, not a
   `(bool, Vector2D)` tuple; and the usable `TraceTypeQuery` enum members do not match the C++
   trace channel names - print the actual members before relying on them.

---

## 12. Source, documentation and issues

- Repository: <https://github.com/KyuuKyuuStone/UEMCP-OpenSource>
- Releases (plugin packages per engine version, MCP server tarball, checksums):
  <https://github.com/KyuuKyuuStone/UEMCP-OpenSource/releases>
- Issues: <https://github.com/KyuuKyuuStone/UEMCP-OpenSource/issues>
