/**
 * shared 包单元测试（node:test，零依赖）。
 * 被测对象：packages/shared/dist（构建产物，tsc 每文件输出）。
 * 覆盖：zod schema 校验与默认值、read-only action 收窄、错误码表一致性、
 *       工具目录与 RPC 方法映射。
 * 运行：pnpm test（= node --test tests/）
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  ViewportCaptureInput,
  ActorQueryInput,
  LevelControlInput,
  levelInputSchema,
  LEVEL_ACTIONS,
  READ_ONLY_LEVEL_ACTIONS,
  READ_ONLY_MATERIAL_ACTIONS,
  READ_ONLY_BLUEPRINT_ACTIONS,
  LEVEL_WRITE_ACTIONS,
  TOOL_NAMES,
  FULL_TOOL_CATALOG,
  TOOL_RPC_METHOD,
  PROTOCOL_ERROR,
  TOOL_ERROR_TABLE,
  isToolErrorCode,
  toolCodeFromJsonRpc,
  PythonExecInput,
  TOOL_OUTPUT_SCHEMAS,
  callFunctionInputSchema,
  AnimationInspectInput,
  AnimationBlueprintInput,
  ANIMATION_BLUEPRINT_INCLUDE,
  RUNTIME_ACTIONS,
  AssetDetailInput,
  AssetManageInput,
  ASSET_MANAGE_ACTIONS,
  BlueprintEditInput,
  BLUEPRINT_EDIT_ACTIONS,
  UmgRuntimeInput,
  READ_ONLY_UMG_RUNTIME_ACTIONS,
  EventWaitInput,
  ProjectSettingsInput,
  READ_ONLY_PROJECT_SETTINGS_ACTIONS,
  SetPropertyInput,
} from "../packages/shared/dist/index.js";

// ---------- ue_viewport_capture schema ----------

test("viewport: defaults are target=level_viewport/1280x720/png/camera=current", () => {
  const r = ViewportCaptureInput.parse({});
  assert.equal(r.target, "level_viewport");
  assert.equal(r.width, 1280);
  assert.equal(r.height, 720);
  assert.equal(r.format, "png");
  assert.equal(r.jpegQuality, 90);
  assert.deepEqual(r.camera, { mode: "current" });
  assert.equal(r.returnMode, "image");
  assert.equal(r.hideEditorUI, true);
  // D1：默认与 Bridge 的 get_bool("activateWindow", default=False) 对齐
  assert.equal(r.activateWindow, false);
});

test("viewport: activateWindow accepted (D1) and strictly boolean", () => {
  assert.equal(ViewportCaptureInput.parse({ activateWindow: true }).activateWindow, true);
  assert.equal(ViewportCaptureInput.parse({ activateWindow: false }).activateWindow, false);
  assert.equal(
    ViewportCaptureInput.safeParse({ activateWindow: "yes" }).success,
    false,
    "activateWindow must be a boolean (strict)",
  );
});

test("object.call: captureLog is reserved passthrough but NOT defaulted (D4; current bridge whitelist rejects unknown keys)", () => {
  const noFlag = callFunctionInputSchema().parse({ target: "A", function: "f" });
  assert.equal(
    "captureLog" in noFlag,
    false,
    "captureLog must be absent unless explicitly set, otherwise the current bridge (check_keys: target/function/args/waitMs) rejects every call",
  );
  const withFlag = callFunctionInputSchema().parse({ target: "A", function: "f", captureLog: true });
  assert.equal(withFlag.captureLog, true);
  assert.equal(callFunctionInputSchema().safeParse({ target: "A", function: "f", captureLog: 1 }).success, false);
});

test("viewport: explicit camera accepted (location+rotation)", () => {
  const r = ViewportCaptureInput.parse({
    camera: {
      mode: "explicit",
      location: { x: 400, y: -400, z: 300 },
      rotation: { pitch: -19.5, yaw: 135, roll: 0 },
    },
  });
  assert.equal(r.camera.mode, "explicit");
});

test("viewport: explicit camera rejects unknown key fov (strict)", () => {
  const r = ViewportCaptureInput.safeParse({
    camera: {
      mode: "explicit",
      location: { x: 0, y: 0, z: 0 },
      rotation: { pitch: 0, yaw: 0, roll: 0 },
      fov: 90,
    },
  });
  assert.equal(r.success, false, "fov is not part of the explicit camera schema");
});

test("viewport: width/height outside 64..7680/64..4320 rejected", () => {
  assert.equal(ViewportCaptureInput.safeParse({ width: 0 }).success, false);
  assert.equal(ViewportCaptureInput.safeParse({ width: 7681 }).success, false);
  assert.equal(ViewportCaptureInput.safeParse({ height: 63 }).success, false);
  assert.equal(ViewportCaptureInput.safeParse({ width: 12.5 }).success, false);
});

test("viewport: unknown top-level key rejected (strict)", () => {
  assert.equal(ViewportCaptureInput.safeParse({ nope: 1 }).success, false);
});

// ---------- ue_actor_query schema ----------

test("actor.query: defaults scope/fields/limit/offset/sortBy", () => {
  const r = ActorQueryInput.parse({});
  assert.equal(r.scope, "level");
  assert.deepEqual(r.fields, ["identity", "transform", "tags"]);
  assert.equal(r.limit, 50);
  assert.equal(r.offset, 0);
  assert.equal(r.sortBy, "name");
});

test("actor.query: filter strict rejects unknown key", () => {
  assert.equal(ActorQueryInput.safeParse({ filter: { klass: "Actor" } }).success, false);
});

test("actor.query: limit bounds 1..1000", () => {
  assert.equal(ActorQueryInput.safeParse({ limit: 0 }).success, false);
  assert.equal(ActorQueryInput.safeParse({ limit: 1001 }).success, false);
  assert.equal(ActorQueryInput.safeParse({ limit: 1000 }).success, true);
});

test("actor.query: tags refine caps at 20 properties", () => {
  const tags = Object.fromEntries(Array.from({ length: 21 }, (_, i) => [`k${i}`, "v"]));
  assert.equal(ActorQueryInput.safeParse({ filter: { tags } }).success, false);
  const tags20 = Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`k${i}`, "v"]));
  assert.equal(ActorQueryInput.safeParse({ filter: { tags: tags20 } }).success, true);
});

// ---------- ue_level_control schema 与 read-only 收窄 ----------

test("level: full action enum and boolean defaults", () => {
  const r = LevelControlInput.parse({ action: "save_current" });
  assert.equal(r.action, "save_current");
  assert.equal(r.partitioned, false);
  assert.equal(r.allowDiscardUnsaved, false);
  assert.equal(r.confirm, false);
});

test("level: unknown action rejected", () => {
  assert.equal(LevelControlInput.safeParse({ action: "destroy_everything" }).success, false);
});

test("level: narrowed schema (read-only) rejects write actions, accepts read actions", () => {
  const ro = levelInputSchema(READ_ONLY_LEVEL_ACTIONS);
  assert.equal(ro.safeParse({ action: "save_current" }).success, false);
  assert.equal(ro.safeParse({ action: "open" }).success, false);
  assert.equal(ro.safeParse({ action: "get_current" }).success, true);
  assert.equal(ro.safeParse({ action: "list_dirty" }).success, true);
});

test("level: READ_ONLY_LEVEL_ACTIONS matches policy.ts narrowing and is disjoint from write set", () => {
  assert.deepEqual([...READ_ONLY_LEVEL_ACTIONS].sort(), ["get_current", "list_dirty"]);
  for (const a of READ_ONLY_LEVEL_ACTIONS) {
    assert.equal(LEVEL_WRITE_ACTIONS.has(a), false, `${a} must not be a write action`);
  }
  for (const a of LEVEL_ACTIONS) {
    assert.equal(LEVEL_WRITE_ACTIONS.has(a), ["open", "save_current", "save_all", "new", "snapshot", "restore"].includes(a));
  }
});

// ---------- 工具目录 ----------

test("toolNames: full catalog has exactly 29 tools and RPC mapping is total", () => {
  assert.equal(TOOL_NAMES.length, 29);
  assert.equal(FULL_TOOL_CATALOG.size, 29);
  for (const t of TOOL_NAMES) {
    assert.equal(typeof TOOL_RPC_METHOD[t], "string", `missing RPC method for ${t}`);
  }
  assert.equal(TOOL_RPC_METHOD.ue_actor_edit, "actor.edit");
  assert.equal(TOOL_RPC_METHOD.ue_editor_status, "editor.status");
});

// ---------- 错误码表 ----------

test("protocol error table: key mappings per §2.9.2", () => {
  assert.deepEqual(PROTOCOL_ERROR.INVALID_PARAMS, { jsonRpc: -32602, http: 400 });
  assert.deepEqual(PROTOCOL_ERROR.SESSION_NOT_FOUND, { jsonRpc: -32001, http: 404 });
  assert.deepEqual(PROTOCOL_ERROR.PARSE_ERROR, { jsonRpc: -32700, http: 400 });
  assert.deepEqual(PROTOCOL_ERROR.METHOD_NOT_FOUND, { jsonRpc: -32601, http: 404 });
  assert.deepEqual(PROTOCOL_ERROR.RATE_LIMITED, { jsonRpc: -32012, http: 429 });
});

test("tool error table: security/bridge codes have documented meta", () => {
  assert.deepEqual(TOOL_ERROR_TABLE.BRIDGE_UNAVAILABLE, {
    bridgeJsonRpc: -32000,
    bridgeHttp: 503,
    retryable: true,
  });
  assert.deepEqual(TOOL_ERROR_TABLE.TOOL_DISABLED, {
    bridgeJsonRpc: -32004,
    bridgeHttp: 403,
    retryable: false,
  });
  assert.equal(TOOL_ERROR_TABLE.EXEC_DISABLED.retryable, false);
  assert.equal(TOOL_ERROR_TABLE.PERMISSION_DENIED.retryable, false);
  assert.equal(TOOL_ERROR_TABLE.BRIDGE_TIMEOUT.retryable, true);
});

test("tool error table: TIMEOUT is retired from §2.9.3", () => {
  assert.equal(isToolErrorCode("TIMEOUT"), false);
  assert.equal(isToolErrorCode("BRIDGE_TIMEOUT"), true);
});

test("tool error table: bridgeJsonRpc codes are unique and exclude protocol -32001", () => {
  const seen = new Map();
  for (const [code, meta] of Object.entries(TOOL_ERROR_TABLE)) {
    assert.equal(seen.has(meta.bridgeJsonRpc), false, `duplicate bridgeJsonRpc ${meta.bridgeJsonRpc} on ${code}`);
    seen.set(meta.bridgeJsonRpc, code);
  }
  assert.equal(seen.has(-32001), false, "-32001 is reserved for protocol SESSION_NOT_FOUND");
});

test("toolCodeFromJsonRpc: reverse lookup and unknown code", () => {
  assert.equal(toolCodeFromJsonRpc(-32000), "BRIDGE_UNAVAILABLE");
  assert.equal(toolCodeFromJsonRpc(-32004), "TOOL_DISABLED");
  assert.equal(toolCodeFromJsonRpc(-32001), undefined);
});

// ---------- python schema 默认值（m-3，§5.9）----------

test("python: timeoutMs defaults to 10000 per §5.9 (m-3: server must not raise it to 30s)", () => {
  const r = PythonExecInput.parse({ code: "pass" });
  assert.equal(r.timeoutMs, 10000);
  assert.equal(PythonExecInput.safeParse({ code: "pass", timeoutMs: 1000 }).success, true, "user-set 1s must be accepted by schema");
  assert.equal(PythonExecInput.safeParse({ code: "pass", timeoutMs: 999 }).success, false);
  assert.equal(PythonExecInput.safeParse({ code: "pass", timeoutMs: 120001 }).success, false);
});

// ---------- outputSchema 目录（任务 4248c955-A，附录 A）----------

const OK_META = { requestId: "req_test", durationMs: 1 };

/** 每个工具最小合法成功 data（status 需要 Server 注入的 policies） */
const MIN_OK_DATA = {
  ue_editor_status: { policies: { mode: "read-only", write: false, exec: false, destructive: false } },
};

