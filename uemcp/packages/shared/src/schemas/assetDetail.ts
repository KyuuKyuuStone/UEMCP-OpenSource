// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_asset_detail（asset.detail，0.2.0 Batch 3 / P1-5）：任意资产结构化只读元数据。
 *  identity（class/path/package）+ diskSize + 可读属性（C++ ExportText）+ 可选依赖/引用。
 *  缺 C++ 模块时属性带 unavailable 原因码（绝不静默空成功）。纯只读。 */
export function assetDetailInputSchema() {
  return z
    .object({
      assetPath: z.string().max(512),
      includeProperties: z.boolean().optional(),
      includeDependencies: z.boolean().optional(),
      includeReferencers: z.boolean().optional(),
    })
    .strict();
}

export const AssetDetailInput = assetDetailInputSchema();
export type AssetDetailInputT = z.infer<typeof AssetDetailInput>;