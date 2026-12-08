// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * 工具输出 Schema（架构 §5.0.1/§5.0.2/§10.2、附录 A：全部工具注册 outputSchema）。
 *
 * 设计约束（2026-10-28 任务 4248c955 裁决）：
 * - MCP 客户端（含 SDK 1.32 的 Ajv 校验器）对「存在的 structuredContent」一律按
 *   outputSchema 校验，包括 isError=true 的结果（client/index.js callTool）。
 *   因此每个工具的 outputSchema 必须是 成功/失败 两种封套的 anyOf 并集。
 * - 成功封套：{ ok:true, data, warnings, meta }（tools/common.ts okResult）。
 * - 失败封套：{ ok:false, error, meta }（tools/common.ts errResult，isError=true）。
 * - data 按架构 §5.x 输出表声明字段，但保持 passthrough 且不强制必填
 *   （除 Server 侧必然注入的 status.policies）：桥接侧字段演进不应被客户端
 *   schema 校验打回；封套本身（ok/warnings/meta/error）是强约束部分。
 */
import { z } from "zod";
import { TOOL_ERROR_CODES } from "../errors.js";
import type { ToolName } from "../toolNames.js";

/** §5.0.1 ToolMeta（成功/失败共用） */
export const ToolMetaOutput = z
  .object({
    requestId: z.string(),
    durationMs: z.number(),
    ueVersion: z.string().optional(),
    pluginVersion: z.string().optional(),
  })
  .strict();

/** §2.9.3 工具级错误对象（code 为 §2.9.3 全表枚举） */
export const ToolErrorOutput = z
  .object({
    code: z.enum(TOOL_ERROR_CODES),
    message: z.string(),
    retryable: z.boolean(),
    details: z.record(z.unknown()).optional(),
  })
  .strict();

/** passthrough 对象：声明字段但允许桥接侧扩展字段（向前兼容） */
function looseObject(shape: Parameters<typeof z.object>[0]) {
  return z.object(shape).passthrough();
}

/** 成功/失败双形态并集（§5.0.1 两种 structuredContent 形态） */
function outputUnion(dataSchema: z.ZodTypeAny) {
  return z.union([
    z
      .object({
        ok: z.literal(true),
        data: dataSchema,
        warnings: z.array(z.string()),
        meta: ToolMetaOutput,
      })
      .strict(),
    z
      .object({
        ok: z.literal(false),
        error: ToolErrorOutput,
        meta: ToolMetaOutput,
      })
      .strict(),
  ]);
}

// ---------- §5.1 ue_editor_status ----------

const StatusData = looseObject({
  editor: looseObject({
    ueVersion: z.string().optional(),
    pluginVersion: z.string().optional(),
    bridgeProtocol: z.number().optional(),
    processId: z.number().optional(),
    isPieRunning: z.boolean().optional(),
    isSimulating: z.boolean().optional(),
    isCompiling: z.boolean().optional(),
    isAssetRegistryLoading: z.boolean().optional(),
  }).optional(),
  level: looseObject({
    path: z.string().optional(),
    name: z.string().optional(),
    isDirty: z.boolean().optional(),
    isPartitioned: z.boolean().optional(),
    dirtyPackageCount: z.number().optional(),
  }).optional(),
  selection: looseObject({
    count: z.number().optional(),
    actors: z.array(z.record(z.unknown())).optional(),
    truncated: z.boolean().optional(),
  }).optional(),
  viewport: looseObject({}).optional(),
  // P2-11：当前可发现的活体 bridge 实例（只读，死/stale 条目不列）
  instances: z
    .array(
      looseObject({
        projectDir: z.string().optional(),
        pid: z.number().optional(),
        port: z.number().optional(),
        ueVersion: z.string().optional(),
        pluginVersion: z.string().optional(),
      }),
    )
    .optional(),
  capabilities: looseObject({
    python: z.boolean().optional(),
    screenshot: z.boolean().optional(),
    blueprintRead: z.boolean().optional(),
    blueprintNodeRead: z.boolean().optional(),
    blueprintCompile: z.boolean().optional(),
    animBlueprintEdit: z.boolean().optional(),
    assetRegistry: z.boolean().optional(),
    console: z.boolean().optional(),
    // B-3.3：桥接并行新增能力位（过渡期缺失容忍）
    pixelStreaming: z.boolean().optional(),
  }).optional(),
  // Server 侧在成功路径必然注入（tools/status.ts data.policies）
  policies: z
    .object({
      mode: z.enum(["read-only", "standard", "full"]),
      write: z.boolean(),
      exec: z.boolean(),
      destructive: z.boolean(),
    })
    .strict(),
  // B-3.1/B2：Server 侧从 watchdog 保留的 /health 实际值注入构建身份——
  // 仅连接且字段存在时出现；断连/缺失不注入（不伪造、不以旧缓存冒充现值）
  build: looseObject({
    instanceId: z.string().optional(),
    buildHash: z.string().optional(),
    buildTime: z.string().optional(),
    sourcePath: z.string().optional(),
  }).optional(),
});

