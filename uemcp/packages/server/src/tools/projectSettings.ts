// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_project_settings（project.settings，0.2.0 Batch 3 / P1-8）：工程配置只读 + 白名单安全写。
 * read 返回 ini 配置组（默认地图/GameMode/输入/碰撞/cook/渲染）；set 仅写白名单标量键（allowWrite +
 * server.policy 双门）。纯 ini 编辑，无通用 UPROPERTY 反射。read-only 收窄为 read。
 */
import { PROJECT_SETTINGS_WRITE_ACTIONS, projectSettingsInputSchema } from "@uemcp/shared";
import type { z } from "zod";
import { narrowedActions, type PolicyState } from "../policy.js";
import { auditCall, errResult, invalidArgument, makeMeta, okResult, toolError, type ToolContext, type ToolDef } from "./common.js";
import { summarizeArgs } from "../audit.js";

type ProjectSettingsArgs = z.infer<ReturnType<typeof projectSettingsInputSchema>>;

export const projectSettingsTool: ToolDef = {
  name: "ue_project_settings",
  rpcMethod: "project.settings",
  title: "Project Settings Read / Safe Write",
  description:
    "Read project configuration (action 'read' returns GameMapsSettings/CookerSettings/RendererSettings/InputSettings/CollisionProfile/ProjectSettings ini groups, normalized UE array values in 'arrays', plus writableKeys/arrayWritableKeys), write a whitelisted scalar config key (action 'set' with key/value, e.g. GameMapsSettings.GameDefaultMap), or append/remove a whitelisted UE array entry (actions 'array_add'/'array_remove', e.g. key CookerSettings.DirectoriesToAlwaysCook with value '(Path=\"/Engine/BasicShapes\")'; idempotent, format-validated, normalized read-back). All writes are gated by allowWrite; only whitelisted keys are writable (anything else raises INVALID_ARGUMENT with the available keys). Pure ini editing — no generic UPROPERTY reflection. Read-only policy narrows to 'read'. Not available during PIE.",
  timeoutMs: 30000,
  schemaFor(p: PolicyState) {
    return projectSettingsInputSchema(narrowedActions(projectSettingsTool.name, p) ?? undefined);
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const schema = projectSettingsInputSchema(narrowedActions(projectSettingsTool.name, ctx.policy));
    const parsed = schema.safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const args = parsed.data as ProjectSettingsArgs;
    const isWrite = PROJECT_SETTINGS_WRITE_ACTIONS.has(args.action);
    if (ctx.policy.mode === "read-only" && isWrite) {
      return errResult(
        toolError("PERMISSION_DENIED", "Write action not allowed under read-only policy", { gate: "server.policy" }),
        makeMeta(ctx, started),
      );
    }
    const res = await ctx.bridge.call("project.settings", args as unknown as Record<string, unknown>, projectSettingsTool.timeoutMs, { retriable: !isWrite });
    const meta = makeMeta(ctx, started);
    if (isWrite) {
      await auditCall(ctx, {
        tool: projectSettingsTool.name,
        rpcMethod: projectSettingsTool.rpcMethod,
        requestId: meta.requestId,
        durationMs: meta.durationMs,
        ok: res.ok,
        errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
        decision: "allowed",
        argsSummary: summarizeArgs(projectSettingsTool.name, rawArgs),
        errorDetails: res.error?.details,
      });
    }
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { written?: boolean; key?: string };
    return okResult(
      projectSettingsTool.name,
      data.written ? `project setting ${data.key} written` : "project settings read",
      res.data,
      res.warnings,
      meta,
    );
  },
};