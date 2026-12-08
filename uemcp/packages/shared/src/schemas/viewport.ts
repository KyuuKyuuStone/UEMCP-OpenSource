// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import { z } from "zod";
import { Rotator, Vec3 } from "./common.js";

/** §5.7 ue_viewport_capture */
export const ViewportCaptureInput = z
  .object({
    target: z.enum(["level_viewport", "pie"]).default("level_viewport"),
    width: z.number().int().min(64).max(7680).default(1280),
    height: z.number().int().min(64).max(4320).default(720),
    format: z.enum(["png", "jpeg"]).default("png"),
    jpegQuality: z.number().int().min(1).max(100).default(90),
    camera: z
      .union([
        z
          .object({ mode: z.literal("current") })
          .strict(),
        z
          .object({
            mode: z.literal("actor"),
            actorPath: z.string().max(512),
            distanceMultiplier: z.number().min(0.5).max(10).default(2.5),
          })
          .strict(),
        z
          .object({
            mode: z.literal("explicit"),
            location: Vec3,
            rotation: Rotator,
          })
          .strict(),
      ])
      .default({ mode: "current" }),
    returnMode: z.enum(["image", "file"]).default("image"),
    hideEditorUI: z.boolean().default(true),
    // D1（0.1.4 复测缺陷单）：Bridge 早已实现窗口置前，Server schema 缺该参数导致
    // 正常 MCP 路径必现 INVALID_ARGUMENT: Unrecognized key(s): 'activateWindow'。
    // 默认值与 Bridge 的 get_bool("activateWindow", default=False) 对齐。
    activateWindow: z.boolean().default(false),
    // B-3.3：上限 30000→20000（与 ToolDef.timeoutMs=20000 对齐）；default 15000 不变
    timeoutMs: z.number().int().min(1000).max(20000).default(15000),
    // P2-12：可选自定义输出路径（限工程 Saved 目录下，.png/.jpg/.jpeg）；缺省 uuid 文件名
    path: z.string().max(512).optional(),
    // R4 P2-6：true 时原生 PIE 截图尺寸与请求不符 → SIZE_MISMATCH 错误（而非警告）；
    // 供图像比对/视觉自动化等必须精确尺寸的调用方使用。默认 false（以返回体 width/height 为准）。
    strictSize: z.boolean().default(false),
  })
  .strict();

export type ViewportCaptureInputT = z.infer<typeof ViewportCaptureInput>;
