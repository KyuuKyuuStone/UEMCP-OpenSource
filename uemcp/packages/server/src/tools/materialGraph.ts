// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { MATERIAL_GRAPH_WRITE_ACTIONS, materialGraphInputSchema } from "@uemcp/shared";
import type { z } from "zod";
import { narrowedActions, type PolicyState } from "../policy.js";
import {
  auditCall,
  errResult,
  invalidArgument,
  makeMeta,
  okResult,
  toolError,
  type ToolContext,
  type ToolDef,
} from "./common.js";
import { summarizeArgs } from "../audit.js";

type MaterialGraphArgs = z.infer<ReturnType<typeof materialGraphInputSchema>>;

export const materialGraphTool: ToolDef = {
  name: "ue_material_graph",
  rpcMethod: "material.graph",
  title: "Material Graph Introspection / Connect",
  description:
    "Read a material's node graph and pin names, and connect expressions with validation. action 'nodes' lists expressions (index/class/name); 'pins' lists input/output pin names for expressionName; 'connect' links fromExpression.outputName -> toExpression.inputName and raises on an unknown pin instead of a silent False. Pin names are class-dependent: MaterialExpressionTextureSample's UV input is 'UVs', TextureSampleParameter2D's is 'Coordinates' — always read 'pins' first. Node/pin introspection needs the UEMCPRuntime C++ module and editor context (asset load returns None during PIE, so run outside PIE); 'connect' is a write action.",
  timeoutMs: 30000,
  schemaFor(p: PolicyState) {
    return materialGraphInputSchema(narrowedActions(materialGraphTool.name, p) ?? undefined);
  },
  async handle(ctx: ToolContext, rawArgs: Record<string, unknown>) {
    const started = Date.now();
    const schema = materialGraphInputSchema(narrowedActions(materialGraphTool.name, ctx.policy));
    const parsed = schema.safeParse(rawArgs);
    if (!parsed.success) {
      return errResult(invalidArgument(parsed.error), makeMeta(ctx, started));
    }
    const args = parsed.data as MaterialGraphArgs;
    const isWrite = MATERIAL_GRAPH_WRITE_ACTIONS.has(args.action);

    if (ctx.policy.mode === "read-only" && isWrite) {
      return errResult(
        toolError("PERMISSION_DENIED", "Write action not allowed under read-only policy", {
          gate: "server.policy",
        }),
        makeMeta(ctx, started),
      );
    }

    const res = await ctx.bridge.call("material.graph", args as unknown as Record<string, unknown>, materialGraphTool.timeoutMs, { retriable: !isWrite });
    const meta = makeMeta(ctx, started);
    if (isWrite) {
      await auditCall(ctx, {
        tool: materialGraphTool.name,
        rpcMethod: materialGraphTool.rpcMethod,
        requestId: meta.requestId,
        durationMs: meta.durationMs,
        ok: res.ok,
        errorCode: res.ok ? null : (res.error?.code ?? "INTERNAL"),
        decision: "allowed",
        argsSummary: summarizeArgs(materialGraphTool.name, rawArgs),
        errorDetails: res.error?.details,
      });
    }
    if (!res.ok) {
      return errResult(res.error ?? toolError("INTERNAL", "bridge call failed"), meta);
    }
    const data = res.data as { count?: number; connected?: boolean };
    return okResult(
      materialGraphTool.name,
      data.connected ? "expressions connected" : `material graph returned ${data.count ?? 0} item(s)`,
      res.data,
      res.warnings,
      meta,
    );
  },
};