#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "UEMCPRuntimeLibrary.generated.h"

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
};