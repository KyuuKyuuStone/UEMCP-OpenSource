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
		});

		// Editor-only module: GEditor / RequestPlaySession / WidgetBlueprint editing.
		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"UnrealEd",
			"UMGEditor",
			"BlueprintGraph",
			"KismetCompiler",
		});
	}
}