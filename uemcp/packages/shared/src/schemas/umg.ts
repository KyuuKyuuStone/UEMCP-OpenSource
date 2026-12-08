// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_umg_control（§umg.control）：WidgetBlueprint 资产级生命周期 + 节点级树编辑。
 *  read-only 下 action 收窄为 list/describe/list_widgets；
 *  create/delete/compile/save/add_widget/remove_widget/set_text 为写动作
 *  （server policy != read-only 且 bridge allowWrite）。
 *  树编辑（add_widget/remove_widget/set_text/list_widgets）由可选 UEMCPRuntime
 *  C++ 模块提供；模块缺失时 bridge 返回 CAPABILITY_UNAVAILABLE（umgTreeEdit）。 */
export const UMG_ACTIONS = [
  "list",
  "describe",
  "create",
  "delete",
  "compile",
  "save",
  "list_widgets",
  "add_widget",
  "remove_widget",
  "set_text",
] as const;
export const READ_ONLY_UMG_ACTIONS = ["list", "describe", "list_widgets"] as const;

export function umgInputSchema(actions: readonly string[] = UMG_ACTIONS) {
  return z
    .object({
      action: z.enum(actions as [string, ...string[]]),
      assetPath: z.string().min(1).max(512).optional(),
      name: z.string().min(1).max(64).optional(),
      packagePath: z.string().min(1).max(512).default("/Game"),
      limit: z.number().int().min(1).max(200).default(50),
      offset: z.number().int().min(0).max(100000).default(0),
      className: z.string().min(1).max(256).optional(),
      widgetName: z.string().min(1).max(64).optional(),
      parentName: z.string().max(64).optional(),
      text: z.string().max(4096).optional(),
    })
    .strict();
}

export const UmgControlInput = umgInputSchema();

export type UmgControlInputT = z.infer<typeof UmgControlInput>;

/** 写操作集合（含节点级树编辑）；list/describe/list_widgets 恒可用。 */
export const UMG_WRITE_ACTIONS: ReadonlySet<string> = new Set([
  "create",
  "delete",
  "compile",
  "save",
  "add_widget",
  "remove_widget",
  "set_text",
]);