// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_project_check（§project.check，0.1.8）：打包前就绪校验（只读）。
 * 检查 GameDefaultMap/GameMode 配置、cook 目录覆盖、静态光（未构建光照=>黑屏），
 * 并提醒编辑器 Python 不进打包。把「打包后才知道」的问题提前拦截。
 */
import { projectCheckInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const projectCheckTool: ToolDef = {
  name: "ue_project_check",
  rpcMethod: "project.check",
  title: "Pre-Packaging Check",
  description:
    "Read-only pre-packaging readiness check: default map / GameMode config, cook-directory coverage for engine assets referenced by code (BasicShapes/EngineFonts), static-mobility lights that need built lighting (else a packaged scene renders black), and a reminder that editor Python does not run in a packaged game. Returns findings with severity (error/warning/info).",
  timeoutMs: 30000,
  schemaFor() {
    return projectCheckInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = projectCheckInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("project.check", parsed.data as Record<string, unknown>, projectCheckTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: projectCheckTool.name,
      rpcMethod: projectCheckTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(projectCheckTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { ok?: boolean; errorCount?: number; warningCount?: number };
    return okResult(
      projectCheckTool.name,
      `${data.ok ? "OK" : "ISSUES"}: ${data.errorCount ?? 0} error(s), ${data.warningCount ?? 0} warning(s)`,
      res.data,
      res.warnings,
      meta,
    );
  },
};