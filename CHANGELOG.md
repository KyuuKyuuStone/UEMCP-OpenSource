# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.0] - 2026-12-02

Driven by the Fighter2D field report (`06-Fighter2D实战问题与插件优化.md`): the bottleneck was the runtime-verification loop (black PIE screenshots, empty stdout, unreadable runtime state) and silent material/asset API failures.

### Added

- **PIE-native viewport capture (P0)**: `UEMCPRuntimeLibrary::CapturePIEViewport` captures the PIE viewport's Slate widget (`GEditor->GetPIEViewport()` → `FSlateApplication::TakeScreenshot`), i.e. the actual displayed game frame **including the UMG overlay**; `viewport.capture target=pie` prefers it (fixes the all-black/blank frame), reports the native size and a `PIE_NATIVE_BACKBUFFER` warning, and falls back to `ReadPixels` / the legacy automation path when the widget or C++ module is unavailable. Verified on a live UE 5.4.4 editor: the capture matches the visible PIE menu (scene + UMG).
- **PIE-aware runtime queries (P1)**: new `runtime.query` RPC / `ue_runtime_query` tool with actions `actors` / `actor_state` / `widgets` / `widget_tree`, backed by new C++ helpers (`QueryRuntimeActors`, `GetRuntimeActorState`, `ListRuntimeWidgets`, `GetRuntimeWidgetTree`). Reads live PlayWorld actors/components/UMG so runtime bugs no longer require the "C++ UE_LOG → package → read packaged log" loop. Read-only; `CAPABILITY_UNAVAILABLE` without the C++ module, `PIE_NOT_RUNNING` outside PIE.
- **Material graph introspection + validated connect (P1)**: new `material.graph` RPC / `ue_material_graph` tool with actions `nodes` / `pins` / `connect`. C++ helpers (`GetMaterialExpressions`, `GetMaterialExpressionByName`, `GetExpressionInputPins`, `GetExpressionOutputPins`) read the protected `Expressions` array and pin names; `connect` raises on an unknown pin instead of the engine's silent `False` (the "UVs" vs "UV" sprite-sheet bug). `connect` is a write action.
- **`uemcp` helper module injected into `python.exec` (P1)**: `load_or_create_asset` (idempotent — never `None` for an existing/in-memory asset), `save_asset` (accepts a path or UObject, always uses the `EditorAssetSubsystem` instance), `delete_asset` / `purge` (delete + best-effort GC), and `material_expressions` / `expression_pins` / `connect` (readable graph + validated connect). Degrades gracefully without the C++ module.
- New offline self-check `Tests/test_020_fixes.py` (23 total).

### Changed

- **python.exec stdout reliability (P0)**: a `print` replacement is injected into the exec globals so multi-line output is captured deterministically regardless of how UE wires `sys.stdout`; `eval` + import now returns an actionable hint (use `exec`); a `NO_OUTPUT` warning is emitted when neither stdout nor a result is produced.
- **Console whitelist transparency (P2)**: `COMMAND_NOT_ALLOWED` details now carry `reason`, the full `allowlist`, `permanentlyDenied` and a hint; `LiveCoding.Compile` is allowlisted by default (`livecoding` prefix) so C++ hot-reload no longer requires killing the editor.
- Version bump 0.1.8 → 0.2.0: `settings.PLUGIN_VERSION`, `.uplugin VersionName`/`Version` (6), plugin README title, `SERVER_VERSION`, `packages/server/package.json`. Tool catalog 18 → 20 (`ue_material_graph`, `ue_runtime_query`); RPC methods 19 → 21.
- Tool-description guardrails: `ue_python_exec` documents eval/exec, reliable print, the `uemcp` helpers and PIE editor-world=None; `ue_viewport_capture` documents the PIE-native backbuffer path; `ue_material_graph` documents the `UVs` pin name.

### Fixed

- PIE `viewport.capture` returning `uniqueColors=1, isBlack=true` while the OS screenshot was correct.
- `python.exec` multi-line scripts returning `stdout:""`.
- `create_asset` returning `None` for already-existing assets (now load-or-create via `uemcp`).
- Material `connect_material_expressions` failing silently on a wrong pin name.

### Fixed (UE 5.7 field feedback, D3RCFPS)

- **PIE capture composites the game layer**: `CapturePIEViewport` now screenshots the `SGameLayerManager` widget (common parent of scene slot + UMG player canvas), falling back to a hosting-window crop, the viewport widget, then `ReadPixels`. Returns `captureMethod` + `containsUMG` so callers never assume a complete frame. Verified on 5.7: capture matches the OS-visible frame; a "missing HUD" that also absent from OS screenshots is a game-side `AddToViewport` issue, not a capture defect (documented in AI-USAGE-GUIDE).
- **UMG tree editing**: `className` accepts short names (`TextBlock`) via `ResolveWidgetClass`; failures classified (`INVALID_ARGUMENT` bad class / missing parent, `ALREADY_EXISTS` duplicate) instead of one opaque `EXECUTION_ERROR`; tree actions read the editor-authoring `UWidgetBlueprint::WidgetTree` (no silent empty tree on saved assets); `describe.generatedClass` falls back to the C++ module with a warning instead of null. (Round 1 auto-compiled on `create`; round 2 removed that — see below.)
- **UE 5.7 deprecation cleanup**: `FInputKeyParams`→`FInputKeyEventArgs` (5.6+), `GetInputsView`→`FExpressionInputIterator` (5.5+), version-guarded so 5.4 still compiles; 5.7 build now warning-free.
- **Docs synced to 0.2.0**: plugin README (C++ module, 20 tools, version), COMPAT-UE57, root README, README-DEV, HANDOFF; AI-USAGE-GUIDE is the authoritative onboarding doc.
- **Stale discovery**: startup `cleanup_stale` removes dead-pid `bridge.json`; guide tells direct-RPC consumers to pid/port-check.
- **Dynamic capability text**: `blueprint.query` node-edit rejection reports the actual engine version and distinguishes engine-API limitation from missing C++ module.
- **429 backoff**: MCP server retries `RATE_LIMITED` with bounded exponential backoff honouring `retryAfterMs` (safe: rejection precedes enqueue).

