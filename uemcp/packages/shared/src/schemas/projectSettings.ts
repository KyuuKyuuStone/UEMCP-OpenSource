// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_project_settings（project.settings，0.2.0 Batch 3 / P1-8）：工程配置只读 + 白名单安全写。
 *  read 返回默认地图/GameMode/输入/碰撞/cook/渲染等 ini 配置组（arrays 为规范化 UE 数组值）；
 *  set 仅写白名单标量键；R4 P1-8：array_add/array_remove 仅写白名单 UE 数组键
 *  （如 CookerSettings.DirectoriesToAlwaysCook，值格式校验 + 规范化回读）。均 allowWrite。
 *  纯 ini 编辑，无通用 UPROPERTY 反射，不触发反射崩溃路径。 */
export const PROJECT_SETTINGS_ACTIONS = ["read", "set", "array_add", "array_remove"] as const;
export const READ_ONLY_PROJECT_SETTINGS_ACTIONS = ["read"] as const;

export function projectSettingsInputSchema(
  actions: readonly string[] = PROJECT_SETTINGS_ACTIONS,
) {
  return z
    .object({
      action: z.enum(actions as [string, ...string[]]),
      key: z.string().max(128).optional(),
      value: z.string().max(512).optional(),
    })
    .strict();
}

export const ProjectSettingsInput = projectSettingsInputSchema();
export type ProjectSettingsInputT = z.infer<typeof ProjectSettingsInput>;

export const PROJECT_SETTINGS_WRITE_ACTIONS: ReadonlySet<string> = new Set(["set", "array_add", "array_remove"]);