export const StatusOutput = outputUnion(StatusData);

// ---------- §5.2 ue_actor_query ----------

const ActorQueryData = looseObject({
  total: z.number().optional(),
  returned: z.number().optional(),
  truncated: z.boolean().optional(),
  actors: z
    .array(
      looseObject({
        actorPath: z.string().optional(),
        objectPath: z.string().optional(),
        name: z.string().optional(),
        label: z.string().optional(),
        class: z.string().optional(),
        classPath: z.string().optional(),
        levelPath: z.string().optional(),
      }),
    )
    .optional(),
});

export const ActorQueryOutput = outputUnion(ActorQueryData);

// ---------- §5.3 ue_actor_edit ----------

const ActorEditData = looseObject({
  dryRun: z.boolean().optional(),
  results: z.array(z.record(z.unknown())).optional(),
  summary: looseObject({
    requested: z.number().optional(),
    succeeded: z.number().optional(),
    failed: z.number().optional(),
    rolledBack: z.boolean().optional(),
  }).optional(),
});

export const ActorEditOutput = outputUnion(ActorEditData);

// ---------- §5.4 ue_level_control（data 随 action 变化，字段全可选） ----------

const LevelControlData = looseObject({
  path: z.string().optional(),
  name: z.string().optional(),
  previousPath: z.string().optional(),
  isDirty: z.boolean().optional(),
  isPartitioned: z.boolean().optional(),
  dirtyPackageCount: z.number().optional(),
  packages: z.array(z.record(z.unknown())).optional(),
  saved: z.boolean().optional(),
});

export const LevelControlOutput = outputUnion(LevelControlData);

// ---------- §5.5 ue_asset_search ----------

const AssetSearchData = looseObject({
  total: z.number().optional(),
  returned: z.number().optional(),
  truncated: z.boolean().optional(),
  assets: z
    .array(
      looseObject({
        packageName: z.string().optional(),
        objectPath: z.string().optional(),
        assetName: z.string().optional(),
        class: z.string().optional(),
        classPath: z.string().optional(),
        packagePath: z.string().optional(),
        isRedirector: z.boolean().optional(),
        diskSize: z.number().optional(),
      }),
    )
    .optional(),
  dependencies: z.record(z.array(z.string())).optional(),
  referencers: z.record(z.array(z.string())).optional(),
});

export const AssetSearchOutput = outputUnion(AssetSearchData);

// ---------- ue_asset_detail（asset.detail，0.2.0 Batch 3 / P1-5） ----------

const AssetDetailData = looseObject({
  assetPath: z.string().optional(),
  objectPath: z.string().optional(),
  packageName: z.string().optional(),
  assetName: z.string().optional(),
  class: z.string().optional(),
  classPath: z.string().optional(),
  diskSize: z.number().optional(),
  properties: z.array(looseObject({})).optional(),
  propertyCount: z.number().optional(),
  dependencies: z.array(z.string()).optional(),
  referencers: z.array(z.string()).optional(),
  unavailable: z.array(looseObject({})).optional(),
});

export const AssetDetailOutput = outputUnion(AssetDetailData);

// ---------- §5.6 ue_material_params（data 随 action 变化） ----------

const MaterialParamsData = looseObject({
  parameters: z.array(z.record(z.unknown())).optional(),
  saved: z.boolean().optional(),
  created: z.boolean().optional(),
});

export const MaterialParamsOutput = outputUnion(MaterialParamsData);

// ---------- ue_material_graph（material.graph，0.2.0） ----------