### Fixed (UE 5.7 field feedback round 2, D3RCFPS — `UEMCP-0.2.0-修复验证与游戏交付.md`)

Round 1 fixes confirmed working by the field AI (game 《落日镇：最后防线》 delivered + PIE loop closed). Round 2 addresses the newly reported crashes and contract gaps:

- **[P0] UMG `create` no longer auto-compiles**: compiling a freshly created WBP inside a heavy scene (many actors / pending transactions) crashed the editor on 5.7. `create` now returns `compiled:false` + a `CREATE_NOT_COMPILED` warning; tree editing/listing reads `UWidgetBlueprint::WidgetTree` directly (needs no compiled class). Call `action:compile` explicitly, ideally before heavy scene work.
- **[P0] Niagara save guardrail**: `python.exec`-spawned NiagaraActor + `level.control save_current` crashed the editor (engine-side). `save_current` now detects Niagara actors in the world and gates the save behind `confirm:true` (`CONFIRMATION_REQUIRED` + `niagaraActors`); a confirmed save proceeds with a `NIAGARA_SAVE_RISK` warning. `save_all` carries the same warning. Safe path documented: spawn Niagara at runtime from C++ instead of persisting it.
- **[P1] UMG saved-asset tree read/write consistency**: `GetWidgetTree()` now prefers the editor-authoring `WB->WidgetTree` over `GeneratedClass->GetWidgetTreeArchetype()` (empty on freshly loaded/uncompiled assets); `GetWidgetTreeState` reports `ok` when the editor tree exists. `AddWidget` with an empty parent refuses to overwrite an existing root (`root_exists`), mirrored by a Python-side pre-check.
- **[P1] Material `set` false-error**: UE 5.7 setters can return `False` even when the value was applied. `_apply_parameters` now verifies by read-back (`_value_matches`): applied → success + `SET_RETURNED_FALSE_BUT_APPLIED` warning; genuine failure → `EXECUTION_ERROR`.
- **[P1] `actor.edit atomic` truthful rollback**: `ScopedEditorTransaction.cancel()` does not undo spawns on 5.7, so rollback explicitly destroys this batch's spawned actors (`_destroy_spawned`); `rolledBack` reflects reality (`ROLLBACK_INCOMPLETE` + `rolledBack:false` when any survive).
- **[P2] PIE capture size/target honesty**: native capture reports the actual Slate viewport size with a `SIZE_MISMATCH` warning when it differs from the request, and a `pieWorldPath` identifying the captured PIE world (empty-level PIE can otherwise grab the editor viewport).
- **[P2] `editor.status` PIE level**: the `level` section falls back to the play world when the editor world is None during PIE, flagging `isPieWorld:true` with the real path instead of empty strings.
- **[P3] `log.query` level-word hint**: a whole-line `pattern` containing level words (e.g. `Error|Warning`) now returns a `PATTERN_MATCHES_LEVEL_WORDS` warning pointing at the structured `levels` filter (which already classifies verbosity correctly).
- **Docs**: root README feature tables completed to 20 tools (added `ue_material_graph` / `ue_runtime_query` / `ue_input` / `ue_project_check`), material-graph capability claim corrected (introspection + connect supported; node create/delete not), status/release version clarified (source/Desktop 0.2.0 vs last published Release v0.1.6), optional C++ module noted; plugin README script table + counts synced to 24; AI-USAGE-GUIDE round-2 pitfalls added.
- New offline self-check `Tests/test_020_round2.py` (24 total).

### Fixed (UE 5.7 field feedback round 3, WorkBuddy 20-tool audit — Batch 1)

Round-1/2 fixes confirmed passed by the field AI. Round 3 shifts to capability gaps + engineering quality; Batch 1 lands the deterministic defects and consistency work (see `feedback-review/0.2.0-第三轮改进路线图.md`):

- **[P0-2] `blueprint.query` graphName consistency**: the displayed `graphs` list included name-discovered graphs (AnimGraph via `find_graph`) but `graphName` selection only used the protected `events+functions+macros` lists, so `graphName:"AnimGraph"` returned `GRAPH_NOT_FOUND`. Refactored to a single source `_collect_graphs` feeding both display and selection; `graphName` also falls back to `find_graph` directly, and `GRAPH_NOT_FOUND` now carries `availableGraphs`. "Listed == queryable by name" holds.
- **[P1-4] `capabilities.blueprintNodeRead` honesty**: the flag was set True whenever `_read_nodes` did not throw, even on an empty/protected read (AnimGraph `nodes=[]`). Now True only when nodes were actually read; an empty read (returned `[]` OR raised) sets False + `nodeCount=0` + `nodesUnavailable=NODES_PROTECTED_IN_ENGINE_PYTHON`.
- **[P2-11] stale discovery sweep**: `cleanup_stale` only handled the current project; other projects' dead `bridges/<hash>.json` entries were never retired. New `cleanup_stale_bridges()` scans all entries at startup and removes provably-dead owners (conservative: live/undeterminable owners untouched), plus `editor.status` `instances` section listing live bridges (`discovery.list_instances`).
- **[P2-14] doc drift guard**: `check_readme_tables.py` now also validates the root README CN/EN feature tables and claimed tool count against the single-source `TOOL_NAMES` catalog, so the "16 vs 20 tools" drift is caught automatically.
- New offline self-checks `Tests/test_blueprint_graphs.py` + `Tests/test_stale_bridges.py` (26 total).
- Verified live on UE 5.7.4 against a real AnimBlueprint: graphs listed are queryable by name, empty AnimGraph read is honest (flag False + reason), `instances` lists the editor.
- Deferred to Batch 2 (bundled with animation C++ work): P2-12 capture window/viewport identifier. P0-1 animation read subsystem and the larger roadmap items remain planned, not implemented.

