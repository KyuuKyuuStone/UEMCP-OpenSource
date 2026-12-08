// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
using UnrealBuildTool;

public class UEMCPRuntime : ModuleRules
{
	public UEMCPRuntime(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"Slate",
			"SlateCore",
			"UMG",
			"ImageWrapper",
			"RenderCore",
			"RHI",
			"Projects",
			// R4 P1-3: FPlatformApplicationMisc::IsThisApplicationForeground
			"ApplicationCore",
		});

		// Editor-only module: GEditor / RequestPlaySession / WidgetBlueprint editing.
		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"UnrealEd",
			"UMGEditor",
			"BlueprintGraph",
			"KismetCompiler",
			// Animation introspection (Batch 2): UAnimationGraph / state-machine
			// graph / anim-state nodes live in the editor AnimGraph module.
			"AnimGraph",
		});
	}
}