const MaterialGraphData = looseObject({
  materialPath: z.string().optional(),
  count: z.number().optional(),
  nodes: z.array(looseObject({})).optional(),
  expressionName: z.string().optional(),
  inputs: z.array(z.string()).optional(),
  outputs: z.array(z.string()).optional(),
  connected: z.boolean().optional(),
  fromExpression: z.string().optional(),
  toExpression: z.string().optional(),
  outputName: z.string().optional(),
  inputName: z.string().optional(),
});

export const MaterialGraphOutput = outputUnion(MaterialGraphData);

// ---------- ue_animation_inspect（animation.inspect，0.2.0 Batch 2） ----------

const AnimationInspectData = looseObject({
  assetPath: z.string().optional(),
  class: z.string().optional(),
  playLength: z.number().optional(),
  skeleton: z.string().nullable().optional(),
  numFrames: z.number().optional(),
  frameRate: z.number().optional(),
  boneTrackCount: z.number().optional(),
  floatCurveCount: z.number().optional(),
  notifyCount: z.number().optional(),
  rootMotion: z.boolean().optional(),
  notifies: z.array(looseObject({})).optional(),
  boneCount: z.number().optional(),
  bones: z.array(looseObject({})).optional(),
  axes: z.array(looseObject({})).optional(),
  samples: z.array(looseObject({})).optional(),
  sections: z.array(looseObject({})).optional(),
  slots: z.array(z.string()).optional(),
  unavailable: z.array(looseObject({})).optional(),
});

export const AnimationInspectOutput = outputUnion(AnimationInspectData);

// ---------- ue_animation_blueprint（animation.blueprint，0.2.0 Batch 2） ----------

const AnimationBlueprintData = looseObject({
  blueprintPath: z.string().optional(),
  targetSkeleton: z.string().nullable().optional(),
  animGraphNodes: z.array(looseObject({})).optional(),
  nodeCount: z.number().optional(),
  stateMachines: z.array(looseObject({})).optional(),
  variables: z.array(looseObject({})).optional(),
  variablesUnavailable: z.string().optional(),
  unavailable: z.array(looseObject({})).optional(),
});

export const AnimationBlueprintOutput = outputUnion(AnimationBlueprintData);

// ---------- ue_runtime_query（runtime.query，0.2.0） ----------

const RuntimeQueryData = looseObject({
  count: z.number().optional(),
  actors: z.array(looseObject({})).optional(),
  widgets: z.array(looseObject({})).optional(),
  name: z.string().optional(),
  widgetName: z.string().optional(),
  actorName: z.string().optional(),
  location: looseObject({}).optional(),
  rotation: looseObject({}).optional(),
  scale: looseObject({}).optional(),
  components: z.array(z.string()).optional(),
  // action="animation"（Batch 2）：每个 SkeletalMeshComponent 的动画状态
  meshes: z.array(looseObject({})).optional(),
});

export const RuntimeQueryOutput = outputUnion(RuntimeQueryData);

// ---------- §5.7 ue_viewport_capture ----------

const ViewportCaptureData = looseObject({
  path: z.string().optional(),
  width: z.number().optional(),
  height: z.number().optional(),
  format: z.enum(["png", "jpeg"]).optional(),
  bytes: z.number().optional(),
  capturedAt: z.string().optional(),
  // D1：activateWindow 请求时 Bridge 返回的置前信息（字段与 _activation_payload 对齐；
  // 未请求时仅 {requested:false}）。
  activation: looseObject({
    requested: z.boolean().optional(),
    ok: z.boolean().optional(),
    alreadyForeground: z.boolean().optional(),
    hwnd: z.number().optional(),
    editorPid: z.number().optional(),
    foregroundPid: z.number().optional(),
    isIconic: z.boolean().optional(),
  }).optional(),
  // 向前兼容：桥接直接返回 base64 时（tools/viewportCapture.ts CaptureData）
  base64Data: z.string().optional(),
  // P2-12：被截 PIE 窗口/视口标识（"viewport=WxH;title=<窗口标题>"），多编辑器时确认目标
  captureTarget: z.string().optional(),
  pieWorldPath: z.string().optional(),
  captureMethod: z.string().optional(),
  containsUMG: z.boolean().optional(),
});

export const ViewportCaptureOutput = outputUnion(ViewportCaptureData);

// ---------- §5.8 ue_console_command ----------

const ConsoleCommandData = looseObject({
  command: z.string().optional(),
  dispatched: z.boolean().optional(),
  output: z.unknown().optional(),
  outputAvailable: z.boolean().optional(),
});

