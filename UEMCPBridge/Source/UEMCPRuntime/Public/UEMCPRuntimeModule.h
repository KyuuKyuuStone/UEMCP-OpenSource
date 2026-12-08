// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
#pragma once

#include "CoreMinimal.h"
#include "Modules/ModuleManager.h"

/**
 * Editor-only C++ runtime helpers that UE Python does not expose.
 *
 * The bridge core stays pure Python; this module exists only for the few
 * engine entry points that have no Python binding on UE 5.4 (real PIE
 * start/stop, input injection, UMG widget-tree editing). When the module is
 * absent (e.g. a content-only install) the Python handlers degrade gracefully.
 */
class FUEMCPRuntimeModule : public IModuleInterface
{
public:
	virtual void StartupModule() override;
	virtual void ShutdownModule() override;
};