### Added (UE 5.7 field feedback round 3 — Batch 2: animation read subsystem)

Batch 2 lands the P0-1 animation capability gap (the field AI could not read animation assets or live anim state from Python) plus the deferred P2-12 capture identifier. Design follows `feedback-review/0.2.0-第三轮改进路线图.md` §3.

- **[P0-1] `animation.inspect` RPC / `ue_animation_inspect` tool**: read-only introspection of AnimSequence / Skeleton / BlendSpace / AnimMontage. Python-reachable fields (`playLength`, `skeleton`) are read directly; protected metadata is filled by new C++ helpers (`GetAnimSequenceInfo` via `IAnimationDataModel`, `GetAnimNotifies`, `GetSkeletonBoneTree`, `GetBlendSpaceInfo`, `GetMontageInfo`): `numFrames` / `frameRate` / `boneTrackCount` / `floatCurveCount` / `notifyCount` / `rootMotion` / notifies (time/name/class), skeleton bone tree (index/name/parentIndex), blend axes + samples, montage sections + slots. Without the C++ module the Python fields still return and everything else carries an `unavailable` reason code (`CPP_MODULE_UNAVAILABLE` / `ANIM_DATA_MODEL_UNAVAILABLE`) + `ANIM_METADATA_PARTIAL` warning — never a silent empty success. Unsupported classes raise `UNSUPPORTED_ANIM_CLASS`.
- **[P0-1] `animation.blueprint` RPC / `ue_animation_blueprint` tool**: read-only AnimBlueprint introspection — `targetSkeleton` (Python) plus AnimGraph node list (`GetAnimGraphNodes`) and state-machine states (`GetAnimStateMachines`, reading `UAnimGraphNode_StateMachineBase::EditorStateMachineGraph` → `UAnimStateNode::GetStateName`). `include` selects skeleton/nodes/stateMachines/variables. `variables` are protected in engine Python and reported with `NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON` rather than a hollow empty list; missing graph/module carries `ANIM_GRAPH_NOT_FOUND` / `CPP_MODULE_UNAVAILABLE`. Non-AnimBlueprint assets raise `NOT_AN_ANIM_BLUEPRINT`.
- **[P0-1] `runtime.query` action `animation`**: reads each SkeletalMeshComponent's live `UAnimInstance` via the new C++ `GetRuntimeAnimState` — AnimInstance class, current montage (path + `Montage_GetPosition` + `Montage_GetPlayRate` + `Montage_GetCurrentSection`), active attribute curves (`GetActiveCurveNames` + `GetCurveValue`), and the live state-machine state per machine index (`GetCurrentStateName`, the field Python cannot read). Requires `actorName` + a running PIE (`PIE_NOT_RUNNING` / `ACTOR_NOT_FOUND` otherwise). Diagnoses "character stuck in Idle / anim not switching" inside the editor.
- **[P2-12] PIE capture window identifier**: `viewport.capture target=pie` now returns `captureTarget` (`viewport=WxH;title=<window title>`) from the new C++ `GetPIEViewportIdentity`, so a caller with several editors open can confirm which PIE window was grabbed. Degrades to an empty string when the helper is absent.
- New C++ animation helpers compile clean on UE 5.7 (AnimGraph editor module dependency added; `EAnimCurveType` / `AnimNotifyState` complete-type includes). New error codes `UNSUPPORTED_ANIM_CLASS` (-32045) / `NOT_AN_ANIM_BLUEPRINT` (-32046) registered on both bridge and TS sides.
- **[Safety] `GetRuntimeAnimState` crash fix (live-caught on 5.7)**: the first version probed `GetCurrentStateName(0..15)` blindly and crashed the editor (`EXCEPTION_ACCESS_VIOLATION`) on a real character — the engine reverse-indexes `AnimNodeProperties` (every anim node, not just state machines) and only `checkSlow`-validates the struct type, so a non-state-machine node was reinterpreted as `FAnimNode_StateMachine`. Now enumerates only real `FAnimNode_StateMachine` properties via `IAnimClassInterface::GetAnimNodeProperties` and derives each `MachineIndex` from the same array before calling. Re-verified live: `D3RCCharacter_0` + 5 enemies return the live state (`Idle/Run`) with the bridge pid unchanged. Offline stubs cannot catch this class of engine-internal crash — real-editor verification is mandatory.
- Tool catalog 20 → 22 (`ue_animation_inspect`, `ue_animation_blueprint`); RPC methods 21 → 23. New offline self-checks `Tests/test_animation.py` + `Tests/test_pie_capture_identity.py` (28 total); TS suite 82 → 86.
- Docs synced: root README CN/EN feature tables (22 tools), plugin README §5/§10.2 + counts (23 methods / 28 scripts), AI-USAGE-GUIDE §3 catalog + §4.1 animation diagnostic flow + §6 error codes.
- Verified live on UE 5.7.4 (`Tools/verify_batch2.py` + `verify_batch2_runtime.py`): AnimSequence frames/rate/boneTracks/notifies, Skeleton bone tree, AnimBlueprint AnimGraph nodes + state machines (`Default:[Idle/Run,JumpStart,JumpLoop,JumpEnd]`), unsupported-class rejection, PIE runtime anim state + curves, and P2-12 `captureTarget`. **UE 5.4.4 verified 2026-12-03** (engine drive remounted; disposable `UEMCPVerify54` project): UEMCPRuntime compiles clean with the version guards, and the live smoke reads AnimSequence frames/rate, Skeleton bone tree, AnimGraph nodes + state machines, and the live state-machine state (`Cube_StateMachine → Static`) through the crash-fixed `GetCurrentStateName` path — editor alive throughout.