export const ConsoleCommandOutput = outputUnion(ConsoleCommandData);

// ---------- §5.9 ue_python_exec ----------

const PythonExecData = looseObject({
  mode: z.enum(["exec", "eval"]).optional(),
  result: z.unknown().optional(),
  stdout: z.string().optional(),
  stderr: z.string().optional(),
  durationMs: z.number().optional(),
  timedOut: z.boolean().optional(),
});

export const PythonExecOutput = outputUnion(PythonExecData);

// ---------- §5.10 ue_blueprint（data 随 action 变化） ----------

const BlueprintData = looseObject({
  blueprintPath: z.string().optional(),
  parentClass: z.string().optional(),
  variables: z.array(z.record(z.unknown())).optional(),
  components: z.array(z.record(z.unknown())).optional(),
  graphs: z.array(z.record(z.unknown())).optional(),
  interfaces: z.array(z.record(z.unknown())).optional(),
  nodes: z.array(z.record(z.unknown())).optional(),
  compiled: z.boolean().optional(),
  compileState: looseObject({
    status: z.string().optional(),
    errors: z.number().optional(),
    warnings: z.number().optional(),
  }).optional(),
});

export const BlueprintOutput = outputUnion(BlueprintData);

// ---------- ue_pie_control（§pie.control；data 形态与 Bridge 契约对齐） ----------

const PieControlData = looseObject({
  action: z.enum(["start", "stop", "restart", "status"]).optional(),
  isPieRunning: z.boolean().optional(),
  isSimulating: z.boolean().optional(),
  world: z.string().nullable().optional(),
  startedAt: z.string().nullable().optional(),
  durationMs: z.number().optional(),
});

export const PieControlOutput = outputUnion(PieControlData);

// ---------- ue_umg_control（§umg.control；data 形态与 Bridge 契约对齐） ----------

const UmgControlData = looseObject({
  action: z
    .enum([
      "list",
      "describe",
      "create",
      "delete",
      "compile",
      "save",
      "add_widget",
      "remove_widget",
      "set_root",
      "set_widget_property",
    ])
    .optional(),
  total: z.number().optional(),
  returned: z.number().optional(),
  truncated: z.boolean().optional(),
  widgets: z.array(looseObject({})).optional(),
  path: z.string().optional(),
  name: z.string().optional(),
  packageName: z.string().optional(),
  className: z.string().optional(),
  generatedClass: z.string().nullable().optional(),
  deleted: z.boolean().optional(),
  compiled: z.boolean().optional(),
  saved: z.boolean().optional(),
});

export const UmgControlOutput = outputUnion(UmgControlData);

// ---------- ue_policy_explain（纯服务端信息，data 为可见性矩阵 + bridge 状态） ----------

const PolicyExplainData = looseObject({
  mode: z.enum(["read-only", "standard", "full"]).optional(),
  allowDestructive: z.boolean().optional(),
  allowConsole: z.boolean().optional(),
  allowExec: z.boolean().optional(),
  tools: z
    .array(
      looseObject({
        name: z.string().optional(),
        visible: z.boolean().optional(),
        gate: z.string().optional(),
        reason: z.string().optional(),
        allowedActions: z.array(z.string()).optional(),
      }),
    )
    .optional(),
  bridge: looseObject({
    connected: z.boolean().optional(),
    url: z.string().optional(),
    ueVersion: z.string().optional(),
    pluginVersion: z.string().optional(),
    projectDir: z.string().optional(),
    note: z.string().optional(),
  }).optional(),
});

export const PolicyExplainOutput = outputUnion(PolicyExplainData);

// ---------- 通用原语（2026-10-30）：ue_reflect / ue_call_function / ue_log_query ----------

const ReflectData = looseObject({
  target: z.string().optional(),
  targetClass: z.string().optional(),
  functions: z
    .array(
      looseObject({
        name: z.string().optional(),
        pythonName: z.string().optional(),
        paramCount: z.number().nullable().optional(),
        inherited: z.boolean().optional(),
      }),
    )
    .optional(),
  truncated: z.boolean().optional(),
});

export const ReflectOutput = outputUnion(ReflectData);

