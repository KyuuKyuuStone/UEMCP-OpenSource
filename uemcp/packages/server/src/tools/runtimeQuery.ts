// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_runtime_query（runtime.query，0.2.0）：PIE 运行时只读探针。
 * 读 live PlayWorld 的 actor/组件/UMG 状态，免去「C++ 打日志→打包→读 log」链。
 * 需要 UEMCPRuntime C++ 模块；缺失时 Bridge 返回 CAPABILITY_UNAVAILABLE。
 */
import { runtimeInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const runtimeQueryTool: ToolDef = {
  name: "ue_runtime_query",
  rpcMethod: "runtime.query",
  title: "Query PIE Runtime State",
  description:
    "Read live PIE runtime state through the UEMCPRuntime C++ module: action 'actors' lists PlayWorld actors (name/class/label/location, optional classFilter); 'actor_state' dumps one actor's transform + components (actorName required); 'widgets' lists live UUserWidget instances; 'widget_tree' lists a live widget's tree (widgetName required). Requires a running PIE session. Read-only.",
  timeoutMs: 30000,
  schemaFor() {
    return runtimeInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = runtimeInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("runtime.query", parsed.data as Record<string, unknown>, runtimeQueryTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: runtimeQueryTool.name,
      rpcMethod: runtimeQueryTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(runtimeQueryTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { count?: number; action?: string };
    return okResult(
      runtimeQueryTool.name,
      `runtime query returned ${data.count ?? 0} item(s)`,
      res.data,
      res.warnings,
      meta,
    );
  },
};