### Added (UE 5.7 field feedback round 3 — Batch 3: generic read / safe write)

Batch 3 reduces the need to bypass the plugin with raw `python.exec`, adding bounded read/write endpoints. All live-verified on a disposable UE 5.7 project (`UEMCPVerify`), never on the field AI's game assets.

- **[P1-5] `asset.detail` RPC / `ue_asset_detail` tool**: structured read-only metadata for any asset — identity (class/classPath/packageName), `diskSize`, readable properties (`name:PropertyClass:value` via the new C++ `GetAssetProperties`, pure `ExportTextItem_InContainer` memory read, never invokes functions), and optional dependency/referencer lists. Without the C++ module, properties carry `CPP_MODULE_UNAVAILABLE` + `ASSET_DETAIL_PARTIAL` (never a silent empty success); missing asset → `ASSET_NOT_FOUND`.
- **[P1-8] `project.settings` RPC / `ue_project_settings` tool**: `read` returns ini config groups (GameMapsSettings/CookerSettings/RendererSettings/InputSettings/CollisionProfile/ProjectSettings) + `writableKeys`; `set` writes only whitelisted scalar keys with read-back verification, rejecting anything else with `INVALID_ARGUMENT` + the available keys. Pure ini editing — no generic reflection. Read-only narrows to `read`.
- **[P1-8] `object.set_property` RPC / `ue_set_property` tool**: safe primitive UPROPERTY write (bool/int/float/string/name/enum/byte) via the new C++ `SetObjectProperty` (`ImportText_Direct` type validation + read-back). Object/struct/array properties are rejected (`INVALID_ARGUMENT`) for crash safety; deprecated/transient/disable-edit properties rejected. The low-risk alternative to `object.call`; needs `allowWrite` + the C++ module; not registered under read-only.
- **[P2-13] `level.control` actions `snapshot` / `restore`**: recoverable disk checkpoint — `snapshot` saves the current level and copies its `.umap` to `Saved/UEMCP/snapshots/`; `restore` copies a snapshot back and reloads. Lets callers checkpoint before risky bulk writes.
- **[P2-12 finish] `viewport.capture` custom `path` + real image data**: `path` (must be under `Saved/`, `.png/.jpg/.jpeg`) writes to a caller-chosen file; `returnMode=image` inlines the bytes as `base64Data` (≤8MiB) so direct callers get real image data, not just a path.
- **[P2-14] single-source doc generator**: `Tests/check_readme_tables.py --generate` rewrites the code-derived facts (plugin README §5 method table / §10.2 script table / quoted counts, root README CN/EN tool-count headings) from `settings.PLUGIN_VERSION` / `rpc.HANDLERS` / `Tests/` disk / `TOOL_NAMES`. Idempotent; the default verify mode still guards drift.
- Tool catalog 22 → 25 (`ue_asset_detail`, `ue_project_settings`, `ue_set_property`); RPC methods 23 → 26. New offline self-checks `test_asset_detail.py` / `test_project_settings.py` / `test_set_property.py` / `test_level_snapshot.py` (32 total); TS suite 86 → 89.
- Verified live on UE 5.7.4 (`Tools/verify_batch3.py`, 26/26): asset.detail properties + relations + not-found, project.settings read/set/reject/restore, set_property primitive write + read-back + unsupported rejection, level snapshot/restore, capture custom path + base64 + outside-Saved rejection.

### Added (UE 5.7 field feedback round 3 — Batch 4: logic editing / asset pipeline / runtime refresh / events)

Batch 4 opens the larger roadmap capabilities. Each is bounded and crash-safe per the P0-3 conclusion; all live-verified on the disposable UE 5.7 project.

