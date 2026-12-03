#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Materials/Material.h"
#include "Materials/MaterialExpression.h"
#include "UEMCPRuntimeLibrary.generated.h"

class UAnimSequence;
class USkeleton;
class UBlendSpace;
class UAnimMontage;
class UEdGraph;

/**
 * Editor-only helpers exposed to UE Python for the entry points the engine
 * does not bind on UE 5.4. All functions are safe to call when PIE is not
 * running (they return false) and never throw into Python.
 *
 * Python access: unreal.UEMCPRuntimeLibrary.start_pie(...) etc.
 */
UCLASS()
class UEMCPRUNTIME_API UUEMCPRuntimeLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	// ---- PIE control (real Play, not just Simulate) ----

	/** Start a Play-In-Editor session (bSimulate=true => Simulate-In-Editor). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|PIE")
	static bool StartPIE(bool bSimulate);

	/** Request the current PIE/SIE session to end. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|PIE")
	static bool StopPIE();

	/** True while a PIE/SIE play world exists. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|PIE")
	static bool IsPIEActive();

	// ---- Input injection into the running PIE session ----

	/** Press/release a key on the first local PIE PlayerController (e.g. "W", "Left", "SpaceBar"). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Input")
	static bool InjectKey(const FString& KeyName, bool bPressed);

	/** Move the Slate cursor to absolute desktop coordinates (PIE window space). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Input")
	static bool InjectMouseMove(int32 X, int32 Y);

	/** Press/release a mouse button ("Left"/"Right"/"Middle") at absolute coordinates. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Input")
	static bool InjectMouseButton(const FString& Button, bool bPressed, int32 X, int32 Y);

	// ---- UMG widget-tree editing (editor asset authoring) ----

	/** List widgets in a WidgetBlueprint's tree as "name:Class" strings. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static TArray<FString> ListWidgets(const FString& BlueprintPath);

	/** Resolve a widget class name (short "TextBlock" or full "/Script/UMG.TextBlock")
	 *  to a full class path; empty string when not a UWidget subclass. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static FString ResolveWidgetClass(const FString& ClassName);

	/** Widget-tree readiness: "ok" / "not_compiled" / "not_found". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static FString GetWidgetTreeState(const FString& BlueprintPath);

	/** True when a widget with WidgetName exists in the tree. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static bool HasWidget(const FString& BlueprintPath, const FString& WidgetName);

	/** Generated class path of a WidgetBlueprint (empty when not compiled). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static FString GetGeneratedClassPath(const FString& BlueprintPath);

	/** Construct a widget of ClassName (e.g. "/Script/UMG.TextBlock") named WidgetName under ParentName (empty => root). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static bool AddWidget(const FString& BlueprintPath, const FString& ClassName, const FString& WidgetName, const FString& ParentName);

	/** Set the text of a TextBlock widget. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static bool SetWidgetText(const FString& BlueprintPath, const FString& WidgetName, const FString& Text);

	/** Remove a widget (and its children) from the tree. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static bool RemoveWidget(const FString& BlueprintPath, const FString& WidgetName);

	/** Recompile a WidgetBlueprint after tree edits. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|UMG")
	static bool CompileWidgetBlueprint(const FString& BlueprintPath);

	// ---- PIE viewport capture (reads the real game backbuffer) ----

	/**
	 * Capture the running PIE/game viewport as a PNG file.
	 * Prefers a crop of the hosting Slate window's composite frame (scene +
	 * UMG exactly as displayed); falls back to the viewport widget, then the
	 * raw backbuffer. OutWidth/OutHeight receive the captured pixel size;
	 * OutMethod receives "slate_window_crop" / "slate_widget" / "readpixels".
	 * Returns false when no game viewport exists.
	 */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Capture")
	static bool CapturePIEViewport(const FString& FilePath, int32& OutWidth, int32& OutHeight, FString& OutMethod);

	// ---- PIE-aware runtime queries (read live PlayWorld state) ----

	/** List actors in the running PIE world as "name:class:label:x,y,z" strings. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static TArray<FString> QueryRuntimeActors(const FString& ClassFilter);

	/** Dump one runtime actor (by name) as transform + component lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static TArray<FString> GetRuntimeActorState(const FString& ActorName);

	/** List live UUserWidget instances in the PIE world as "name:class:visibility". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static TArray<FString> ListRuntimeWidgets();

	/** List the widget tree of a live UUserWidget (by name) as "name:class". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static TArray<FString> GetRuntimeWidgetTree(const FString& WidgetName);

	// ---- Material graph introspection (reads protected Expressions) ----

	/** List a material's nodes as "index:Class:Name" strings. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Material")
	static TArray<FString> GetMaterialExpressions(UMaterial* Material);

	/** Find a material expression by object name (nullptr when absent). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Material")
	static UMaterialExpression* GetMaterialExpressionByName(UMaterial* Material, const FString& Name);

	/** Input pin names of a material expression (e.g. TextureSample -> "UVs"). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Material")
	static TArray<FString> GetExpressionInputPins(UMaterialExpression* Expression);

	/** Output pin names of a material expression. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Material")
	static TArray<FString> GetExpressionOutputPins(UMaterialExpression* Expression);

	// ---- Animation introspection (Batch 2, read-only) ----
	// Each returns "key:value" or "a:b:c" record lines; empty when the asset is
	// null or the data is unavailable. Python combines these with the fields it
	// can already read (play length / skeleton / montage / curves) and reports a
	// reason code for anything still unavailable.

	/** AnimSequence metadata: numFrames/frameRate/playLength/rootMotion/notifyCount/curveCount/boneTrackCount. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetAnimSequenceInfo(UAnimSequence* Sequence);

	/** AnimSequence notifies as "time:name:class" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetAnimNotifies(UAnimSequence* Sequence);

	/** Skeleton bone tree as "index:name:parentIndex" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetSkeletonBoneTree(USkeleton* Skeleton);

	/** BlendSpace axes + samples as "axis:..." / "sample:x,y:anim" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetBlendSpaceInfo(UBlendSpace* BlendSpace);

	/** AnimMontage sections + slots as "section:name:start:end" / "slot:name:group" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetMontageInfo(UAnimMontage* Montage);

	/** AnimGraph (or any UEdGraph) nodes as "index:class:name:title" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetAnimGraphNodes(UEdGraph* Graph);

	/** State-machine states reachable from an AnimGraph as "machine:state" lines. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetAnimStateMachines(UEdGraph* Graph);

	/** Live PIE actor animation state: animInstance class, current montage, current state-machine state names. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Animation")
	static TArray<FString> GetRuntimeAnimState(const FString& ActorName);

	// ---- PIE viewport identity (P2-12 capture observability) ----

	/** Describe the window/viewport a PIE capture targets ("hwnd=..;title=..;viewport=.."). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Capture")
	static FString GetPIEViewportIdentity();
};