const CallFunctionData = looseObject({
  target: z.string().optional(),
  function: z.string().optional(),
  returned: z.unknown().optional(),
  returnedVoid: z.boolean().optional(),
  durationMs: z.number().optional(),
  // D4 预留：captureLog:true 时 Bridge 返回调用窗口内抓到的日志行（0.1.5 落地）
  logLines: z
    .array(
      looseObject({
        lineNo: z.number().optional(),
        level: z.string().optional(),
        text: z.string().optional(),
      }),
    )
    .optional(),
});

export const CallFunctionOutput = outputUnion(CallFunctionData);

// ---------- ue_set_property（object.set_property，0.2.0 Batch 3 / P1-8） ----------

const SetPropertyData = looseObject({
  target: z.string().optional(),
  property: z.string().optional(),
  value: z.string().optional(),
  written: z.boolean().optional(),
  propertyType: z.string().optional(),
  readBack: z.string().optional(),
});

export const SetPropertyOutput = outputUnion(SetPropertyData);

// ---------- ue_asset_manage（asset.manage，0.2.0 Batch 4 / P1-7） ----------

const AssetManageData = looseObject({
  action: z.string().optional(),
  assetType: z.string().optional(),
  path: z.string().optional(),
  name: z.string().optional(),
  packageName: z.string().optional(),
  compiled: z.boolean().optional(),
  filePath: z.string().optional(),
  destinationPath: z.string().optional(),
  importedPaths: z.array(z.string()).optional(),
  count: z.number().optional(),
  newPath: z.string().optional(),
  renamed: z.boolean().optional(),
  moved: z.boolean().optional(),
  copied: z.boolean().optional(),
  deleted: z.boolean().optional(),
  saved: z.boolean().optional(),
});

export const AssetManageOutput = outputUnion(AssetManageData);

// ---------- ue_blueprint_edit（blueprint.edit，0.2.0 Batch 4 / P1-6） ----------

const BlueprintEditData = looseObject({
  action: z.string().optional(),
  blueprintPath: z.string().optional(),
  graphName: z.string().optional(),
  nodeName: z.string().optional(),
  nodeType: z.string().optional(),
  sourceNode: z.string().optional(),
  sourcePin: z.string().optional(),
  targetNode: z.string().optional(),
  targetPin: z.string().optional(),
  edited: z.boolean().optional(),
  deleted: z.boolean().optional(),
  compiled: z.boolean().optional(),
});

export const BlueprintEditOutput = outputUnion(BlueprintEditData);

// ---------- ue_umg_runtime（umg.runtime，0.2.0 Batch 4 / P1-9） ----------

const UmgRuntimeData = looseObject({
  widgets: z.array(looseObject({
    name: z.string().optional(),
    class: z.string().optional(),
    visibility: z.string().optional(),
  })).optional(),
  count: z.number().optional(),
  widgetName: z.string().optional(),
  childName: z.string().optional(),
  text: z.string().optional(),
  written: z.boolean().optional(),
});

export const UmgRuntimeOutput = outputUnion(UmgRuntimeData);

// ---------- ue_event_wait（event.wait_for，0.2.0 Batch 4 / P1-10） ----------

const EventWaitData = looseObject({
  found: z.boolean().optional(),
  marker: z.string().optional(),
  logPath: z.string().optional(),
  line: z.string().optional(),
  reason: z.string().optional(),
  polls: z.number().optional(),
  elapsedMs: z.number().optional(),
  timeoutMs: z.number().optional(),
});

export const EventWaitOutput = outputUnion(EventWaitData);

const LogQueryData = looseObject({
  logPath: z.string().optional(),
  scannedLines: z.number().optional(),
  matched: z.number().optional(),
  truncated: z.boolean().optional(),
  lines: z
    .array(
      looseObject({
        lineNo: z.number().optional(),
        level: z.string().optional(),
        text: z.string().optional(),
      }),
    )
    .optional(),
  crash: z
    .object({
      startLine: z.number().optional(),
      block: z.array(z.string()).optional(),
    })
    .nullable()
    .optional(),
});

export const LogQueryOutput = outputUnion(LogQueryData);

const InputInjectData = looseObject({
  action: z.string().optional(),
  injected: z.boolean().optional(),
  key: z.string().optional(),
  button: z.string().optional(),
  pressed: z.boolean().optional(),
  x: z.number().optional(),
  y: z.number().optional(),
  /** R4 P1-3/P2-10：输入目标诊断快照（pie/targetWorld/playerController/pawn/
   *  foreground/viewportWindow/keyboardFocusedWidget/viewportFocused/mouseCaptureMode） */
  context: z.record(z.union([z.string(), z.number()])).optional(),
});

