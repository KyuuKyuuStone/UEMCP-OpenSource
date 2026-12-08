// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_animation_inspect（animation.inspect，0.2.0 Batch 2）：动画资产只读 introspection。
 *  支持 AnimSequence / BlendSpace / AnimMontage / Skeleton；Python 可达字段直读，
 *  受保护元数据（帧数/帧率/notifies/骨骼树/轴/采样/section/slot）由 UEMCPRuntime C++ 补全，
 *  缺失时返回 unavailable 原因码 + 警告（绝不静默空成功）。 */
export function animationInspectInputSchema() {
  return z
    .object({
      assetPath: z.string().max(512),
    })
    .strict();
}

export const AnimationInspectInput = animationInspectInputSchema();
export type AnimationInspectInputT = z.infer<typeof AnimationInspectInput>;

/** ue_animation_blueprint（animation.blueprint，0.2.0 Batch 2）：AnimBlueprint 只读 introspection。 */
export const ANIMATION_BLUEPRINT_INCLUDE = [
  "skeleton",
  "nodes",
  "stateMachines",
  "variables",
] as const;

export function animationBlueprintInputSchema() {
  return z
    .object({
      blueprintPath: z.string().max(512),
      include: z.array(z.enum(ANIMATION_BLUEPRINT_INCLUDE)).max(4).optional(),
    })
    .strict();
}

export const AnimationBlueprintInput = animationBlueprintInputSchema();
export type AnimationBlueprintInputT = z.infer<typeof AnimationBlueprintInput>;