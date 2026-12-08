// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_asset_detail（asset.detail，0.2.0 Batch 3 / P1-5）：任意资产结构化只读元数据。
 * identity + diskSize + 可读属性（C++ ExportText，纯属性内存读，不调用函数）+ 可选依赖/引用。
 * 缺 C++ 模块时属性带 unavailable 原因码。纯只读，PIE 外运行（资产 load 在 PIE 中返回 None）。
 */
import { assetDetailInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const assetDetailTool: ToolDef = {
  name: "ue_asset_detail",
  rpcMethod: "asset.detail",
  title: "Inspect Asset Detail",
  description:
    "Read structured metadata for any asset: identity (class/classPath/packageName/assetName), diskSize, readable properties (name/type/value via the UEMCPRuntime C++ module's safe ExportText — pure property read, never invokes functions), and optional dependency/referencer package lists from the asset registry. Without the C++ module, identity + relations still return and properties carry an 'unavailable' reason code (never a silent empty success). Missing asset raises ASSET_NOT_FOUND. Read-only; run outside PIE.",
  timeoutMs: 30000,
  schemaFor() {
    return assetDetailInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = assetDetailInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("asset.detail", parsed.data as Record<string, unknown>, assetDetailTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: assetDetailTool.name,
      rpcMethod: assetDetailTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(assetDetailTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { class?: string; propertyCount?: number; unavailable?: unknown[] };
    const partial = Array.isArray(data.unavailable) && data.unavailable.length > 0;
    return okResult(
      assetDetailTool.name,
      `asset detail ${data.class ?? ""} (${data.propertyCount ?? 0} properties)${partial ? " (partial)" : ""}`,
      res.data,
      res.warnings,
      meta,
    );
  },
};