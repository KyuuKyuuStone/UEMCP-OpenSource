// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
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
class UBlueprint;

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

	/** R4 P1-3/P2-10: input-target diagnostics as "key:value" lines — pie/targetWorld/
	 *  playerController(+Class)/pawn(+Class)/foreground/viewportWindow/
	 *  keyboardFocusedWidget/viewportFocused/mouseCaptureMode. Read-only; explains
	 *  "injected:true but the game did not respond" (focus / dead pawn / UI mode). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Input")
	static TArray<FString> GetInputContext();

	// ---- Console command output capture (R4 P1-7) ----

	/** Execute a console command in World and capture the SYNCHRONOUS log output
	 *  as "Category:Verbosity:Message" lines (scoped FOutputDevice on GLog).
	 *  Async command output is not captured — it lands in the normal log
	 *  (log.query / event.wait_for). Game-thread only. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Console")
	static TArray<FString> ExecConsoleWithCapture(UWorld* World, const FString& Command);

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

	/** Set the text of a TextBlock child inside a LIVE PIE UUserWidget (runtime
	 *  refresh of an already-displayed widget, P1-9). Returns "ok" / "error:<reason>". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static FString SetRuntimeWidgetText(const FString& WidgetName, const FString& ChildWidgetName, const FString& Text);

	/** Read the text of a TextBlock child inside a LIVE PIE UUserWidget.
	 *  Returns "ok:<text>" / "error:<reason>". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static FString GetRuntimeWidgetText(const FString& WidgetName, const FString& ChildWidgetName);

	/** Create a widget of WidgetClassPath (e.g. /Game/UI/WBP_HUD.WBP_HUD_C) in the
	 *  running PIE world and add it to the viewport. Returns "ok:<WidgetName>" /
	 *  "error:<reason>". Lets the bridge spawn a live HUD for runtime refresh. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Runtime")
	static FString SpawnRuntimeWidget(const FString& WidgetClassPath);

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

	// ---- Generic asset metadata (Batch 3, P1-5 asset.detail, read-only) ----

	/** Export an asset's readable properties as "name:PropertyClass:value" lines.
	 *  Pure property-memory read (ExportTextItem), never invokes functions or
	 *  hands transient UObjects to Python, so it cannot trigger the reflection
	 *  crash path. Bounded to 256 properties / 256 chars per value. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Asset")
	static TArray<FString> GetAssetProperties(UObject* Asset);

	// ---- Safe primitive property write (Batch 3, P1-8) ----

	/** Write a primitive property (bool/int/float/string/name/enum/byte) on a
	 *  target object by name, with type validation + read-back. Rejects
	 *  object/struct/array properties and deprecated/transient/disable-edit
	 *  properties (the crash-prone graph writes stay out). Returns
	 *  "ok:<PropertyClass>:<value>" or "error:<reason>". Never invokes functions.
	 *  Caller gates this behind allowWrite. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Asset")
	static FString SetObjectProperty(UObject* Target, const FString& PropertyName, const FString& ValueString);

	// ---- Blueprint graph editing (Batch 4, P1-6) ----
	// Safe per the P0-3 conclusion: operate only on a loaded blueprint, wrap
	// every mutation in FScopedTransaction + Modify(), validate every node/pin
	// pointer before dereference (no blind indexing), and mark the blueprint
	// structurally modified so the caller compiles explicitly afterwards.
	// Each returns "ok[:detail]" or "error:<reason>"; never throws into Python.

	/** Connect an output pin to an input pin between two existing nodes. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Blueprint")
	static FString ConnectBlueprintPins(UBlueprint* Blueprint, const FString& GraphName,
		const FString& SourceNode, const FString& SourcePin,
		const FString& TargetNode, const FString& TargetPin);

	/** Break all links between two pins (both directions). */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Blueprint")
	static FString DisconnectBlueprintPins(UBlueprint* Blueprint, const FString& GraphName,
		const FString& SourceNode, const FString& SourcePin,
		const FString& TargetNode, const FString& TargetPin);

	/** Remove a node (and its links) from a graph by node name. */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Blueprint")
	static FString DeleteBlueprintNode(UBlueprint* Blueprint, const FString& GraphName, const FString& NodeName);

	/** Add a node of a bounded type (knot/comment/variable_get/variable_set/
	 *  call_function/event) to a graph. MemberName is the variable/function/event
	 *  name where relevant. Returns "ok:<NodeName>" or "error:<reason>". */
	UFUNCTION(BlueprintCallable, Category = "UEMCP|Blueprint")
	static FString AddBlueprintNode(UBlueprint* Blueprint, const FString& GraphName,
		const FString& NodeType, const FString& MemberName);
};