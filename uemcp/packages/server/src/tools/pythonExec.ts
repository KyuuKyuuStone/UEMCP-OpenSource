// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { PythonExecInput } from "@uemcp/shared";
import { isToolVisible, toolDisabledGate, type PolicyState } from "../policy.js";
import {
  auditCall,
  errResult,
  invalidArgument,
  makeMeta,
  okResult,
  summarizeOut,
  toolError,
  type ToolContext,
  type ToolDef,
} from "./common.js";
import { summarizeArgs } from "../audit.js";

export const pythonExecTool: ToolDef = {
  name: "ue_python_exec",
  rpcMethod: "python.exec",
  title: "Execute Python in Editor",
  description:
    "Execute Python code on the editor game thread. P2: requires --policy full + --allow-exec (server) AND bridge allowExec. Enabling this equals handing the editor process to the caller; avoid infinite loops (timeouts cannot interrupt game-thread code). Audit records code hash only. " +
    "VERSION GUARDRAILS: (1) unreal.Rotator positional args are (Roll, Pitch, Yaw) — the OPPOSITE of C++ FRotator(Pitch, Yaw, Roll); ALWAYS use keywords unreal.Rotator(pitch=..., yaw=..., roll=...) or lights/cameras point the wrong way. (2) UE 5.4 Python lacks MaterialInstanceDynamic.create (use persistent MIC assets + MaterialEditingLibrary) and light classes are DirectionalLight/SkyLight/SkyAtmosphere (no Actor suffix). (3) Editor Python does NOT exist in a packaged game; runtime logic must be C++/Blueprint. " +
    "0.2.0: mode='eval' accepts a SINGLE expression only (no import/assignment) — use mode='exec' for multi-line code. print() is captured reliably; prefer resultExpression to return a value. A helper module is injected as 'uemcp': uemcp.load_or_create_asset(name, packagePath, cls, factory) is idempotent (never None for an existing asset), uemcp.save_asset(pathOrObject) uses the EditorAssetSubsystem instance, uemcp.purge(path) deletes + GC, and uemcp.material_expressions/expression_pins/connect give readable material graphs with validated connects (pin names are class-dependent: TextureSample='UVs', TextureSampleParameter2D='Coordinates'; read pins first). During PIE, editor-world APIs return None — use ue_runtime_query for live state.",
  timeoutMs: 120000, // 仅作声明上限参考（§2.6）：实际超时 = args.timeoutMs（§5.9 默认 10000）
  schemaFor(_p: PolicyState) {
    return PythonExecInput;
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    if (!isToolVisible(pythonExecTool.name, ctx.policy)) {
      return errResult(
        toolError("TOOL_DISABLED", "Tool not available under current policy/switches", {
          gate: toolDisabledGate(pythonExecTool.name, ctx.policy),
        }),
        makeMeta(ctx, started),
      );
    }
    const parsed = PythonExecInput.safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const args = parsed.data;
    // §5.9/§6.3-5 确认（Major-2）：elicitation 优先；客户端不支持时
    // --allow-exec 兼作策略级确认（工具可见本身已要求该开关）。
    const outcome = await ctx.elicit(
      "UEMCP requests executing arbitrary Python code inside the Unreal editor process. Allow?",
    );
    if (outcome === "declined") {
      const meta = makeMeta(ctx, started);
      await auditCall(ctx, {
        tool: pythonExecTool.name,
        rpcMethod: pythonExecTool.rpcMethod,
        requestId: meta.requestId,
        durationMs: meta.durationMs,
        ok: false,
        errorCode: "CONFIRMATION_DENIED",
        decision: "denied",
        confirmationMode: "elicitation",
        // B-3.6：用 zod 解析后的生效参数做摘要（mode 默认 exec 回填审计）
        argsSummary: summarizeArgs(pythonExecTool.name, args as unknown as Record<string, unknown>),
      });
      return errResult(
        toolError("CONFIRMATION_DENIED", "User declined the Python execution"),
        meta,
      );
    }
    const confirmationMode = outcome === "approved" ? "elicitation" : "policy";
    // m-3（§5.9）：超时语义回归 Schema 契约——用户可调 1000..120000（zod 约束），
    // 缺省 10000；client.ts 再按 §2.6 clamp 到 [1000,120000]。
    // 旧实现 Math.max(args.timeoutMs, 30000) 把 schema 默认值 10000 架空（用户传 10s
    // 也被抬到 30s），属语义冲突，已按审查建议移除 Server 端下限。
    // 写方法不自动重试的语义不变（未传 retriable，默认 false）。
    const res = await ctx.bridge.call("python.exec", args as unknown as Record<string, unknown>, args.timeoutMs);
    const meta = makeMeta(ctx, started);
    // §6.3-5：审计仅 hash/长度，永不记录源码（§6.5 红线）
    await auditCall(ctx, {
      tool: pythonExecTool.name,
      rpcMethod: pythonExecTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      confirmationMode,
      ...(confirmationMode === "policy" ? { confirmationSwitch: "--allow-exec" } : {}),
      // B-3.6：mode 回填——以 zod 解析后的生效参数做摘要（python.ts 默认 exec），
      // 修复历史记录 MODE_KEY 缺失；B-3.7：错误 details 仅提取 origin/stage，不记全文。
      argsSummary: summarizeArgs(pythonExecTool.name, args as unknown as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) {
      return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    }
    return okResult(
      pythonExecTool.name,
      summarizeOut(pythonExecTool.name, res.data as Record<string, unknown>, res.warnings),
      res.data,
      res.warnings,
      meta,
    );
  },
};
