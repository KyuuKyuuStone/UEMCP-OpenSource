// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_animation_blueprint（animation.blueprint，0.2.0 Batch 2）：AnimBlueprint 只读 introspection。
 * targetSkeleton（Python）+ AnimGraph 节点 / 状态机（C++）；variables 在引擎 Python 受保护，
 * 返回原因码而非空列表。include 可选 skeleton/nodes/stateMachines/variables。纯只读。
 */
import { animationBlueprintInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const animationBlueprintTool: ToolDef = {
  name: "ue_animation_blueprint",
  rpcMethod: "animation.blueprint",
  title: "Inspect Animation Blueprint",
  description:
    "Read an AnimBlueprint: targetSkeleton (Python-reachable), AnimGraph node list and state-machine states (need the UEMCPRuntime C++ module), and variables (protected in engine Python — reported with a reason code, not a hollow empty list). 'include' selects skeleton/nodes/stateMachines/variables (default all). Missing graph or C++ module carries an 'unavailable' reason + warning. Non-AnimBlueprint assets raise NOT_AN_ANIM_BLUEPRINT. Read-only; run outside PIE.",
  timeoutMs: 30000,
  schemaFor() {
    return animationBlueprintInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = animationBlueprintInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("animation.blueprint", parsed.data as Record<string, unknown>, animationBlueprintTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: animationBlueprintTool.name,
      rpcMethod: animationBlueprintTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(animationBlueprintTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { nodeCount?: number; unavailable?: unknown[] };
    const partial = Array.isArray(data.unavailable) && data.unavailable.length > 0;
    return okResult(
      animationBlueprintTool.name,
      `animation blueprint returned ${data.nodeCount ?? 0} node(s)${partial ? " (partial)" : ""}`,
      res.data,
      res.warnings,
      meta,
    );
  },
};