test("outputs: TOOL_OUTPUT_SCHEMAS covers exactly the 29-tool catalog", () => {
  assert.equal(new Set(Object.keys(TOOL_OUTPUT_SCHEMAS)).size, 29);
  for (const t of TOOL_NAMES) {
    assert.ok(TOOL_OUTPUT_SCHEMAS[t], `${t} must have an output schema`);
  }
});

test("outputs: every schema accepts success and failure structuredContent, rejects bare envelope", () => {
  for (const name of TOOL_NAMES) {
    const s = TOOL_OUTPUT_SCHEMAS[name];
    const okSC = {
      ok: true,
      data: MIN_OK_DATA[name] ?? {},
      warnings: [],
      meta: { ...OK_META },
    };
    assert.equal(s.safeParse(okSC).success, true, `${name} success shape must parse`);
    assert.equal(
      s.safeParse({ ...okSC, meta: { ...OK_META, ueVersion: "5.4.4", pluginVersion: "0.1.0" } }).success,
      true,
      `${name} meta ueVersion/pluginVersion optional must parse`,
    );
    const errSC = {
      ok: false,
      error: { code: "BRIDGE_TIMEOUT", message: "timed out", retryable: true, details: { phase: "game_thread" } },
      meta: { ...OK_META },
    };
    assert.equal(s.safeParse(errSC).success, true, `${name} failure shape must parse (isError=true results are validated too)`);
    // 封套强约束：缺 data/缺 error/缺 meta/未知错误码都要打回
    assert.equal(s.safeParse({ ok: true, warnings: [], meta: OK_META }).success, false, `${name} success without data must fail`);
    assert.equal(s.safeParse({ ok: false, meta: OK_META }).success, false, `${name} failure without error must fail`);
    assert.equal(s.safeParse({ ok: true, data: {}, meta: OK_META }).success, false, `${name} success without warnings must fail`);
    assert.equal(
      s.safeParse({ ok: false, error: { code: "NOT_A_REAL_CODE", message: "x", retryable: false }, meta: OK_META }).success,
      false,
      `${name} unknown error code must fail`,
    );
  }
});

