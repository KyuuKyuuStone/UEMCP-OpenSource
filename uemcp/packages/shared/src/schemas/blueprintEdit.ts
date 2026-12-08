// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_blueprint_edit（blueprint.edit，0.2.0 Batch 4 / P1-6）：蓝图图节点编辑。
 *  add_node（knot/comment/variable_get/variable_set/call_function/event）/connect/
 *  disconnect/delete_node。由 UEMCPRuntime C++ 实现（P0-3 安全约束：已加载蓝图 +
 *  事务 + 指针校验）。allowWrite + confirm 双门；read-only 不注册；不自动编译/保存。 */
export const BLUEPRINT_EDIT_ACTIONS = ["add_node", "connect", "disconnect", "delete_node"] as const;

export const BLUEPRINT_NODE_TYPES = [
  "knot",
  "comment",
  "variable_get",
  "variable_set",
  "call_function",
  "event",
] as const;

export function blueprintEditInputSchema() {
  return z
    .object({
      action: z.enum(BLUEPRINT_EDIT_ACTIONS),
      blueprintPath: z.string().max(512),
      graphName: z.string().max(256),
      nodeType: z.enum(BLUEPRINT_NODE_TYPES).optional(),
      memberName: z.string().max(256).optional(),
      sourceNode: z.string().max(256).optional(),
      sourcePin: z.string().max(128).optional(),
      targetNode: z.string().max(256).optional(),
      targetPin: z.string().max(128).optional(),
      nodeName: z.string().max(256).optional(),
      confirm: z.boolean().default(false),
    })
    .strict();
}

export const BlueprintEditInput = blueprintEditInputSchema();
export type BlueprintEditInputT = z.infer<typeof BlueprintEditInput>;