export const InputInjectOutput = outputUnion(InputInjectData);

const ProjectCheckData = looseObject({
  projectDir: z.string().optional(),
  ok: z.boolean().optional(),
  errorCount: z.number().optional(),
  warningCount: z.number().optional(),
  findings: z
    .array(
      looseObject({
        severity: z.string().optional(),
        code: z.string().optional(),
        message: z.string().optional(),
      }),
    )
    .optional(),
});

export const ProjectCheckOutput = outputUnion(ProjectCheckData);

// ---------- ue_project_settings（project.settings，0.2.0 Batch 3 / P1-8） ----------

const ProjectSettingsData = looseObject({
  projectDir: z.string().optional(),
  settings: z.record(z.record(z.string())).optional(),
  /** R4 P1-2：规范化后的 UE 数组配置（+ / . / - / ! 按文件序应用），组名 -> 基键 -> 值列表 */
  arrays: z.record(z.record(z.array(z.string()))).optional(),
  writableKeys: z.array(z.string()).optional(),
  /** R4 P1-8：可写 UE 数组键白名单 */
  arrayWritableKeys: z.array(z.string()).optional(),
  key: z.string().optional(),
  value: z.string().optional(),
  written: z.boolean().optional(),
  config: z.string().optional(),
  /** R4 P1-8：array_add/array_remove 结果 */
  array: z.array(z.string()).optional(),
  alreadyPresent: z.boolean().optional(),
  alreadyAbsent: z.boolean().optional(),
  removed: z.boolean().optional(),
});

export const ProjectSettingsOutput = outputUnion(ProjectSettingsData);

/** 全目录 data schema（供 Server 侧构造 MCP 规范要求的根层级 type:"object" outputSchema，
 *  见 packages/server/src/mcp/outputSchema.ts；新增工具缺 data schema 会编译失败） */
export const TOOL_OUTPUT_DATA_SCHEMAS: Record<ToolName, z.ZodTypeAny> = {
  ue_editor_status: StatusData,
  ue_actor_query: ActorQueryData,
  ue_actor_edit: ActorEditData,
  ue_level_control: LevelControlData,
  ue_asset_search: AssetSearchData,
  ue_asset_detail: AssetDetailData,
  ue_asset_manage: AssetManageData,
  ue_material_params: MaterialParamsData,
  ue_material_graph: MaterialGraphData,
  ue_animation_inspect: AnimationInspectData,
  ue_animation_blueprint: AnimationBlueprintData,
  ue_runtime_query: RuntimeQueryData,
  ue_viewport_capture: ViewportCaptureData,
  ue_console_command: ConsoleCommandData,
  ue_python_exec: PythonExecData,
  ue_blueprint: BlueprintData,
  ue_blueprint_edit: BlueprintEditData,
  ue_pie_control: PieControlData,
  ue_input: InputInjectData,
  ue_umg_control: UmgControlData,
  ue_umg_runtime: UmgRuntimeData,
  ue_policy_explain: PolicyExplainData,
  ue_reflect: ReflectData,
  ue_call_function: CallFunctionData,
  ue_set_property: SetPropertyData,
  ue_log_query: LogQueryData,
  ue_event_wait: EventWaitData,
  ue_project_check: ProjectCheckData,
  ue_project_settings: ProjectSettingsData,
};

/** 全目录 outputSchema（成功/失败双形态 union，parse 级真值供测试使用）。
 *  注意：不能直接把该 union 作为 tools/list 的 outputSchema 发布——MCP 规范与
 *  SDK ToolSchema 要求 outputSchema 根层级 type:"object"（anyOf 顶层会被
 *  ListToolsResultSchema 打回）。发布形态由 Server 侧 toolOutputJsonSchema 构造。 */
export const TOOL_OUTPUT_SCHEMAS: Record<ToolName, z.ZodTypeAny> = Object.fromEntries(
  (Object.keys(TOOL_OUTPUT_DATA_SCHEMAS) as ToolName[]).map((n) => [
    n,
    outputUnion(TOOL_OUTPUT_DATA_SCHEMAS[n]),
  ]),
) as unknown as Record<ToolName, z.ZodTypeAny>;
