// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_set_property（object.set_property，0.2.0 Batch 3 / P1-8）：安全 primitive UPROPERTY 写。
 *  object.call 的低风险替代：仅写 primitive 标量属性（bool/int/float/string/name/enum/byte），
 *  类型校验 + 回读；object/struct/array 属性拒绝（崩溃风险隔离）。allowWrite 门；需 C++ 模块。 */
export function setPropertyInputSchema() {
  return z
    .object({
      target: z.string().min(1).max(512),
      property: z.string().min(1).max(128),
      value: z.string().max(512),
    })
    .strict();
}

export const SetPropertyInput = setPropertyInputSchema();
export type SetPropertyInputT = z.infer<typeof SetPropertyInput>;