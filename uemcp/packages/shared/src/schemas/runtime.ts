// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_runtime_query（runtime.query，0.2.0）：PIE 运行时只读探针。 */
export const RUNTIME_ACTIONS = ["actors", "actor_state", "widgets", "widget_tree", "animation"] as const;

export function runtimeInputSchema() {
  return z
    .object({
      action: z.enum(RUNTIME_ACTIONS),
      classFilter: z.string().max(256).optional(),
      actorName: z.string().max(256).optional(),
      widgetName: z.string().max(256).optional(),
    })
    .strict();
}

export const RuntimeQueryInput = runtimeInputSchema();
export type RuntimeQueryInputT = z.infer<typeof RuntimeQueryInput>;