// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_material_graph（material.graph，0.2.0）：材质节点图只读 introspection + 校验式 connect。 */
export const MATERIAL_GRAPH_ACTIONS = ["nodes", "pins", "connect"] as const;
export const READ_ONLY_MATERIAL_GRAPH_ACTIONS = ["nodes", "pins"] as const;

export function materialGraphInputSchema(
  actions: readonly string[] = MATERIAL_GRAPH_ACTIONS,
) {
  return z
    .object({
      action: z.enum(actions as [string, ...string[]]),
      materialPath: z.string().max(512),
      expressionName: z.string().max(256).optional(),
      fromExpression: z.string().max(256).optional(),
      outputName: z.string().max(128).optional(),
      toExpression: z.string().max(256).optional(),
      inputName: z.string().max(128).optional(),
    })
    .strict();
}

export const MaterialGraphInput = materialGraphInputSchema();
export type MaterialGraphInputT = z.infer<typeof MaterialGraphInput>;

export const MATERIAL_GRAPH_WRITE_ACTIONS: ReadonlySet<string> = new Set(["connect"]);