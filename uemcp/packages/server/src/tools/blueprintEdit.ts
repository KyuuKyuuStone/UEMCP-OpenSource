// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_blueprint_edit（blueprint.edit，0.2.0 Batch 4 / P1-6）：蓝图图节点编辑。
 * add_node/connect/disconnect/delete_node，由 UEMCPRuntime C++ 实现（P0-3 安全约束）。
 * allowWrite + confirm 双门；read-only 不注册；不自动编译/保存（调用方显式 compile）。
 */
import { blueprintEditInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const blueprintEditTool: ToolDef = {
  name: "ue_blueprint_edit",
  rpcMethod: "blueprint.edit",
  title: "Edit Blueprint Graph (add / connect / disconnect / delete nodes)",
  description:
    "Edit a blueprint's node graph — the master gate for AI logic editing. add_node creates a bounded node type (knot, comment, variable_get, variable_set, call_function, event; call_function/event resolve on the blueprint parent class); connect/disconnect link or break pins between existing nodes (source must be an output pin, target an input pin); delete_node removes a node. Backed by the UEMCPRuntime C++ module with FScopedTransaction + pointer validation (P0-3 crash-safety). Requires allowWrite AND confirm=true (structural change), a loaded blueprint, and the C++ module. Edits are NOT auto-compiled or auto-saved — run ue_blueprint action=compile afterwards in a clean scene. Not registered under read-only policy.",
  timeoutMs: 60000,
  schemaFor() {
    return blueprintEditInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = blueprintEditInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("blueprint.edit", parsed.data as Record<string, unknown>, blueprintEditTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: blueprintEditTool.name,
      rpcMethod: blueprintEditTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(blueprintEditTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { action?: string; nodeName?: string };
    return okResult(
      blueprintEditTool.name,
      `${data.action ?? "edit"} ok${data.nodeName ? " " + data.nodeName : ""} (not compiled)`,
      res.data,
      res.warnings,
      meta,
    );
  },
};