// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_set_property（object.set_property，0.2.0 Batch 3 / P1-8）：安全 primitive UPROPERTY 写。
 * object.call 的低风险替代：仅写 primitive 标量属性，类型校验 + 回读；object/struct/array 拒绝。
 * allowWrite 门 + read-only 不注册；需 UEMCPRuntime C++ 模块。
 */
import { setPropertyInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const setPropertyTool: ToolDef = {
  name: "ue_set_property",
  rpcMethod: "object.set_property",
  title: "Set Object Property (safe primitive write)",
  description:
    "Write a primitive scalar UPROPERTY (bool/int/float/string/name/enum/byte) on a target object by name, with type validation and read-back verification — the low-risk alternative to ue_call_function. Object/struct/array properties are rejected for crash safety (raises INVALID_ARGUMENT). Requires the UEMCPRuntime C++ module (CAPABILITY_UNAVAILABLE otherwise) and allowWrite. Target resolves like ue_call_function (actor name / object path). Not registered under read-only policy.",
  timeoutMs: 30000,
  schemaFor() {
    return setPropertyInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = setPropertyInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("object.set_property", parsed.data as Record<string, unknown>, setPropertyTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: setPropertyTool.name,
      rpcMethod: setPropertyTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(setPropertyTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { property?: string; readBack?: string };
    return okResult(
      setPropertyTool.name,
      `property ${data.property ?? ""} written (readBack=${data.readBack ?? ""})`,
      res.data,
      res.warnings,
      meta,
    );
  },
};