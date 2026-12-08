// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
import type { ToolDef } from "./common.js";
import { statusTool } from "./status.js";
import { actorQueryTool } from "./actorQuery.js";
import { actorEditTool } from "./actorEdit.js";
import { levelControlTool } from "./levelControl.js";
import { assetSearchTool } from "./assetSearch.js";
import { assetDetailTool } from "./assetDetail.js";
import { assetManageTool } from "./assetManage.js";
import { materialParamsTool } from "./materialParams.js";
import { materialGraphTool } from "./materialGraph.js";
import { animationInspectTool } from "./animationInspect.js";
import { animationBlueprintTool } from "./animationBlueprint.js";
import { runtimeQueryTool } from "./runtimeQuery.js";
import { viewportCaptureTool } from "./viewportCapture.js";
import { consoleCommandTool } from "./consoleCommand.js";
import { pythonExecTool } from "./pythonExec.js";
import { blueprintTool } from "./blueprint.js";
import { blueprintEditTool } from "./blueprintEdit.js";
import { pieControlTool } from "./pieControl.js";
import { inputInjectTool } from "./inputInject.js";
import { umgControlTool } from "./umgControl.js";
import { umgRuntimeTool } from "./umgRuntime.js";
import { policyExplainTool } from "./policyExplain.js";
import { reflectTool } from "./reflect.js";
import { callFunctionTool } from "./callFunction.js";
import { setPropertyTool } from "./setProperty.js";
import { logQueryTool } from "./logQuery.js";
import { eventWaitTool } from "./eventWait.js";
import { projectCheckTool } from "./projectCheck.js";
import { projectSettingsTool } from "./projectSettings.js";

export const ALL_TOOLS: ToolDef[] = [
  statusTool,
  actorQueryTool,
  actorEditTool,
  levelControlTool,
  assetSearchTool,
  assetDetailTool,
  assetManageTool,
  materialParamsTool,
  materialGraphTool,
  animationInspectTool,
  animationBlueprintTool,
  runtimeQueryTool,
  viewportCaptureTool,
  consoleCommandTool,
  pythonExecTool,
  blueprintTool,
  blueprintEditTool,
  pieControlTool,
  inputInjectTool,
  umgControlTool,
  umgRuntimeTool,
  policyExplainTool,
  reflectTool,
  callFunctionTool,
  setPropertyTool,
  logQueryTool,
  eventWaitTool,
  projectCheckTool,
  projectSettingsTool,
];

export type { ToolDef } from "./common.js";