test("outputs: schema rejects extra envelope keys and non-string warnings (strict envelope)", () => {
  const s = TOOL_OUTPUT_SCHEMAS.ue_actor_query;
  assert.equal(
    s.safeParse({ ok: true, data: {}, warnings: [], meta: OK_META, extra: 1 }).success,
    false,
    "extra top-level key must fail",
  );
  assert.equal(
    s.safeParse({ ok: true, data: {}, warnings: [1], meta: OK_META }).success,
    false,
    "warnings must be string[]",
  );
  assert.equal(
    s.safeParse({ ok: false, error: { code: "INTERNAL", message: "x", retryable: false }, meta: { ...OK_META, requestId: 42 } }).success,
    false,
    "meta.requestId must be string",
  );
});

test("outputs: READ_ONLY_* action constants exist for the three mixed tools (narrowing single source)", () => {
  assert.deepEqual([...READ_ONLY_LEVEL_ACTIONS].sort(), ["get_current", "list_dirty"]);
  assert.deepEqual([...READ_ONLY_MATERIAL_ACTIONS].sort(), ["get", "list"]);
  assert.deepEqual([...READ_ONLY_BLUEPRINT_ACTIONS].sort(), ["query"]);
});

// ---------- 动画读子系统（Batch 2，P0-1） ----------

