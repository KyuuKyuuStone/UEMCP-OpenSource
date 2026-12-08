// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_asset_manage（asset.manage，0.2.0 Batch 4 / P1-7）：资产创建/导入/管理。
 *  白名单 create（material/material_instance/niagara_system/sound_cue/curve_float/
 *  data_asset/blueprint/widget_blueprint）；import（FBX/PNG/WAV 等）；
 *  rename/move/copy/delete(confirm)/save。全部为写（allowWrite）；delete 需 confirm。
 *  blueprint 类创建不自动编译（P0-3），返回 compiled:false + CREATE_NOT_COMPILED。 */
export const ASSET_MANAGE_ACTIONS = [
  "create",
  "import",
  "rename",
  "move",
  "copy",
  "delete",
  "save",
] as const;

export const ASSET_CREATE_TYPES = [
  "material",
  "material_instance",
  "niagara_system",
  "sound_cue",
  "curve_float",
  "data_asset",
  "blueprint",
  "widget_blueprint",
] as const;

export function assetManageInputSchema() {
  return z
    .object({
      action: z.enum(ASSET_MANAGE_ACTIONS),
      assetType: z.enum(ASSET_CREATE_TYPES).optional(),
      name: z.string().max(64).optional(),
      packagePath: z.string().max(512).optional(),
      parentClass: z.string().max(256).optional(),
      filePath: z.string().max(512).optional(),
      destinationPath: z.string().max(512).optional(),
      assetPath: z.string().max(512).optional(),
      newName: z.string().max(64).optional(),
      confirm: z.boolean().default(false),
    })
    .strict();
}

export const AssetManageInput = assetManageInputSchema();
export type AssetManageInputT = z.infer<typeof AssetManageInput>;