// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_umg_control（§umg.control，0.1.7 UMG 工具）：
 * UMG WidgetBlueprint 资产级生命周期 list/describe/create/delete/compile/save。
 * - 恒注册；read-only 下 action 收窄为 list/describe（narrowedActions → READ_ONLY_UMG_ACTIONS）；
 * - create/delete/compile/save 为写操作：server policy != read-only（schema 收窄 + 兜底门）
 *   且 bridge allowWrite=true（bridge 侧 PERMISSION_DENIED gate=bridge.allowWrite）；
 * - widget-tree 节点级动作（add_widget 等）在目录内但 bridge 恒拒
 *   CAPABILITY_UNAVAILABLE（umgTreeEdit）——UE Python 不暴露 widget_tree（5.7.4 探针实证）；
 * - 写动作进审计（与 pie.control 一致）；错误码沿用现有表，server 透传。
 */
import { UMG_WRITE_ACTIONS, umgInputSchema } from "@uemcp/shared";
import type { z } from "zod";
import { narrowedActions, type PolicyState } from "../policy.js";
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

type UmgArgs = z.infer<ReturnType<typeof umgInputSchema>>;

export const umgControlTool: ToolDef = {
  name: "ue_umg_control",
  rpcMethod: "umg.control",
  title: "UMG Widget Blueprint Control",
  description:
    "List / describe UMG WidgetBlueprint assets, or create / delete / compile / save them (write actions: server policy != read-only AND bridge allowWrite). Widget-tree node editing (add_widget etc.) is not exposed to UE Python and returns CAPABILITY_UNAVAILABLE. Asset paths look like /Game/UI/WBP_MyWidget.WBP_MyWidget.",
  timeoutMs: 30000,
  schemaFor(p: PolicyState) {
    return umgInputSchema(narrowedActions(umgControlTool.name, p) ?? undefined);
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const schema = umgInputSchema(narrowedActions(umgControlTool.name, ctx.policy));
    const parsed = schema.safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const args = parsed.data as UmgArgs;
    const isWrite = UMG_WRITE_ACTIONS.has(args.action);

    // 防御：read-only 下绕过 Schema 直达 handler 的写 action（§5.11）
    if (ctx.policy.mode === "read-only" && isWrite) {
      return errResult(
        toolError("PERMISSION_DENIED", "Write action not allowed under read-only policy", {
          gate: "server.policy",
        }),
        makeMeta(ctx, started),
      );
    }

    const res = await ctx.bridge.call("umg.control", args as unknown as Record<string, unknown>, umgControlTool.timeoutMs, { retriable: !isWrite });
    const meta = makeMeta(ctx, started);
    if (isWrite) {
      await auditCall(ctx, {
        tool: umgControlTool.name,
        rpcMethod: umgControlTool.rpcMethod,
        requestId: meta.requestId,
        durationMs: meta.durationMs,
        ok: res.ok,
        errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
        decision: "allowed",
        argsSummary: summarizeArgs(umgControlTool.name, rawArgs),
        errorDetails: res.error?.details,
      });
    }
    if (!res.ok) {
      return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    }
    return okResult(
      umgControlTool.name,
      summarizeOut(umgControlTool.name, res.data as Record<string, unknown>, res.warnings),
      res.data,
      res.warnings,
      meta,
    );
  },
};