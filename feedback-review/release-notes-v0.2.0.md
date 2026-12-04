# UEMCP v0.2.0

**Client-agnostic MCP bridge for the Unreal Engine 5.4 / 5.7 editor.** 29 tools / 30 RPC methods.
Live-verified on UE 5.4.4 and UE 5.7.4 (disposable projects, full E2E loop on both).

Since v0.1.6 this release closes four rounds of field feedback from real game-making tasks
(Snake3D, Fighter2D, D3RCFPS, RGB_3D_GAME): the runtime-verification loop, animation reads,
blueprint node editing, the asset pipeline, runtime UMG refresh, and a set of determinism /
honesty fixes. Every unsupported operation reports an error or a reason code — never a silent
empty success.

## Highlights

- **PIE runtime verification loop**: real PIE start/stop (`ue_pie_control`), key/mouse injection
  (`ue_input`, now with an input-target `context` diagnostic and a delivered-not-consumed warning),
  live runtime queries (`ue_runtime_query`: actors / widgets / animation incl. live state-machine
  states), and `ue_viewport_capture target=pie` returning the **actual displayed game frame
  including UMG** (fixes the black-frame defect). `strictSize` opts into hard size errors.
- **Animation reads**: `ue_animation_inspect` (AnimSequence / Skeleton / BlendSpace / AnimMontage)
  and `ue_animation_blueprint` (AnimGraph nodes + state machines); protected fields carry reason
  codes when the optional C++ module is absent.
- **Blueprint node editing**: `ue_blueprint_edit` (whitelisted node types, connect/disconnect,
  delete) with C++ transactions + pointer validation; `allowWrite` + `confirm` double gate;
  no auto-compile/auto-save.
- **Asset pipeline**: `ue_asset_manage` (create / import / rename / move / copy / delete / save)
  with existence pre-checks (no modal overwrite dialog blocking the game thread);
  `ue_asset_detail` structured read-only metadata.
- **UMG both sides**: `ue_umg_control` asset lifecycle + widget-tree editing; `ue_umg_runtime`
  live refresh / spawn of displayed widgets during PIE.
- **Safe configuration writes**: `ue_project_settings` (whitelisted scalar keys + UE array keys
  such as `DirectoriesToAlwaysCook`, normalized read-back), `ue_set_property` (primitive
  UPROPERTY writes with type validation + read-back).
- **Observability**: `ue_console_command captureOutput` (synchronous output capture),
  `ue_event_wait` (bounded log-marker wait with TIMEOUT reason), `ue_log_query` level filtering,
  `ue_project_check` pre-pack readiness (correct UE array-ini parsing).
- **Safety & honesty**: default-off gates on both sides (`read-only` server policy × bridge
  `allowWrite/allowExec/allowConsole/allowReflection`), audit log, rate limits with retry hints,
  atomic batch rollback, Niagara save guard, modal-dialog pre-checks, reason codes everywhere.

## Packages

| Asset | Contents |
| --- | --- |
| `UEMCPBridge-5.4.zip` | UE 5.4 plugin (Python core + UEMCPRuntime C++ source, self-checks, AI usage guide) |
| `UEMCPBridge-5.7.zip` | UE 5.7 plugin (same manifest) |
| `uemcp-server-0.2.0.tgz` | MCP server (Node ≥ 20, offline bundle; stdio / Streamable HTTP / legacy SSE) |
| `SHA256SUMS.txt` | Checksums for the three packages |

The optional `UEMCPRuntime` C++ module compiles on first editor load (needs the matching engine's
C++ toolchain); without it the affected actions degrade to `CAPABILITY_UNAVAILABLE` while
asset-level operations stay pure Python.

## Verification

- Offline: 41 Python self-checks, 96 TypeScript tests, 90/90 server smoke, README/guide table guards.
- Live: disposable UE 5.7.4 and UE 5.4.4 projects — per-round capability suites plus a full
  end-to-end loop (status → spawn → save → PIE → input → runtime query → capture → stop),
  editor alive throughout.

## Links

- Source & issues: https://github.com/KyuuKyuuStone/UEMCP-OpenSource
- AI agent guide: `UEMCPBridge/AI-USAGE-GUIDE.md` (inside the plugin packages)
- License: MIT (project code only; Unreal Engine and user assets are not covered)