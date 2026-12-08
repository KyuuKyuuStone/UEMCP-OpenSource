// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
/**
 * 通用原语输入 Schema（2026-10-30，P0-3 通用化改造）：
 * - ue_reflect：列出目标对象上可从 Python 调用的函数（只读）
 * - ue_call_function：按名调用 BlueprintCallable 函数（写类，需 allowWrite）
 * - ue_log_query：检索本工程日志（只读，限制在 Saved/Logs 下）
 */
import { z } from "zod";

/** 目标对象：`/Game/...:MyActor` 路径、关卡 Actor 路径，或类名（取首个匹配实例） */
export const REFLECT_MAX_FUNCTIONS = 200;

export function reflectInputSchema() {
  return z
    .object({
      target: z.string().min(1).max(512),
    })
    .strict();
}

export const ReflectInput = reflectInputSchema();
export type ReflectInputT = z.infer<typeof ReflectInput>;

export const CALL_MAX_ARGS = 32;
export const CALL_MAX_WAIT_MS = 60000;

export function callFunctionInputSchema() {
  return z
    .object({
      target: z.string().min(1).max(512),
      function: z.string().min(1).max(256),
      args: z.array(z.unknown()).max(CALL_MAX_ARGS).default([]),
      waitMs: z.number().int().min(0).max(CALL_MAX_WAIT_MS).default(5000),
      // D4 预留透传：Bridge 侧 object.call 将在 0.1.5 支持 captureLog（返回调用窗口内
      // 抓到的 logLines）。**刻意不设 default**——当前 Bridge 的 check_keys 白名单为
      // {target,function,args,waitMs}，若默认值恒被下发，所有调用都会被现桥接以
      // INVALID_ARGUMENT 拒绝；只在调用方显式传入时才透传，D4 落地后即自动生效。
      captureLog: z.boolean().optional(),
    })
    .strict();
}

export const CallFunctionInput = callFunctionInputSchema();
export type CallFunctionInputT = z.infer<typeof CallFunctionInput>;

export const LOG_LEVELS = ["Error", "Warning", "Log", "Display"] as const;
export const LOG_MAX_PATTERN = 200;
export const LOG_MAX_LIMIT = 2000;

export function logQueryInputSchema() {
  return z
    .object({
      pattern: z.string().max(LOG_MAX_PATTERN).optional(),
      levels: z.array(z.enum(LOG_LEVELS)).optional(),
      since: z.string().max(64).optional(),
      limit: z.number().int().min(1).max(LOG_MAX_LIMIT).default(200),
      offset: z.number().int().min(0).default(0),
      // 显式日志路径（如打包游戏 Saved/Logs）；缺省读当前工程日志。
      path: z.string().max(1024).optional(),
      // 提取致命错误块（Critical error / callstack），忽略 pattern/levels 过滤。
      crashOnly: z.boolean().optional(),
    })
    .strict();
}

export const LogQueryInput = logQueryInputSchema();
export type LogQueryInputT = z.infer<typeof LogQueryInput>;

/** ue_input（§input.inject）：向运行中的 PIE 注入键鼠事件。
 *  需可选 UEMCPRuntime C++ 模块；注入类写操作（allowWrite）。
 *  R4 P1-3/P2-10：context 为只读输入目标诊断（焦点/控制器/Pawn/捕获模式），
 *  注入返回体也附带 context + INPUT_DELIVERY_NOT_CONSUMPTION 警告。 */
export const INPUT_ACTIONS = ["key", "mouse_move", "mouse_button", "context"] as const;
export const INPUT_BUTTONS = ["Left", "Right", "Middle"] as const;

export function inputInjectInputSchema() {
  return z
    .object({
      action: z.enum(INPUT_ACTIONS),
      key: z.string().min(1).max(40).optional(),
      pressed: z.boolean().optional(),
      button: z.enum(INPUT_BUTTONS).optional(),
      x: z.number().int().optional(),
      y: z.number().int().optional(),
    })
    .strict();
}

export const InputInjectInput = inputInjectInputSchema();
export type InputInjectInputT = z.infer<typeof InputInjectInput>;

/** ue_project_check（§project.check）：打包前就绪校验（只读，无参数）。 */
export function projectCheckInputSchema() {
  return z.object({}).strict();
}

export const ProjectCheckInput = projectCheckInputSchema();
export type ProjectCheckInputT = z.infer<typeof ProjectCheckInput>;