test("animation: inspect requires assetPath and is strict", () => {
  assert.equal(AnimationInspectInput.safeParse({ assetPath: "/Game/Anim/Run.Run" }).success, true);
  assert.equal(AnimationInspectInput.safeParse({}).success, false, "assetPath required");
  assert.equal(AnimationInspectInput.safeParse({ assetPath: "/Game/A.A", extra: 1 }).success, false, "strict");
});

test("animation: blueprint include enum matches handler set and defaults optional", () => {
  assert.deepEqual([...ANIMATION_BLUEPRINT_INCLUDE].sort(), ["nodes", "skeleton", "stateMachines", "variables"]);
  assert.equal(AnimationBlueprintInput.safeParse({ blueprintPath: "/Game/ABP.ABP" }).success, true);
  assert.equal(
    AnimationBlueprintInput.safeParse({ blueprintPath: "/Game/ABP.ABP", include: ["nodes", "stateMachines"] }).success,
    true,
  );
  assert.equal(
    AnimationBlueprintInput.safeParse({ blueprintPath: "/Game/ABP.ABP", include: ["bogus"] }).success,
    false,
    "unknown include value rejected",
  );
});

test("animation: RPC mapping + runtime animation action registered", () => {
  assert.equal(TOOL_RPC_METHOD.ue_animation_inspect, "animation.inspect");
  assert.equal(TOOL_RPC_METHOD.ue_animation_blueprint, "animation.blueprint");
  assert.ok(RUNTIME_ACTIONS.includes("animation"), "runtime.query must accept action=animation");
});

