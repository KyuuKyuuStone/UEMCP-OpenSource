// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_input（§input.inject，0.1.8）：向运行中的 PIE 注入键鼠事件。
 * 需可选 UEMCPRuntime C++ 模块（UE Python 无输入注入 API）。注入动作为写类
 * （server policy != read-only 且 bridge allowWrite）；R4 新增 context 只读诊断
 * （bridge 侧免 allowWrite，server 侧仍随工具整体策略）。PIE 未运行或模块缺失时
 * bridge 返回明确错误（EDITOR_UNSAFE_STATE / CAPABILITY_UNAVAILABLE）。
 */
import { inputInjectInputSchema } from "@uemcp/shared";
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

export const inputInjectTool: ToolDef = {
  name: "ue_input",
  rpcMethod: "input.inject",
  title: "Inject PIE Input",
  description:
    "Inject key / mouse events into a running PIE session (action: key | mouse_move | mouse_button | context). Requires the UEMCPRuntime C++ module and a running PIE session. Injection is a write action: server policy != read-only AND bridge allowWrite; action=context is a read-only input-target diagnostic (foreground, viewportFocused, playerController, pawn, mouseCaptureMode, targetWorld). key uses UE key names (W/A/S/D, Up/Down/Left/Right, SpaceBar); mouse_button uses Left/Right/Middle with absolute x/y. injected=true means DELIVERED, not gameplay-consumed: every injection returns a context snapshot + INPUT_DELIVERY_NOT_CONSUMPTION warning; verify response with runtime.query / viewport.capture.",
  timeoutMs: 30000,
  schemaFor(_p: PolicyState) {
    return inputInjectInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    if (!isToolVisible(inputInjectTool.name, ctx.policy)) {
      return errResult(
        toolError("TOOL_DISABLED", "Tool not available under current policy/switches", {
          gate: toolDisabledGate(inputInjectTool.name, ctx.policy),
        }),
        makeMeta(ctx, started),
      );
    }
    const parsed = inputInjectInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    if (ctx.policy.mode === "read-only") {
      return errResult(
        toolError("PERMISSION_DENIED", "Input injection is a write action, not allowed under read-only policy", {
          gate: "server.policy",
        }),
        makeMeta(ctx, started),
      );
    }
    const res = await ctx.bridge.call("input.inject", parsed.data as Record<string, unknown>, inputInjectTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: inputInjectTool.name,
      rpcMethod: inputInjectTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(inputInjectTool.name, rawArgs),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    return okResult(
      inputInjectTool.name,
      summarizeOut(inputInjectTool.name, res.data as Record<string, unknown>, res.warnings),
      res.data,
      res.warnings,
      meta,
    );
  },
};