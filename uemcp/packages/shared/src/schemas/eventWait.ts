// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";

/** ue_event_wait（event.wait_for，0.2.0 Batch 4 / P1-10）：有界事件/完成面。
 *  轮询工程日志直到 marker（正则）出现或超时；只读（纯文件 I/O，HTTP 线程）。
 *  found:true + 匹配行，或 found:false + reason TIMEOUT（绝不静默空成功）。 */
export function eventWaitInputSchema() {
  return z
    .object({
      marker: z.string().min(1).max(200),
      timeoutMs: z.number().int().min(1).max(30000).default(5000),
      pollIntervalMs: z.number().int().min(50).max(5000).default(250),
      path: z.string().max(1024).optional(),
    })
    .strict();
}

export const EventWaitInput = eventWaitInputSchema();
export type EventWaitInputT = z.infer<typeof EventWaitInput>;