test("animation: new error codes have documented meta and unique jsonRpc", () => {
  assert.deepEqual(TOOL_ERROR_TABLE.UNSUPPORTED_ANIM_CLASS, { bridgeJsonRpc: -32045, bridgeHttp: 400, retryable: false });
  assert.deepEqual(TOOL_ERROR_TABLE.NOT_AN_ANIM_BLUEPRINT, { bridgeJsonRpc: -32046, bridgeHttp: 400, retryable: false });
  assert.equal(isToolErrorCode("UNSUPPORTED_ANIM_CLASS"), true);
  assert.equal(toolCodeFromJsonRpc(-32045), "UNSUPPORTED_ANIM_CLASS");
});

// ---------- 通用资产元数据（Batch 3，P1-5） ----------

test("assetDetail: requires assetPath, strict, optional relation flags", () => {
  assert.equal(AssetDetailInput.safeParse({ assetPath: "/Game/M.M" }).success, true);
  assert.equal(AssetDetailInput.safeParse({}).success, false, "assetPath required");
  assert.equal(AssetDetailInput.safeParse({ assetPath: "/Game/M.M", includeDependencies: true, includeReferencers: true }).success, true);
  assert.equal(AssetDetailInput.safeParse({ assetPath: "/Game/M.M", extra: 1 }).success, false, "strict");
  assert.equal(TOOL_RPC_METHOD.ue_asset_detail, "asset.detail");
});

// ---------- 工程配置读 + 安全写（Batch 3，P1-8） ----------

test("projectSettings: read/set actions, read-only narrows to read, RPC mapped", () => {
  assert.equal(ProjectSettingsInput.safeParse({ action: "read" }).success, true);
  assert.equal(ProjectSettingsInput.safeParse({ action: "set", key: "GameMapsSettings.GameDefaultMap", value: "/Game/M.M" }).success, true);
  assert.equal(ProjectSettingsInput.safeParse({ action: "bogus" }).success, false);
  assert.deepEqual([...READ_ONLY_PROJECT_SETTINGS_ACTIONS], ["read"]);
  assert.equal(TOOL_RPC_METHOD.ue_project_settings, "project.settings");
});

test("setProperty: requires target/property/value, strict, RPC mapped", () => {
  assert.equal(SetPropertyInput.safeParse({ target: "A", property: "Speed", value: "1.5" }).success, true);
  assert.equal(SetPropertyInput.safeParse({ target: "A", property: "Speed" }).success, false, "value required");
  assert.equal(SetPropertyInput.safeParse({ target: "A", property: "Speed", value: "1", extra: 1 }).success, false, "strict");
  assert.equal(TOOL_RPC_METHOD.ue_set_property, "object.set_property");
});

