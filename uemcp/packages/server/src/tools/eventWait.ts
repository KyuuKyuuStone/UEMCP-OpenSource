// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_event_wait（event.wait_for，0.2.0 Batch 4 / P1-10）：有界事件/完成面。
 * 轮询工程日志直到 marker 出现或超时；只读，恒可见。found:false 带 TIMEOUT 原因码。
 */
import { eventWaitInputSchema } from "@uemcp/shared";
import { makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const eventWaitTool: ToolDef = {
  name: "ue_event_wait",
  rpcMethod: "event.wait_for",
  title: "Wait For Log Event (bounded completion poll)",
  description:
    "Wait for an async operation to leave a trace in the project log instead of fire-and-forget guessing. Polls the log from its current end for a marker (regex) until it appears or timeoutMs elapses (max 30000). Returns found:true with the matching line, or found:false with reason TIMEOUT (never a silent empty success). Read-only file I/O; runs off the game thread so the bounded poll never blocks PIE. Use after console commands / PIE events / cook steps that log a completion marker.",
  timeoutMs: 35000,
  schemaFor() {
    return eventWaitInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = eventWaitInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("event.wait_for", parsed.data as Record<string, unknown>, eventWaitTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { found?: boolean; line?: string; reason?: string };
    return okResult(
      eventWaitTool.name,
      data.found ? `event found: ${data.line ?? ""}` : `event not found (${data.reason ?? "TIMEOUT"})`,
      res.data,
      res.warnings,
      meta,
    );
  },
};