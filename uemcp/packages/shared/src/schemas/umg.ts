import { z } from "zod";

/** ue_umg_control（§umg.control，0.1.7 UMG 工具）：WidgetBlueprint 资产级生命周期。
 *  read-only 下 action 收窄为 list/describe（与 level/material/blueprint/pie 同机制）；
 *  create/delete/compile/save 为写动作（server policy != read-only 且 bridge allowWrite）；
 *  widget-tree 节点级编辑由 bridge 返回 CAPABILITY_UNAVAILABLE（umgTreeEdit，P2 C++）。 */
export const UMG_ACTIONS = [
  "list",
  "describe",
  "create",
  "delete",
  "compile",
  "save",
  "add_widget",
  "remove_widget",
  "set_root",
  "set_widget_property",
] as const;
export const READ_ONLY_UMG_ACTIONS = ["list", "describe"] as const;

export function umgInputSchema(actions: readonly string[] = UMG_ACTIONS) {
  return z
    .object({
      action: z.enum(actions as [string, ...string[]]),
      assetPath: z.string().min(1).max(512).optional(),
      name: z.string().min(1).max(64).optional(),
      packagePath: z.string().min(1).max(512).default("/Game"),
      limit: z.number().int().min(1).max(200).default(50),
      offset: z.number().int().min(0).max(100000).default(0),
    })
    .strict();
}

export const UmgControlInput = umgInputSchema();

export type UmgControlInputT = z.infer<typeof UmgControlInput>;

/** create/delete/compile/save 为写操作；list/describe 恒可用；
 *  tree 动作虽在目录内但 bridge 恒拒（CAPABILITY_UNAVAILABLE），不算写门范畴。 */
export const UMG_WRITE_ACTIONS: ReadonlySet<string> = new Set([
  "create",
  "delete",
  "compile",
  "save",
]);