- **[P0-3] crash root-cause conclusion** (`feedback-review/P0-3-崩溃根因结论.md`): live reproduction matrix on a disposable project shows empty NiagaraActor / empty NiagaraSystem / Blueprint create+compile / WBP create+compile are all **safe** — the field crashes are content/state-specific (a *populated* Niagara GPU-sim system's render-state lifecycle), not a universal "Python creates UObject → crash" defect. The Niagara save guardrail fires `CONFIRMATION_REQUIRED` live (editor survives). Conclusion constrains P1-6's safe implementation path.
- **[P1-7] `asset.manage` RPC / `ue_asset_manage` tool**: whitelist `create` (material/material_instance/niagara_system/sound_cue/curve_float/data_asset/blueprint/widget_blueprint), `import` (FBX/PNG/JPG/WAV/OGG/TGA/BMP/EXR via AssetImportTask), `rename`/`move`/`copy`/`delete`/`save` (EditorAssetLibrary). Blueprint-ish creations are not auto-compiled (`CREATE_NOT_COMPILED`); delete needs `confirm`; empty import carries a reason code. **Modal-dialog hardening**: create pre-checks existence and raises `CONFLICT` before `create_asset` can pop the engine's "overwrite?" dialog (which blocks the game thread → `BRIDGE_TIMEOUT`); the same pre-check was added to `umg.control create` (`material.params create_instance` already had it).
- **[P1-6] `blueprint.edit` RPC / `ue_blueprint_edit` tool** (the master gate for AI logic editing): `add_node` (knot/comment/variable_get/variable_set/call_function/event), `connect`/`disconnect` pins, `delete_node`. New C++ helpers (`AddBlueprintNode`/`ConnectBlueprintPins`/`DisconnectBlueprintPins`/`DeleteBlueprintNode`) wrap every mutation in `FScopedTransaction` + `Modify()`, validate every node/pin pointer before use (no blind indexing), and mark the blueprint structurally modified. Needs `allowWrite` + `confirm`, a loaded blueprint and the C++ module; edits are not auto-compiled/auto-saved (`BLUEPRINT_EDIT_NOT_COMPILED`). `blueprint.query` stays read-only and its old edit-action rejection now points at `blueprint.edit`.
- **[P1-9] `umg.runtime` RPC / `ue_umg_runtime` tool**: runtime refresh of already-displayed widgets — `list` live UUserWidgets, `get_text`/`set_text` on a TextBlock child, `spawn` a widget into the PIE viewport (new C++ `SetRuntimeWidgetText`/`GetRuntimeWidgetText`/`SpawnRuntimeWidget`). Needs a running PIE + the C++ module; `set_text`/`spawn` need `allowWrite`; read-only narrows to `list`/`get_text`. Changes are not persisted. Honest boundary: persistent data/event bindings are runtime gameplay logic and belong in C++/Blueprint, not the bridge.
- **[P1-10] `event.wait_for` RPC / `ue_event_wait` tool** (bounded event/completion surface): poll the log from its current end for a `marker` regex until found or `timeoutMs` (≤30000); returns `found:true` + line or `found:false` + `reason:TIMEOUT` (never silent). Pure file I/O on the HTTP thread (uses `server.project_dir`, never calls game-thread unreal API), so it never blocks PIE. Structured results already carry `meta.requestId` for correlation. The full read/test/write policy-tier refactor is **deferred** to preserve the default-off red lines (documented design, policy model unchanged).
- Tool catalog 25 → 29 (`ue_asset_manage`, `ue_blueprint_edit`, `ue_umg_runtime`, `ue_event_wait`); RPC methods 26 → 30. New offline self-checks `test_asset_manage.py` / `test_blueprint_edit.py` / `test_umg_runtime.py` / `test_events.py` (36 total); TS suite 89 → 93.
- Verified live on UE 5.7.4: `verify_asset_manage.py` (14/14), `verify_blueprint_edit.py` (20/20, editor alive through add/connect/disconnect/delete/compile), `verify_umg_runtime.py` (16/16, spawn into PIE + live text refresh read-back), `verify_event_wait.py` (5/5, found + timeout reason). **UE 5.4.4 verified 2026-12-03** (disposable `UEMCPVerify54`): `verify_54_smoke.py` 14/14 (asset.detail properties, asset.manage create + CONFLICT pre-check, blueprint.edit add_node knot/call_function + delete + compile, object.set_property write/read-back + object-property rejection, event.wait_for TIMEOUT reason) and `verify_54_anim_umg.py` 30/30 (animation reads + live state machine, umg.runtime spawn/set_text/get_text/list in PIE, PIE capture) — editor alive throughout, no 5.4-specific fixes needed.

### Added (UE 5.7 field feedback round 4 — RGB_3D_GAME, 2026-12-04)

Source: `UEMCP_0.2.0_问题与改进建议.txt` (RGB_3D_GAME, UE 5.7.4). All 10 reported items verified against code before fixing; roadmap at `feedback-review/0.2.0-第四轮改进路线图.md`. Tool catalog stays 29 / RPC 30 (all changes extend existing methods).

- **[P1-3/P2-10] Input-target diagnostics**: new C++ `GetInputContext` (pie/targetWorld/playerController+Class/pawn+Class/foreground/viewportWindow/keyboardFocusedWidget/viewportFocused/mouseCaptureMode); `input.inject` gains read-only `action=context` (no allowWrite needed on the bridge side) and every actuation returns a `context` snapshot + `INPUT_DELIVERY_NOT_CONSUMPTION` warning. Honest boundary: the engine does not report gameplay input consumption, so no `inputConsumed` field is fabricated — verify response with runtime.query / viewport.capture.
- **[P1-7] Console output capture**: new C++ `ExecConsoleWithCapture` (scoped `FOutputDevice` tee on GLog — the normal log keeps everything); `console.command captureOutput:true` returns parsed synchronous output (`output:[{category,verbosity,message}]`, `outputAvailable:true`) + `CONSOLE_OUTPUT_SYNC_ONLY`; without the module it stays honest fire-and-forget (`OUTPUT_CAPTURE_UNSUPPORTED`). Async output remains log.query / event.wait_for territory.
- **[P1-8] Array config whitelist**: `project.settings` gains `array_add`/`array_remove` for `CookerSettings.DirectoriesToAlwaysCook` (`(Path="...")` format validated, idempotent append with `alreadyPresent`, local-line removal or `-` tombstone, normalized read-back); `read` exposes `arrayWritableKeys`.
- **[P2-6] Strict capture size**: `viewport.capture strictSize:true` turns a native PIE size mismatch into a `SIZE_MISMATCH` error (-32047/409, registered bridge+TS) with requested/actual dimensions in details; default behavior (warning + actual width/height) unchanged.
- **[P2-9] PIE world helpers**: `uemcp.pie_world()` / `uemcp.editor_world()` injected into `python.exec` (the `get_game_world()` accessor works during PIE where `get_editor_world()` returns None); read-only intent, degrade to None on failure.
- **[E2E] `Tests/e2e_regression.py`**: full live loop status→spawn→save→PIE→input(context+key)→runtime.query→capture→stop→cleanup→alive; `E2E_SKIP` exit 0 without a live bridge (offline-safe).
- New offline self-checks: `test_input_context.py`, `test_console_capture.py`, `test_settings_arrays.py`, `test_strict_size_pie_world.py` (41 total); TS suite 96 (new `cli-docs.test.mjs`).
- **Live-caught fixes during round-4 verification**: `import uemcp` raised ModuleNotFoundError (helpers were only scope-injected) — `python.exec` now also registers `sys.modules["uemcp"]`; 5.7 compile fixes: private `MouseCaptureMode` → public `GetMouseCaptureMode()`, `::ToString(ELogVerbosity::Type)` for verbosity, `UWorld::Exec(World, ...)` signature, `ApplicationCore` module dependency for `IsThisApplicationForeground`.
- **Verified live on BOTH engines (2026-12-04)**: disposable UEMCPVerify (5.7.4) and UEMCPVerify54 (5.4.4) each ran `verify_r4.py` 27/27 (console capture real output, array settings + project.check no false positive, input context real focus/controller fields, delivery warning, strictSize real SIZE_MISMATCH error, pie_world live/None) and `e2e_regression.py` 11/11 (full loop incl. level save + PIE + capture); editor alive throughout. Offline 41 Python + 96 TS green.

### Fixed (UE 5.7 field feedback round 4 — RGB_3D_GAME)

- **[P0-1] Documented server flag that does not exist**: AI-USAGE-GUIDE §2 showed `--allow-write` (a test mock-bridge flag) — real servers failed with `Unknown option`. Corrected to `--policy full --allow-exec --allow-console` with an explicit note; new `cli-docs.test.mjs` locks every documented server flag against `config.ts KNOWN_ARGS` and smoke-starts the built server with the exact guide flag set.
- **[P1-2] project.check false COOK_BASICSHAPES with UE array ini**: `_read_ini` was last-wins (multiple `+DirectoriesToAlwaysCook` lines overwrote each other) and the cook check matched raw key prefixes (missing `+`). New `_parse_ini` keeps ordered records; `_ini_array_values` applies `+` / `.` / `-` / `!` in file order (including bare `!Key` clear lines); cook checks use the normalized array; `project.settings read` surfaces normalized `arrays`. Locked by `test_project_check_arrays.py` (field repro included).
- **[P2-4] Guide tool table parsed as 28 tools**: combined rows (`ue_actor_query / ue_actor_edit`, `ue_reflect / ue_call_function`) split to one tool per row (29); `check_readme_tables.py` now validates the guide table against the catalog and fails on combined rows.
- **[P2-5] Packaged .uplugin Description pinned a minor engine version**: `pack-bridge.ps1` rewrote Description per engine, failing the shipped `test_uplugin_metadata` on the delivered zip (35/36). Now only `EngineVersion` is injected; Description stays engine-agnostic and packaging fails if it names 5.4/5.7.

## [0.1.7] - 2026-12-01

### Added

- Reflection safety gate (project feedback 2026-12, Datengxia UE 5.7 editor crashes): `allowReflection` defaults to **false** (`settings.py`, env `UEMCP_BRIDGE_ALLOW_REFLECTION` / project JSON `allowReflection` opt-in). `object.call` / `object.reflect` are rejected at the rpc gate with `PERMISSION_DENIED` + `gate=bridge.allowReflection` when disabled. Callers relying on generic reflection must opt in explicitly after upgrading.
- Permanent transient-UObject blacklist in `handlers/objects.py` (`get_static_mesh_description`, `create_static_mesh_description`): blocked even with `allowReflection=true` (`reason=transient_uobject`, `matchedRule=transient:<name>`), closing the delayed access-violation crash path.
- Policy transparency: `policy_snapshot` gains `reflection` (8 keys); `editor.status` `policies` section gains `disabledByPolicy` (method + gate reason list); the TS `ue_editor_status` tool passes bridge-side `reflection` / `disabledByPolicy` through while keeping the server-side policy override (B2).
- Gate-rejection audit trail: request-level JSONL log gains a `gate` field (11 keys), still excluding params / source / token.
- UMG tool `ue_umg_control` / `umg.control` (17 RPC methods, 16 MCP tools): WidgetBlueprint asset lifecycle `list` / `describe` / `create` / `delete` / `compile` / `save`, probe-verified on UE 5.7.4. Write actions gated by `allowWrite`; read-only policy narrows to `list`/`describe`. Widget-tree node editing (`add_widget` etc.) returns `CAPABILITY_UNAVAILABLE` (`umgTreeEdit`) — `widget_tree` / `parent_class` are not exposed to engine Python (live probe evidence); same P2 C++ boundary as blueprint node editing.
- Marketplace plugin icon: `UEMCPBridge/Resources/Icon128.png` (+ 1328 master), 3D owl-on-glass-cube mascot.
- New offline self-check `Tests/test_reflection_gate.py` (21 total).

### Changed

- Version bump 0.1.6 → 0.1.7: `settings.PLUGIN_VERSION`, `.uplugin VersionName`, plugin README title, `SERVER_VERSION`, `packages/server/package.json`.
- Self-check hardening: `test_uplugin_metadata` skips the EngineVersion-absent assertion on stamped release copies; `test_bridge_fixes` rotation assertion polls instead of reading once.

## [0.1.6] - 2026-11-18

### Changed

- Version bump 0.1.5 → 0.1.6: `SERVER_VERSION` (`uemcp/packages/server/src/mcp/buildServer.ts`, flows into `serverInfo.version` and `/health`) and `packages/server/package.json`; the offline artifact is now `uemcp-server-0.1.6.tgz`, named by `scripts/pack-server.ps1 -Version 0.1.6` (the artifact name comes from the script's `-Version` parameter, not from `package.json`). The root README (CN and EN) download links, tgz file name and install command now point at the v0.1.6 release assets.
- Documentation synced with the 0.1.5 second-batch acceptance: root README and `uemcp/README-DEV.md` self-test counts corrected (smoke 87/87, `node --test` 82 cases; `outputSchema` registration documented as delivered), and `docs/UEMCP-架构设计.md` §6.5 audit-retention wording now matches shipped behaviour (`RETENTION_DAYS = 30` fixed constant, not configurable).

### Fixed

Server-side items from the 0.1.5 second batch — all present in this release and covered by the four release gates (build / typecheck / test / smoke) run on this tree:

- Bridge watchdog: on a transport drop the server keeps the last-known bridge identity (`instanceId` / `buildHash` / `buildTime` / `sourcePath` / `capabilities` / `rateLimit` / `policies` / `bridgeProtocol` / `schemaVersion`) instead of silently clearing it; `markDown` clears the cache completely so no stale data is ever presented as current.
- Audit records now carry the bridge error provenance (`origin` / `stage`), an effective-policy snapshot (`policySnapshot`: server mode/source/switches plus bridge policies and rate limit), the discovery `schemaVersion`, and — while a bridge connection is up — the bridge build identity; read-only tool calls are audited like every other tool; the `initialize` handler backfills `clientInfo`, fixing the previously always-absent `client` field; stdio records carry no `sessionId` (HTTP only).
- Audit retention is the fixed `RETENTION_DAYS = 30` constant, purged at startup; 3 consecutive audit-write failures now also warn on stderr, in addition to flagging `auditDegraded=true` in `/health`.
- Discovery files gained `stale` / `staleReason` / `staleAt`; an unexpected `schemaVersion` logs a `discovery_schema_version_mismatch` warning instead of being silently accepted; `/health` passes the extended fields through.
- `viewport.capture`: the server bounds the call at 20 s and pre-checks the pixel-streaming capability, returning `CAPABILITY_UNAVAILABLE` when the environment cannot serve it.
- Tool `outputSchema`: `registerTools` publishes the success/failure dual-shape schema for every visible tool (asserted by the smoke policy matrix and a regression test).

> 以下四条来自业务团队《UEMCP v0.1.4 复测缺陷单》（编号 D1–D4）。**代码修复随 0.1.6 合入，合入后复核**——下列条目描述的是修复后的行为。
>
> The four entries below come from the business team's v0.1.4 defect report (D1–D4). **The code fixes land with 0.1.6 and have been re-verified after merge** — the entries below describe the fixed behaviour.

- **D1**: `ue_viewport_capture` now passes `activateWindow` through to the bridge (the 0.1.4 server schema rejected it with `INVALID_ARGUMENT: Unrecognized key`, so the parameter only worked when calling the bridge port directly). A successful capture returns `activation{requested, ok, editorPid, foregroundPid, hwnd, isIconic, alreadyForeground}`.
- **D2**: `log.query` level inference now recognises implicit `LogXxx:` lines (no explicit `: Error:` / `: Warning:` / `: Display:` / `: Verbose:` segment → counted as `Log`); lines that match no rule keep `level=null` and are excluded from `levels` filtering, and the response reports an `unclassified` count. In 0.1.4, `levels:["Log"]` silently missed implicit `LogXxx:` lines (`matched 0`).
- **D3**: `object.reflect` resolves bare class names (e.g. `CustomDomainCmdHandler`) via derived-class/instance search instead of requiring a full object path; on failure the error carries `candidates` with the matched full paths.
- **D4**: `object.call` accepts `captureLog:true` — the call returns the log lines captured inside the call window (`logLines[{lineNo, level, text}]`), so `void` functions no longer leave the caller with only `{"returned":null,"returnedVoid":true}`.

## [0.1.4] - 2026-10-30

Plugin and server now share the version number (`0.1.4`), and `/health` reports `buildHash` / `sourcePath` so an upgrade can be verified instead of assumed.

### Added

- **Generic primitives** — no change to the user's own framework is required:
  - `ue_reflect` (`object.reflect`): list the callable functions exposed by any object or level actor.
  - `ue_call_function` (`object.call`): call any `BlueprintCallable` function by name with JSON arguments and return its return value (`returnedVoid:true` for void). Write-class: not registered under `read-only`; needs bridge `allowWrite`.
  - `ue_log_query` (`log.query`): search the editor log by regex/level/time window; read-only and restricted to the project's `Saved/Logs/` directory.
- `ue_pie_control` (`pie.control`): start/stop/restart/query Play-In-Editor, optional `simulate`. Play-In-Editor no longer requires `--allow-exec` — write actions only pass the `allowWrite` gate, and `status` stays available under read-only.
- `ue_policy_explain`: per-tool visibility with the reason (`server.policy` / `--allow-console` / `--allow-exec`).
- `viewport.capture`: optional `activateWindow` (restore + verify foreground), absolute `path`, plus `sha256` / `mtime` / `bytes` / `stats{uniqueColors, nonZeroRatio, isBlack}`; a file that lands within a 500 ms grace after a timeout is returned with `partial:true` instead of failing.
- `/health`: `buildHash` (sha256 over every plugin Python file), `buildTime`, `sourcePath` (the plugin directory actually loaded) and `instanceId`.
- No-engine self-check count grew to 16 (`check_plugin_version.py`, `test_pie_control.py`, `test_viewport_capture.py`, `test_object_call.py`, `test_log_query.py`).

### Fixed

- **Session pool never shrank**: when the pool is full the server LRU-evicts idle streamable sessions (sessions holding a live SSE stream are never evicted) instead of rejecting `initialize` with 429; 429 carries `retryAfterMs`, `initialize` advertises `Mcp-Session-Expires-In-Ms`, and `404 -32001` carries `hint: "reinitialize"` + `ttlMs`. The cap is configurable via `--max-sessions` / `UEMCP_MAX_SESSIONS`.
- `viewport.capture` with `activateWindow` now **fails fast** with `EDITOR_UNSAFE_STATE` (`reason=window_not_foreground`) when the window stays minimized or cannot be brought forward, instead of waiting for the timeout.
- `blueprint.query` now reads real structure where the engine allows it: parent class / generated class / Blueprint type / `EventGraph` / `UserConstructionScript` / `AnimGraph` (Asset Registry tags plus named graph lookup). Variable lists and per-graph node counts remain unreadable — the response says so via `variablesUnavailable` rather than returning a fake empty array.
- JSON and SSE responses carry an explicit `charset=utf-8`.
- `check_plugin_version.py` guards against `.uplugin` and code versions drifting apart.

## [Unreleased]

### Added

- Bilingual README (中文 / English) with a language switcher, plus a download section that links the release archives directly.
- GitHub Actions CI (build, typecheck, test and smoke on `windows-latest`) and issue templates for bug reports and feature requests.
- `SECURITY.md`, `CHANGELOG.md`, `CONTRIBUTING.md` and a pull-request template.
- Documented known limitation: when the editor window loses focus, UE throttles ticks (about 3.1 fps in our test) and `viewport.capture` may return `CAPTURE_TIMEOUT`; keep the window foreground, raise `timeoutMs`, or retry.
- Offline-installable server package (`uemcp-server-0.1.0.tgz`, an esbuild full bundle); the official `pnpm pack` artifact is not distributable because `@uemcp/shared` is not on the npm registry.
- Roadmap document (`docs/UEMCP-路线图.md`: done / in progress / planned / explicitly out of scope, each with a reason and an alternative) plus documented notes on three usage pitfalls: `Plugins/` upgrade backups shadowing the new build, identifying builds via `/health` `buildHash` / `sourcePath` (new in this release), and two error-prone Python binding return types (`project_world_to_screen` → `Vector2D`, `TraceTypeQuery` member names).
- Session-pool hardening: when the pool is full the server now LRU-evicts the least-recently-active idle streamable session (sessions holding an open standalone SSE stream are never evicted) instead of rejecting every `initialize` with 429; a pool that is truly full (all sessions hold live SSE streams) returns 429 with `retryAfterMs` and the current pool size, `initialize` responses advertise the idle TTL via `Mcp-Session-Expires-In-Ms`, `404 -32001` errors carry `hint: "reinitialize"` plus `ttlMs` so clients can self-heal, and the pool cap is configurable via `--max-sessions` / `UEMCP_MAX_SESSIONS` (default 32; `--session-ttl-ms` / `--session-sweep-ms` remain configurable for the 30 min idle TTL and the 60 s sweep).

### Changed

- README now states UE 5.4 / 5.7 support (tested on 5.4.4 / 5.7.4) and the current count of no-engine self-check scripts (16).
- README Cursor note now points to the verified `/sse` fallback instead of leaving the 0.46+ `/mcp` path unexplained.
- Test harness prefers `Saved/Logs/<ProjectName>.log` and adds an optional foreground/capture-retry assist (`-NoFocusAssist` to disable).
- Documentation cleanup: removed the pre-implementation README draft and replaced internal session IDs and local paths in `docs/` with placeholders.
- README known limitations now cover `list_dirty` after spawn/delete, the current `blueprint.query` data limits, and that `delete` confirmation is enforced by the server rather than the bridge.

### Fixed

- `viewport.capture` no longer blocks until the server-side 45 s timeout: the bridge now bounds the capture itself, reports `CAPTURE_TIMEOUT` with render-environment diagnostics, and stops forcing the game view. Root cause confirmed as UE throttling ticks (~3 fps) while the editor window is minimized or unfocused — foreground capture was measured at 132–976 ms.
- `blueprint.query` no longer returns an "empty success": when parent class, variables and graphs are all empty the handler raises `UNSUPPORTED` with per-property diagnostics. Reading blueprint structure still depends on engine Python exposure and remains unreliable.
- `blueprint.query` now reads real structure where the engine allows it: `parentClass`, `generatedClass` and `blueprintType` come from Asset Registry tags (verified on 5.4.4: `Actor`), and `EventGraph` / `UserConstructionScript` / `AnimGraph` are discovered through `BlueprintEditorLibrary.find_graph`. `variables` stay unavailable because `UBlueprint.NewVariables` is a protected property — the response now says `variablesUnavailable=NEW_VARIABLES_PROTECTED_IN_ENGINE_PYTHON` instead of returning an empty list.
- JSON and SSE responses (`/mcp`, `/health`, error envelopes) now carry an explicit `charset=utf-8`, so clients that default to Latin-1 (e.g. PowerShell 5.1 `Invoke-WebRequest`) no longer garble non-ASCII names.


## [0.1.0] - 2026-10-28

First public release. Distributed as three release assets: `UEMCPBridge-5.4.zip`, `UEMCPBridge-5.7.zip` and `SHA256SUMS.txt`.

### Added

- **UEMCPBridge** — a pure-Python editor plugin (no C++ modules, no build step) that exposes `/health`, `/rpc` and `/events` on loopback and runs every `unreal.*` call through a single game-thread queue.
- **10 MCP tools** — editor status, actor query/edit, level control, asset search, material parameters, viewport capture, Blueprint query/compile, console commands and Python execution.
- **Three transports** — Streamable HTTP (`/mcp`), legacy SSE (`/sse`) and stdio.
- **Dual permission gates** — server policy × bridge configuration, with `allowWrite`, `allowConsole` and `allowExec` off by default.
- **Bridge-side global rate limiting** — 30 req/s token bucket with `RATE_LIMITED` (HTTP 429) before a job is queued.
- **Tool-level `outputSchema`** — structured results with `structuredContent.error` on failures.
- **UE 5.7 compatibility** — per-call-point audit against UE 5.4.4 and 5.7.4, with dual-engine packages.
- Discovery files under `~/.uemcp/`, token rotation on every editor start, audit logging that excludes tokens and Python source, and the `CAPABILITY_UNAVAILABLE` boundary for Blueprint node editing.

[Unreleased]: https://github.com/KyuuKyuuStone/UEMCP-OpenSource/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/KyuuKyuuStone/UEMCP-OpenSource/releases/tag/v0.1.0
