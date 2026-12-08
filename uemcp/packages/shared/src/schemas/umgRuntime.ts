// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_umg_runtime（umg.runtime，0.2.0 Batch 4 / P1-9）：运行时刷新已上屏控件。
 *  list/get_text 只读；set_text 写（allowWrite）。需运行中的 PIE 会话 + C++ 模块。
 *  read-only 收窄为 list/get_text。持久数据/事件绑定属运行时逻辑，归 C++/蓝图。 */
export const UMG_RUNTIME_ACTIONS = ["list", "get_text", "set_text", "spawn"] as const;

export const READ_ONLY_UMG_RUNTIME_ACTIONS = ["list", "get_text"] as const;

export const UMG_RUNTIME_WRITE_ACTIONS: ReadonlySet<string> = new Set(["set_text", "spawn"]);

export function umgRuntimeInputSchema(actions: readonly string[] = UMG_RUNTIME_ACTIONS) {
  return z
    .object({
      action: z.enum(actions as [string, ...string[]]),
      widgetName: z.string().max(256).optional(),
      childName: z.string().max(256).optional(),
      text: z.string().max(2048).optional(),
      widgetClassPath: z.string().max(512).optional(),
    })
    .strict();
}

export const UmgRuntimeInput = umgRuntimeInputSchema();
export type UmgRuntimeInputT = z.infer<typeof UmgRuntimeInput>;