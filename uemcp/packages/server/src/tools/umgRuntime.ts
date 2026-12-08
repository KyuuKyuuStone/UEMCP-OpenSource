// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_umg_runtime（umg.runtime，0.2.0 Batch 4 / P1-9）：运行时刷新已上屏控件。
 * list/get_text 只读；set_text 写（allowWrite + server.policy 双门）。需运行中 PIE + C++ 模块。
 * read-only 收窄为 list/get_text。持久数据/事件绑定属运行时逻辑，归 C++/蓝图。
 */
import { UMG_RUNTIME_WRITE_ACTIONS, umgRuntimeInputSchema } from "@uemcp/shared";
import type { z } from "zod";
import { narrowedActions, type PolicyState } from "../policy.js";
import { auditCall, errResult, invalidArgument, makeMeta, okResult, toolError, type ToolContext, type ToolDef } from "./common.js";
import { summarizeArgs } from "../audit.js";

type UmgRuntimeArgs = z.infer<ReturnType<typeof umgRuntimeInputSchema>>;

export const umgRuntimeTool: ToolDef = {
  name: "ue_umg_runtime",
  rpcMethod: "umg.runtime",
  title: "Runtime UMG Refresh (live PIE widgets)",
  description:
    "Refresh widgets already displayed in a running PIE session (not the asset tree). 'list' enumerates live UUserWidget instances; 'get_text' reads a TextBlock child's text; 'set_text' updates it at runtime so a displayed HUD can be refreshed without rebuilding the widget. Requires a running PIE session and the UEMCPRuntime C++ module. 'set_text' is a write gated by allowWrite; read-only policy narrows to list/get_text. Changes are NOT persisted to the asset. Persistent data/event bindings are runtime gameplay logic and belong in C++/Blueprint, not the bridge.",
  timeoutMs: 30000,
  schemaFor(p: PolicyState) {
    return umgRuntimeInputSchema(narrowedActions(umgRuntimeTool.name, p) ?? undefined);
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const schema = umgRuntimeInputSchema(narrowedActions(umgRuntimeTool.name, ctx.policy));
    const parsed = schema.safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const args = parsed.data as UmgRuntimeArgs;
    const isWrite = UMG_RUNTIME_WRITE_ACTIONS.has(args.action);
    if (ctx.policy.mode === "read-only" && isWrite) {
      return errResult(
        toolError("PERMISSION_DENIED", "Write action not allowed under read-only policy", { gate: "server.policy" }),
        makeMeta(ctx, started),
      );
    }
    const res = await ctx.bridge.call("umg.runtime", args as unknown as Record<string, unknown>, umgRuntimeTool.timeoutMs, { retriable: !isWrite });
    const meta = makeMeta(ctx, started);
    if (isWrite) {
      await auditCall(ctx, {
        tool: umgRuntimeTool.name,
        rpcMethod: umgRuntimeTool.rpcMethod,
        requestId: meta.requestId,
        durationMs: meta.durationMs,
        ok: res.ok,
        errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
        decision: "allowed",
        argsSummary: summarizeArgs(umgRuntimeTool.name, rawArgs),
        errorDetails: res.error?.details,
      });
    }
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { written?: boolean; count?: number; text?: string };
    const summary = data.written
      ? "live widget text updated"
      : args.action === "list"
        ? `${data.count ?? 0} live widget(s)`
        : `text=${data.text ?? ""}`;
    return okResult(umgRuntimeTool.name, summary, res.data, res.warnings, meta);
  },
};