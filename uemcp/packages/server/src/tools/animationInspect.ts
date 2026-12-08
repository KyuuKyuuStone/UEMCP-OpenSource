// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * ue_animation_inspect（animation.inspect，0.2.0 Batch 2）：动画资产只读 introspection。
 * AnimSequence / BlendSpace / AnimMontage / Skeleton：Python 可达字段直读，受保护元数据
 * （帧数/帧率/notifies/骨骼树/轴/采样/section/slot）由 UEMCPRuntime C++ 补全；缺失时返回
 * unavailable 原因码 + 警告（绝不静默空成功）。纯只读，无 PIE 要求（资产读，PIE 中 load 返回 None）。
 */
import { animationInspectInputSchema } from "@uemcp/shared";
import { summarizeArgs } from "../audit.js";
import { auditCall, makeMeta, okResult, errResult, invalidArgument, toolError, type ToolContext, type ToolDef } from "./common.js";

export const animationInspectTool: ToolDef = {
  name: "ue_animation_inspect",
  rpcMethod: "animation.inspect",
  title: "Inspect Animation Asset",
  description:
    "Read an animation asset's metadata: AnimSequence (playLength/skeleton plus C++-only numFrames/frameRate/boneTracks/curves/notifies/rootMotion), Skeleton (bone tree), BlendSpace (axes/samples), AnimMontage (sections/slots). Python-reachable fields are always returned; protected fields need the UEMCPRuntime C++ module and otherwise carry an 'unavailable' reason code + warning (never a silent empty success). Unsupported classes raise UNSUPPORTED_ANIM_CLASS. Read-only; run outside PIE (asset load returns None during PIE).",
  timeoutMs: 30000,
  schemaFor() {
    return animationInspectInputSchema();
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const parsed = animationInspectInputSchema().safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const res = await ctx.bridge.call("animation.inspect", parsed.data as Record<string, unknown>, animationInspectTool.timeoutMs);
    const meta = makeMeta(ctx, started);
    await auditCall(ctx, {
      tool: animationInspectTool.name,
      rpcMethod: animationInspectTool.rpcMethod,
      requestId: meta.requestId,
      durationMs: meta.durationMs,
      ok: res.ok,
      errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
      decision: "allowed",
      argsSummary: summarizeArgs(animationInspectTool.name, parsed.data as Record<string, unknown>),
      errorDetails: res.error?.details,
    });
    if (!res.ok) return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    const data = res.data as { class?: string; unavailable?: unknown[] };
    const partial = Array.isArray(data.unavailable) && data.unavailable.length > 0;
    return okResult(
      animationInspectTool.name,
      `inspected ${data.class ?? "animation asset"}${partial ? " (partial metadata)" : ""}`,
      res.data,
      res.warnings,
      meta,
    );
  },
};