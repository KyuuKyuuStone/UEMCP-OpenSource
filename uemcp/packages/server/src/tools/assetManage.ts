// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_asset_manage（asset.manage，0.2.0 Batch 4 / P1-7）：资产创建/导入/管理。
 * 白名单 create + import（FBX/PNG/WAV 等）+ rename/move/copy/delete(confirm)/save。
 * 全部为写（allowWrite）；read-only 不注册；delete 需 confirm。blueprint 类不自动编译（P0-3）。
 */
import { assetManageInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const assetManageTool: ToolDef = {
  name: "ue_asset_manage",
  rpcMethod: "asset.manage",
  title: "Manage Assets (create / import / rename / move / copy / delete / save)",
  description:
    "Bounded asset pipeline so callers stop reaching for raw python.exec. create: whitelist asset types (material, material_instance, niagara_system, sound_cue, curve_float, data_asset, blueprint, widget_blueprint) via AssetTools factories; blueprint-ish types are NOT auto-compiled (UE 5.7 heavy-scene crash) and return compiled:false + CREATE_NOT_COMPILED. import: FBX/PNG/JPG/WAV/OGG/TGA/BMP/EXR via AssetImportTask (empty result carries a reason code). rename/move/copy/delete/save via EditorAssetLibrary; delete is destructive and requires confirm=true. All actions require allowWrite; not registered under read-only policy.",
  timeoutMs: 120000,
  schemaFor() {
    return assetManageInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = assetManageInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("asset.manage", parsed.data as Record<string, unknown>, assetManageTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: assetManageTool.name,
      rpcMethod: assetManageTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(assetManageTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { action?: string; path?: string; newPath?: string; count?: number };
    const summary =
      data.action === "import"
        ? `imported ${data.count ?? 0} asset(s)`
        : `${data.action ?? "ok"} ${data.newPath ?? data.path ?? ""}`.trim();
    return okResult(assetManageTool.name, summary, res.data, res.warnings, meta);
  },
};