test("assetManage: action enum, create/import/manage fields, strict, RPC mapped", () => {
  assert.equal(ASSET_MANAGE_ACTIONS.length, 7);
  assert.equal(AssetManageInput.safeParse({ action: "create", assetType: "material", name: "M_Test" }).success, true);
  assert.equal(AssetManageInput.safeParse({ action: "import", filePath: "C:/t/a.png", destinationPath: "/Game/T" }).success, true);
  assert.equal(AssetManageInput.safeParse({ action: "delete", assetPath: "/Game/M.M", confirm: true }).success, true);
  assert.equal(AssetManageInput.safeParse({ action: "bogus" }).success, false, "unknown action");
  assert.equal(AssetManageInput.safeParse({ action: "create", assetType: "not_a_type", name: "X" }).success, false, "unknown assetType");
  assert.equal(AssetManageInput.safeParse({ action: "save", assetPath: "/Game/M.M", extra: 1 }).success, false, "strict");
  assert.equal(AssetManageInput.safeParse({ action: "create", name: "X" }).data.confirm, false, "confirm defaults false");
  assert.equal(TOOL_RPC_METHOD.ue_asset_manage, "asset.manage");
});

test("blueprintEdit: action/nodeType enums, confirm default, strict, RPC mapped", () => {
  assert.equal(BLUEPRINT_EDIT_ACTIONS.length, 4);
  assert.equal(BlueprintEditInput.safeParse({ action: "add_node", blueprintPath: "/Game/BP.BP", graphName: "EventGraph", nodeType: "knot", confirm: true }).success, true);
  assert.equal(BlueprintEditInput.safeParse({ action: "connect", blueprintPath: "/Game/BP.BP", graphName: "EventGraph", sourceNode: "A", sourcePin: "then", targetNode: "B", targetPin: "execute", confirm: true }).success, true);
  assert.equal(BlueprintEditInput.safeParse({ action: "bogus", blueprintPath: "/Game/BP.BP", graphName: "G" }).success, false, "unknown action");
  assert.equal(BlueprintEditInput.safeParse({ action: "add_node", blueprintPath: "/Game/BP.BP", graphName: "G", nodeType: "bogus" }).success, false, "unknown nodeType");
  assert.equal(BlueprintEditInput.safeParse({ action: "delete_node", blueprintPath: "/Game/BP.BP", graphName: "G", nodeName: "N", extra: 1 }).success, false, "strict");
  assert.equal(BlueprintEditInput.safeParse({ action: "add_node", blueprintPath: "/Game/BP.BP", graphName: "G", nodeType: "knot" }).data.confirm, false, "confirm defaults false");
  assert.equal(TOOL_RPC_METHOD.ue_blueprint_edit, "blueprint.edit");
});

test("umgRuntime: list/get_text/set_text, read-only narrows, RPC mapped", () => {
  assert.deepEqual([...READ_ONLY_UMG_RUNTIME_ACTIONS], ["list", "get_text"]);
  assert.equal(UmgRuntimeInput.safeParse({ action: "list" }).success, true);
  assert.equal(UmgRuntimeInput.safeParse({ action: "set_text", widgetName: "HUD", childName: "Score", text: "Hi" }).success, true);
  assert.equal(UmgRuntimeInput.safeParse({ action: "bogus" }).success, false, "unknown action");
  assert.equal(UmgRuntimeInput.safeParse({ action: "list", extra: 1 }).success, false, "strict");
  assert.equal(TOOL_RPC_METHOD.ue_umg_runtime, "umg.runtime");
});

test("eventWait: marker required, bounded timeout default, strict, RPC mapped", () => {
  assert.equal(EventWaitInput.safeParse({ marker: "DONE" }).success, true);
  assert.equal(EventWaitInput.safeParse({ marker: "DONE" }).data.timeoutMs, 5000);
  assert.equal(EventWaitInput.safeParse({}).success, false, "marker required");
  assert.equal(EventWaitInput.safeParse({ marker: "x", timeoutMs: 99999 }).success, false, "timeout bounded");
  assert.equal(EventWaitInput.safeParse({ marker: "x", extra: 1 }).success, false, "strict");
  assert.equal(TOOL_RPC_METHOD.ue_event_wait, "event.wait_for");
});
