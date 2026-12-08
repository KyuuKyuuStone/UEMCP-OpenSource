// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
#include "UEMCPRuntimeLibrary.h"

#include "Editor.h"
#include "Editor/EditorEngine.h"
#include "PlayInEditorDataTypes.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "InputCoreTypes.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SWindow.h"
#include "HAL/PlatformApplicationMisc.h"
#include "Misc/OutputDeviceRedirector.h"

#include "WidgetBlueprint.h"
#include "Blueprint/WidgetBlueprintGeneratedClass.h"
#include "Blueprint/WidgetTree.h"
#include "Components/PanelWidget.h"
#include "Components/TextBlock.h"
#include "Kismet2/KismetEditorUtilities.h"

#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Slate/SceneViewport.h"
#include "Slate/SGameLayerManager.h"
#include "Widgets/SViewport.h"
#include "GameFramework/Actor.h"
#include "Components/SceneComponent.h"
#include "Blueprint/UserWidget.h"
#include "Components/Widget.h"
#include "UObject/UObjectIterator.h"
#include "UObject/FieldIterator.h"
#include "UObject/UnrealType.h"
#include "UObject/TextProperty.h"
#include "Misc/FileHelper.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"
#if ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION >= 6
#include "InputKeyEventArgs.h"
#endif

// Animation introspection (Batch 2)
#include "Animation/AnimSequence.h"
#include "Animation/AnimationAsset.h"
#include "Animation/Skeleton.h"
#include "ReferenceSkeleton.h"
#include "Animation/BlendSpace.h"
#include "Animation/AnimMontage.h"
#include "Animation/AnimInstance.h"
#include "Animation/AnimTypes.h"
#include "Animation/AnimNotifies/AnimNotifyState.h"
#include "Animation/AnimCurveTypes.h"
#include "Animation/AnimClassInterface.h"
#include "Animation/AnimNode_StateMachine.h"
#include "Animation/AnimData/IAnimationDataModel.h"
#include "Components/SkeletalMeshComponent.h"
#include "EdGraph/EdGraph.h"
#include "EdGraph/EdGraphNode.h"
#include "AnimationGraph.h"
#include "AnimationStateMachineGraph.h"
#include "AnimStateNode.h"
#include "AnimGraphNode_StateMachine.h"
#include "AnimGraphNode_StateMachineBase.h"

// Blueprint graph editing (Batch 4, P1-6)
#include "Engine/Blueprint.h"
#include "EdGraph/EdGraphPin.h"
#include "EdGraph/EdGraphSchema.h"
#include "K2Node.h"
#include "K2Node_Knot.h"
#include "EdGraphNode_Comment.h"
#include "K2Node_VariableGet.h"
#include "K2Node_VariableSet.h"
#include "K2Node_CallFunction.h"
#include "K2Node_Event.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "ScopedTransaction.h"

// ---------------------------------------------------------------------------
// PIE control
// ---------------------------------------------------------------------------

bool UUEMCPRuntimeLibrary::StartPIE(bool bSimulate)
{
	if (!GEditor || GEditor->PlayWorld)
	{
		return false;
	}
	FRequestPlaySessionParams Params;
	Params.WorldType = bSimulate
		? EPlaySessionWorldType::SimulateInEditor
		: EPlaySessionWorldType::PlayInEditor;
	GEditor->RequestPlaySession(Params);
	return true;
}

bool UUEMCPRuntimeLibrary::StopPIE()
{
	if (!GEditor || !GEditor->PlayWorld)
	{
		return false;
	}
	GEditor->RequestEndPlayMap();
	return true;
}

bool UUEMCPRuntimeLibrary::IsPIEActive()
{
	return GEditor && GEditor->PlayWorld != nullptr;
}

// ---------------------------------------------------------------------------
// Input injection
// ---------------------------------------------------------------------------

bool UUEMCPRuntimeLibrary::InjectKey(const FString& KeyName, bool bPressed)
{
	if (!GEditor || !GEditor->PlayWorld)
	{
		return false;
	}
	APlayerController* PC = GEditor->GetFirstLocalPlayerController(GEditor->PlayWorld);
	if (!PC)
	{
		return false;
	}
	const FKey Key(*KeyName);
	if (!Key.IsValid())
	{
		return false;
	}
#if ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION >= 6
	// 5.6+ deprecates FInputKeyParams / InputKey(FInputKeyParams).
	const FInputKeyEventArgs Args(
		nullptr, FInputDeviceId(), Key, bPressed ? IE_Pressed : IE_Released,
		1.0f, false, FPlatformTime::Cycles64());
	PC->InputKey(Args);
#else
	const FInputKeyParams Params(Key, bPressed ? IE_Pressed : IE_Released, 1.0, false);
	PC->InputKey(Params);
#endif
	return true;
}

bool UUEMCPRuntimeLibrary::InjectMouseMove(int32 X, int32 Y)
{
	if (!FSlateApplication::IsInitialized())
	{
		return false;
	}
	FSlateApplication::Get().SetCursorPos(FVector2D(X, Y));
	FSlateApplication::Get().OnMouseMove();
	return true;
}

bool UUEMCPRuntimeLibrary::InjectMouseButton(const FString& Button, bool bPressed, int32 X, int32 Y)
{
	if (!FSlateApplication::IsInitialized())
	{
		return false;
	}
	EMouseButtons::Type MouseButton = EMouseButtons::Left;
	if (Button == TEXT("Right")) { MouseButton = EMouseButtons::Right; }
	else if (Button == TEXT("Middle")) { MouseButton = EMouseButtons::Middle; }

	const FVector2D Pos(X, Y);
	FSlateApplication& App = FSlateApplication::Get();
	App.SetCursorPos(Pos);
	if (bPressed)
	{
		App.OnMouseDown(nullptr, MouseButton, Pos);
	}
	else
	{
		App.OnMouseUp(MouseButton, Pos);
	}
	return true;
}

TArray<FString> UUEMCPRuntimeLibrary::GetInputContext()
{
	TArray<FString> Out;
	UWorld* World = GEditor ? GEditor->PlayWorld : nullptr;
	Out.Add(FString::Printf(TEXT("pie:%d"), World ? 1 : 0));
	if (!World)
	{
		return Out;
	}
	Out.Add(FString::Printf(TEXT("targetWorld:%s"), *World->GetPathName()));

	APlayerController* PC = GEditor->GetFirstLocalPlayerController(World);
	Out.Add(FString::Printf(TEXT("playerController:%s"), PC ? *PC->GetName() : TEXT("none")));
	Out.Add(FString::Printf(TEXT("playerControllerClass:%s"), PC ? *PC->GetClass()->GetName() : TEXT("none")));
	APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	Out.Add(FString::Printf(TEXT("pawn:%s"), Pawn ? *Pawn->GetName() : TEXT("none")));
	Out.Add(FString::Printf(TEXT("pawnClass:%s"), Pawn ? *Pawn->GetClass()->GetName() : TEXT("none")));

	// OS-level foreground: injected Slate events go to this app regardless, but a
	// background editor window is the classic "injected:true, no response" cause.
	Out.Add(FString::Printf(TEXT("foreground:%d"),
		FPlatformApplicationMisc::IsThisApplicationForeground() ? 1 : 0));

	UGameViewportClient* Viewport = World->GetGameViewport();
	TSharedPtr<SWidget> ViewportWidget = Viewport ? Viewport->GetGameViewportWidget() : nullptr;
	TSharedPtr<SWindow> ViewportWindow;
	if (ViewportWidget.IsValid() && FSlateApplication::IsInitialized())
	{
		ViewportWindow = FSlateApplication::Get().FindWidgetWindow(ViewportWidget.ToSharedRef());
	}
	Out.Add(FString::Printf(TEXT("viewportWindow:%s"),
		ViewportWindow.IsValid() ? *ViewportWindow->GetTitle().ToString() : TEXT("none")));

	TSharedPtr<SWidget> Focused;
	if (FSlateApplication::IsInitialized())
	{
		Focused = FSlateApplication::Get().GetKeyboardFocusedWidget();
	}
	Out.Add(FString::Printf(TEXT("keyboardFocusedWidget:%s"),
		Focused.IsValid() ? *Focused->GetType().ToString() : TEXT("none")));

	// Keyboard focus inside the PIE window (viewport itself or any UMG child).
	bool bViewportFocused = false;
	if (Focused.IsValid() && ViewportWidget.IsValid() && FSlateApplication::IsInitialized())
	{
		if (Focused == ViewportWidget)
		{
			bViewportFocused = true;
		}
		else if (ViewportWindow.IsValid())
		{
			TSharedPtr<SWindow> FocusedWindow =
				FSlateApplication::Get().FindWidgetWindow(Focused.ToSharedRef());
			bViewportFocused = (FocusedWindow == ViewportWindow);
		}
	}
	Out.Add(FString::Printf(TEXT("viewportFocused:%d"), bViewportFocused ? 1 : 0));
	Out.Add(FString::Printf(TEXT("mouseCaptureMode:%d"),
		Viewport ? static_cast<int32>(Viewport->GetMouseCaptureMode()) : -1));
	return Out;
}

// ---------------------------------------------------------------------------
// Console output capture (R4 P1-7)
// ---------------------------------------------------------------------------

namespace
{
	/** Scoped tee: GLog still receives everything; we keep a copy of each line. */
	struct FUEMCPCaptureDevice : public FOutputDevice
	{
		TArray<FString> Lines;
		virtual void Serialize(const TCHAR* V, ELogVerbosity::Type Verbosity, const FName& Category) override
		{
			Lines.Add(FString::Printf(TEXT("%s:%s:%s"),
				*Category.ToString(), ::ToString(Verbosity), V));
		}
		virtual bool CanBeUsedOnAnyThread() const override { return true; }
	};
}

TArray<FString> UUEMCPRuntimeLibrary::ExecConsoleWithCapture(UWorld* World, const FString& Command)
{
	TArray<FString> Out;
	if (!World)
	{
		Out.Add(TEXT("error:no_world:console capture needs a valid world"));
		return Out;
	}
	FUEMCPCaptureDevice Capture;
	if (GLog)
	{
		GLog->AddOutputDevice(&Capture);
	}
	// Route through GLog so the capture device sees the output AND the normal
	// log keeps it (no output is swallowed). UWorld::Exec takes the world as
	// its first argument (5.4/5.7 signature).
	World->Exec(World, *Command, GLog ? static_cast<FOutputDevice&>(*GLog) : static_cast<FOutputDevice&>(Capture));
	if (GLog)
	{
		GLog->RemoveOutputDevice(&Capture);
	}
	Out.Append(Capture.Lines);
	return Out;
}

// ---------------------------------------------------------------------------
// UMG widget-tree editing
// ---------------------------------------------------------------------------

static UWidgetTree* GetWidgetTree(const FString& BlueprintPath)
{
	UWidgetBlueprint* WB = LoadObject<UWidgetBlueprint>(nullptr, *BlueprintPath);
	if (!WB)
	{
		return nullptr;
	}
	// Prefer the editor-authoring tree: it exists on saved assets even before
	// (re)compile, whereas GeneratedClass->GetWidgetTreeArchetype() is empty on
	// a freshly loaded / uncompiled blueprint (read/write inconsistency bug).
	if (WB->WidgetTree)
	{
		return WB->WidgetTree;
	}
	UWidgetBlueprintGeneratedClass* WBPClass =
		Cast<UWidgetBlueprintGeneratedClass>(WB->GeneratedClass);
	if (!WBPClass)
	{
		return nullptr;
	}
	return WBPClass->GetWidgetTreeArchetype();
}

TArray<FString> UUEMCPRuntimeLibrary::ListWidgets(const FString& BlueprintPath)
{
	TArray<FString> Out;
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	if (!Tree)
	{
		return Out;
	}
	Tree->ForEachWidget([&Out](UWidget* Widget)
	{
		if (Widget)
		{
			Out.Add(FString::Printf(TEXT("%s:%s"),
				*Widget->GetName(), *Widget->GetClass()->GetName()));
		}
	});
	return Out;
}

FString UUEMCPRuntimeLibrary::ResolveWidgetClass(const FString& ClassName)
{
	if (ClassName.IsEmpty())
	{
		return FString();
	}
	TArray<FString> Candidates;
	if (ClassName.Contains(TEXT("/")))
	{
		Candidates.Add(ClassName);
	}
	else
	{
		Candidates.Add(TEXT("/Script/UMG.") + ClassName);
		Candidates.Add(TEXT("/Script/Engine.") + ClassName);
		Candidates.Add(ClassName);
	}
	for (const FString& Path : Candidates)
	{
		UClass* Cls = LoadObject<UClass>(nullptr, *Path);
		if (Cls && Cls->IsChildOf(UWidget::StaticClass()))
		{
			return Cls->GetPathName();
		}
	}
	return FString();
}

FString UUEMCPRuntimeLibrary::GetWidgetTreeState(const FString& BlueprintPath)
{
	UWidgetBlueprint* WB = LoadObject<UWidgetBlueprint>(nullptr, *BlueprintPath);
	if (!WB)
	{
		return TEXT("not_found");
	}
	// The editor-authoring tree is sufficient for tree editing/listing; a
	// compiled generated class is only needed to instantiate the widget at
	// runtime, not to read/modify the asset tree.
	if (WB->WidgetTree)
	{
		return TEXT("ok");
	}
	UWidgetBlueprintGeneratedClass* WBPClass =
		Cast<UWidgetBlueprintGeneratedClass>(WB->GeneratedClass);
	if (!WBPClass || !WBPClass->GetWidgetTreeArchetype())
	{
		return TEXT("not_compiled");
	}
	return TEXT("ok");
}

bool UUEMCPRuntimeLibrary::HasWidget(const FString& BlueprintPath, const FString& WidgetName)
{
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	return Tree && Tree->FindWidget(*WidgetName) != nullptr;
}

FString UUEMCPRuntimeLibrary::GetGeneratedClassPath(const FString& BlueprintPath)
{
	UWidgetBlueprint* WB = LoadObject<UWidgetBlueprint>(nullptr, *BlueprintPath);
	if (!WB || !WB->GeneratedClass)
	{
		return FString();
	}
	return WB->GeneratedClass->GetPathName();
}

bool UUEMCPRuntimeLibrary::AddWidget(const FString& BlueprintPath, const FString& ClassName,
	const FString& WidgetName, const FString& ParentName)
{
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	if (!Tree)
	{
		return false;
	}
	const FString ResolvedPath = ResolveWidgetClass(ClassName);
	UClass* WidgetClass = ResolvedPath.IsEmpty()
		? nullptr
		: LoadObject<UClass>(nullptr, *ResolvedPath);
	if (!WidgetClass || !WidgetClass->IsChildOf(UWidget::StaticClass()))
	{
		return false;
	}
	if (Tree->FindWidget(*WidgetName))
	{
		return false; // name already exists
	}
	UWidget* NewWidget = Tree->ConstructWidget<UWidget>(WidgetClass, *WidgetName);
	if (!NewWidget)
	{
		return false;
	}
	if (ParentName.IsEmpty())
	{
		// Never silently replace an existing root; callers must name a parent.
		if (Tree->RootWidget)
		{
			return false;
		}
		Tree->RootWidget = NewWidget;
	}
	else
	{
		UPanelWidget* Parent = Cast<UPanelWidget>(Tree->FindWidget(*ParentName));
		if (!Parent)
		{
			return false;
		}
		Parent->AddChild(NewWidget);
	}
	return true;
}

bool UUEMCPRuntimeLibrary::SetWidgetText(const FString& BlueprintPath, const FString& WidgetName,
	const FString& Text)
{
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	if (!Tree)
	{
		return false;
	}
	UTextBlock* Block = Cast<UTextBlock>(Tree->FindWidget(*WidgetName));
	if (!Block)
	{
		return false;
	}
	Block->SetText(FText::FromString(Text));
	return true;
}

bool UUEMCPRuntimeLibrary::RemoveWidget(const FString& BlueprintPath, const FString& WidgetName)
{
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	if (!Tree)
	{
		return false;
	}
	UWidget* Widget = Tree->FindWidget(*WidgetName);
	if (!Widget)
	{
		return false;
	}
	// Engine-provided removal handles root/parent detachment and reparenting
	// the widget out of the asset safely (manual Rename-to-transient crashed).
	return Tree->RemoveWidget(Widget);
}

bool UUEMCPRuntimeLibrary::CompileWidgetBlueprint(const FString& BlueprintPath)
{
	UWidgetBlueprint* WB = LoadObject<UWidgetBlueprint>(nullptr, *BlueprintPath);
	if (!WB)
	{
		return false;
	}
	FKismetEditorUtilities::CompileBlueprint(WB);
	return true;
}

// ---------------------------------------------------------------------------
// PIE viewport capture.
//
// The game layer (UMG/HUD) is hosted by the IGameLayerManager and is NOT always
// a child of the SViewport widget (hierarchy differs across engine versions),
// so screenshotting only the SViewport can miss the UI.  The reliable composite
// is the hosting Slate WINDOW's frame; we screenshot it and crop to the PIE
// viewport widget's absolute geometry, yielding exactly what the player sees
// (scene + UMG).  Fall back to the viewport widget, then the raw backbuffer.
// OutMethod reports which path ran so callers never assume a complete frame.
// ---------------------------------------------------------------------------

bool UUEMCPRuntimeLibrary::CapturePIEViewport(const FString& FilePath, int32& OutWidth, int32& OutHeight, FString& OutMethod)
{
	OutWidth = 0;
	OutHeight = 0;
	OutMethod = TEXT("none");
	FViewport* Viewport = GEditor ? GEditor->GetPIEViewport() : nullptr;
	if (!Viewport && GEngine && GEngine->GameViewport)
	{
		Viewport = GEngine->GameViewport->Viewport;
	}
	if (!Viewport)
	{
		return false;
	}

	TArray<FColor> Pixels;
	FIntPoint Size(0, 0);
	bool bGotPixels = false;

	// Preferred: the SGameLayerManager widget is the common parent of BOTH the
	// scene viewport slot and the UMG player canvas, so screenshotting it yields
	// scene + HUD exactly as composited (the SViewport alone omits the UMG).
	if (GEngine && GEngine->GameViewport && FSlateApplication::IsInitialized())
	{
		TSharedPtr<IGameLayerManager> LayerManager = GEngine->GameViewport->GetGameLayerManager();
		if (LayerManager.IsValid())
		{
			SGameLayerManager* LayerWidget = static_cast<SGameLayerManager*>(LayerManager.Get());
			FIntVector ShotSize(0, 0, 0);
			if (FSlateApplication::Get().TakeScreenshot(LayerWidget->AsShared(), Pixels, ShotSize))
			{
				Size = FIntPoint(ShotSize.X, ShotSize.Y);
				bGotPixels = Size.X > 0 && Size.Y > 0 && Pixels.Num() == Size.X * Size.Y;
				if (bGotPixels) { OutMethod = TEXT("slate_gamelayer"); }
			}
		}
	}

	if (!bGotPixels && Viewport->IsSlateViewport() && FSlateApplication::IsInitialized())
	{
		FSceneViewport* SceneViewport = static_cast<FSceneViewport*>(Viewport);
		TSharedPtr<SViewport> Widget = SceneViewport->GetViewportWidget().Pin();
		if (Widget.IsValid())
		{
			FSlateApplication& Slate = FSlateApplication::Get();
			// Preferred: composite window frame cropped to the viewport widget.
			TSharedPtr<SWindow> Window = Slate.FindWidgetWindow(Widget.ToSharedRef());
			if (Window.IsValid())
			{
				TArray<FColor> Full;
				FIntVector FullSize(0, 0, 0);
				if (Slate.TakeScreenshot(Window.ToSharedRef(), Full, FullSize)
					&& FullSize.X > 0 && FullSize.Y > 0
					&& Full.Num() == FullSize.X * FullSize.Y)
				{
					const FGeometry WGeo = Widget->GetCachedGeometry();
					const FGeometry WinGeo = Window->GetCachedGeometry();
					const FVector2D WPos = WGeo.GetAbsolutePosition();
					const FVector2D WSize = WGeo.GetAbsoluteSize();
					const FVector2D WinPos = WinGeo.GetAbsolutePosition();
					const FVector2D WinSize = WinGeo.GetAbsoluteSize();
					if (WinSize.X > 0 && WinSize.Y > 0 && WSize.X > 0 && WSize.Y > 0)
					{
						const double SX = static_cast<double>(FullSize.X) / WinSize.X;
						const double SY = static_cast<double>(FullSize.Y) / WinSize.Y;
						const int32 X0 = FMath::Clamp(FMath::RoundToInt((WPos.X - WinPos.X) * SX), 0, FullSize.X - 1);
						const int32 Y0 = FMath::Clamp(FMath::RoundToInt((WPos.Y - WinPos.Y) * SY), 0, FullSize.Y - 1);
						const int32 CW = FMath::Clamp(FMath::RoundToInt(WSize.X * SX), 1, FullSize.X - X0);
						const int32 CH = FMath::Clamp(FMath::RoundToInt(WSize.Y * SY), 1, FullSize.Y - Y0);
						Pixels.SetNumUninitialized(CW * CH);
						for (int32 y = 0; y < CH; ++y)
						{
							for (int32 x = 0; x < CW; ++x)
							{
								Pixels[y * CW + x] = Full[(Y0 + y) * FullSize.X + (X0 + x)];
							}
						}
						Size = FIntPoint(CW, CH);
						bGotPixels = true;
						OutMethod = TEXT("slate_window_crop");
					}
				}
			}
			// Secondary: the viewport widget alone (may omit the game layer).
			if (!bGotPixels)
			{
				FIntVector ShotSize(0, 0, 0);
				if (Slate.TakeScreenshot(Widget.ToSharedRef(), Pixels, ShotSize))
				{
					Size = FIntPoint(ShotSize.X, ShotSize.Y);
					bGotPixels = Size.X > 0 && Size.Y > 0 && Pixels.Num() == Size.X * Size.Y;
					if (bGotPixels) { OutMethod = TEXT("slate_widget"); }
				}
			}
		}
	}

	// Fallback: raw backbuffer read (scene only; no UMG).
	if (!bGotPixels)
	{
		Size = Viewport->GetSizeXY();
		if (Size.X <= 0 || Size.Y <= 0)
		{
			return false;
		}
		bGotPixels = Viewport->ReadPixels(Pixels) && Pixels.Num() == Size.X * Size.Y;
		if (bGotPixels) { OutMethod = TEXT("readpixels"); }
	}
	if (!bGotPixels)
	{
		return false;
	}
	// FColor is BGRA in memory; the PNG encoder expects RGBA.
	TArray<uint8> Raw;
	Raw.SetNumUninitialized(Pixels.Num() * 4);
	for (int32 i = 0; i < Pixels.Num(); ++i)
	{
		const FColor& C = Pixels[i];
		Raw[i * 4 + 0] = C.R;
		Raw[i * 4 + 1] = C.G;
		Raw[i * 4 + 2] = C.B;
		Raw[i * 4 + 3] = C.A;
	}
	IImageWrapperModule& Module =
		FModuleManager::LoadModuleChecked<IImageWrapperModule>(FName("ImageWrapper"));
	TSharedPtr<IImageWrapper> Wrapper = Module.CreateImageWrapper(EImageFormat::PNG);
	if (!Wrapper.IsValid())
	{
		return false;
	}
	if (!Wrapper->SetRaw(Raw.GetData(), Raw.Num(), Size.X, Size.Y, ERGBFormat::RGBA, 8))
	{
		return false;
	}
	const TArray64<uint8>& Compressed = Wrapper->GetCompressed(100);
	if (!FFileHelper::SaveArrayToFile(Compressed, *FilePath))
	{
		return false;
	}
	OutWidth = Size.X;
	OutHeight = Size.Y;
	return true;
}

// ---------------------------------------------------------------------------
// PIE-aware runtime queries
// ---------------------------------------------------------------------------

static UWorld* GetPlayWorld()
{
	return GEditor ? GEditor->PlayWorld : nullptr;
}

TArray<FString> UUEMCPRuntimeLibrary::QueryRuntimeActors(const FString& ClassFilter)
{
	TArray<FString> Out;
	UWorld* World = GetPlayWorld();
	if (!World)
	{
		return Out;
	}
	for (TObjectIterator<AActor> It; It; ++It)
	{
		AActor* Actor = *It;
		if (!Actor || Actor->GetWorld() != World)
		{
			continue;
		}
		const FString ClassName = Actor->GetClass()->GetName();
		if (!ClassFilter.IsEmpty() && !ClassName.Contains(ClassFilter))
		{
			continue;
		}
		const FVector Loc = Actor->GetActorLocation();
		Out.Add(FString::Printf(TEXT("%s:%s:%s:%.1f,%.1f,%.1f"),
			*Actor->GetName(), *ClassName, *Actor->GetActorLabel(),
			Loc.X, Loc.Y, Loc.Z));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetRuntimeActorState(const FString& ActorName)
{
	TArray<FString> Out;
	UWorld* World = GetPlayWorld();
	if (!World)
	{
		return Out;
	}
	for (TObjectIterator<AActor> It; It; ++It)
	{
		AActor* Actor = *It;
		if (!Actor || Actor->GetWorld() != World || Actor->GetName() != ActorName)
		{
			continue;
		}
		const FVector Loc = Actor->GetActorLocation();
		const FRotator Rot = Actor->GetActorRotation();
		const FVector Scale = Actor->GetActorScale3D();
		Out.Add(FString::Printf(TEXT("location:%.2f,%.2f,%.2f"), Loc.X, Loc.Y, Loc.Z));
		Out.Add(FString::Printf(TEXT("rotation:%.2f,%.2f,%.2f"), Rot.Pitch, Rot.Yaw, Rot.Roll));
		Out.Add(FString::Printf(TEXT("scale:%.2f,%.2f,%.2f"), Scale.X, Scale.Y, Scale.Z));
		TArray<UActorComponent*> Components;
		Actor->GetComponents(Components);
		for (UActorComponent* Comp : Components)
		{
			if (!Comp)
			{
				continue;
			}
			FString Line = FString::Printf(TEXT("component:%s:%s"),
				*Comp->GetName(), *Comp->GetClass()->GetName());
			if (USceneComponent* Scene = Cast<USceneComponent>(Comp))
			{
				const FVector Rel = Scene->GetRelativeLocation();
				Line += FString::Printf(TEXT(":rel=%.1f,%.1f,%.1f"), Rel.X, Rel.Y, Rel.Z);
			}
			Out.Add(Line);
		}
		break;
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::ListRuntimeWidgets()
{
	TArray<FString> Out;
	UWorld* World = GetPlayWorld();
	if (!World)
	{
		return Out;
	}
	for (TObjectIterator<UUserWidget> It; It; ++It)
	{
		UUserWidget* Widget = *It;
		if (!Widget || Widget->GetWorld() != World)
		{
			continue;
		}
		Out.Add(FString::Printf(TEXT("%s:%s:%d"),
			*Widget->GetName(), *Widget->GetClass()->GetName(),
			static_cast<int32>(Widget->GetVisibility())));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetRuntimeWidgetTree(const FString& WidgetName)
{
	TArray<FString> Out;
	UWorld* World = GetPlayWorld();
	if (!World)
	{
		return Out;
	}
	for (TObjectIterator<UUserWidget> It; It; ++It)
	{
		UUserWidget* Widget = *It;
		if (!Widget || Widget->GetWorld() != World || Widget->GetName() != WidgetName)
		{
			continue;
		}
		if (Widget->WidgetTree)
		{
			Widget->WidgetTree->ForEachWidget([&Out](UWidget* W)
			{
				if (W)
				{
					Out.Add(FString::Printf(TEXT("%s:%s"),
						*W->GetName(), *W->GetClass()->GetName()));
				}
			});
		}
		break;
	}
	return Out;
}

namespace
{
	// Find a live PIE UUserWidget by name and a named child widget in its tree.
	UUserWidget* FindRuntimeUserWidget(const FString& WidgetName)
	{
		UWorld* World = GetPlayWorld();
		if (!World)
		{
			return nullptr;
		}
		for (TObjectIterator<UUserWidget> It; It; ++It)
		{
			UUserWidget* Widget = *It;
			if (Widget && Widget->GetWorld() == World && Widget->GetName() == WidgetName)
			{
				return Widget;
			}
		}
		return nullptr;
	}

	UWidget* FindRuntimeChildWidget(UUserWidget* Widget, const FString& ChildName)
	{
		if (!Widget || !Widget->WidgetTree)
		{
			return nullptr;
		}
		UWidget* Found = nullptr;
		Widget->WidgetTree->ForEachWidget([&](UWidget* W)
		{
			if (!Found && W && W->GetName() == ChildName)
			{
				Found = W;
			}
		});
		return Found;
	}
}

FString UUEMCPRuntimeLibrary::SetRuntimeWidgetText(const FString& WidgetName, const FString& ChildWidgetName, const FString& Text)
{
	UUserWidget* Widget = FindRuntimeUserWidget(WidgetName);
	if (!Widget) { return TEXT("error:widget_not_found"); }
	UWidget* Child = FindRuntimeChildWidget(Widget, ChildWidgetName);
	if (!Child) { return TEXT("error:child_not_found"); }
	UTextBlock* TextBlock = Cast<UTextBlock>(Child);
	if (!TextBlock) { return TEXT("error:not_a_textblock"); }
	TextBlock->SetText(FText::FromString(Text));
	return TEXT("ok");
}

FString UUEMCPRuntimeLibrary::GetRuntimeWidgetText(const FString& WidgetName, const FString& ChildWidgetName)
{
	UUserWidget* Widget = FindRuntimeUserWidget(WidgetName);
	if (!Widget) { return TEXT("error:widget_not_found"); }
	UWidget* Child = FindRuntimeChildWidget(Widget, ChildWidgetName);
	if (!Child) { return TEXT("error:child_not_found"); }
	UTextBlock* TextBlock = Cast<UTextBlock>(Child);
	if (!TextBlock) { return TEXT("error:not_a_textblock"); }
	return FString::Printf(TEXT("ok:%s"), *TextBlock->GetText().ToString());
}

FString UUEMCPRuntimeLibrary::SpawnRuntimeWidget(const FString& WidgetClassPath)
{
	UWorld* World = GetPlayWorld();
	if (!World) { return TEXT("error:no_pie"); }
	UClass* WidgetClass = LoadObject<UClass>(nullptr, *WidgetClassPath);
	if (!WidgetClass) { return TEXT("error:class_not_found"); }
	UUserWidget* Widget = CreateWidget<UUserWidget>(World, WidgetClass);
	if (!Widget) { return TEXT("error:create_failed"); }
	Widget->AddToViewport();
	return FString::Printf(TEXT("ok:%s"), *Widget->GetName());
}

// ---------------------------------------------------------------------------
// Material graph introspection
// ---------------------------------------------------------------------------

TArray<FString> UUEMCPRuntimeLibrary::GetMaterialExpressions(UMaterial* Material)
{
	TArray<FString> Out;
	if (!Material)
	{
		return Out;
	}
	auto Expressions = Material->GetExpressions();
	for (int32 i = 0; i < Expressions.Num(); ++i)
	{
		UMaterialExpression* Expr = Expressions[i].Get();
		if (!Expr)
		{
			continue;
		}
		Out.Add(FString::Printf(TEXT("%d:%s:%s"),
			i, *Expr->GetClass()->GetName(), *Expr->GetName()));
	}
	return Out;
}

UMaterialExpression* UUEMCPRuntimeLibrary::GetMaterialExpressionByName(UMaterial* Material, const FString& Name)
{
	if (!Material)
	{
		return nullptr;
	}
	for (UMaterialExpression* Expr : Material->GetExpressions())
	{
		if (Expr && Expr->GetName() == Name)
		{
			return Expr;
		}
	}
	return nullptr;
}

TArray<FString> UUEMCPRuntimeLibrary::GetExpressionInputPins(UMaterialExpression* Expression)
{
	TArray<FString> Out;
	if (!Expression)
	{
		return Out;
	}
#if ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION >= 5
	// 5.5+ deprecates GetInputsView(); iterate inputs directly.
	for (FExpressionInputIterator It{ Expression }; It; ++It)
	{
		const FName Name = Expression->GetInputName(It.Index);
		Out.Add(Name.IsNone() ? FString::Printf(TEXT("Input%d"), It.Index) : Name.ToString());
	}
#else
	auto Inputs = Expression->GetInputsView();
	for (int32 i = 0; i < Inputs.Num(); ++i)
	{
		const FName Name = Expression->GetInputName(i);
		Out.Add(Name.IsNone() ? FString::Printf(TEXT("Input%d"), i) : Name.ToString());
	}
#endif
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetExpressionOutputPins(UMaterialExpression* Expression)
{
	TArray<FString> Out;
	if (!Expression)
	{
		return Out;
	}
	TArray<FExpressionOutput>& Outputs = Expression->GetOutputs();
	for (int32 i = 0; i < Outputs.Num(); ++i)
	{
		const FName Name = Outputs[i].OutputName;
		Out.Add(Name.IsNone() ? FString::Printf(TEXT("Output%d"), i) : Name.ToString());
	}
	return Out;
}

// ---------------------------------------------------------------------------
// Animation introspection (Batch 2, read-only)
// ---------------------------------------------------------------------------

TArray<FString> UUEMCPRuntimeLibrary::GetAnimSequenceInfo(UAnimSequence* Sequence)
{
	TArray<FString> Out;
	if (!Sequence)
	{
		return Out;
	}
	Out.Add(FString::Printf(TEXT("playLength:%.4f"), Sequence->GetPlayLength()));
	Out.Add(FString::Printf(TEXT("rootMotion:%d"), Sequence->HasRootMotion() ? 1 : 0));
	Out.Add(FString::Printf(TEXT("notifyCount:%d"), Sequence->Notifies.Num()));
	if (USkeleton* Skel = Sequence->GetSkeleton())
	{
		Out.Add(FString::Printf(TEXT("skeleton:%s"), *Skel->GetPathName()));
	}
	// UE5 animation data lives behind the data-model interface; frames/rate/
	// curves/bone-tracks are not direct UAnimSequence members anymore.
	if (IAnimationDataModel* Model = Sequence->GetDataModelInterface().GetInterface())
	{
		Out.Add(FString::Printf(TEXT("numFrames:%d"), Model->GetNumberOfFrames()));
		Out.Add(FString::Printf(TEXT("frameRate:%.4f"), Model->GetFrameRate().AsDecimal()));
		Out.Add(FString::Printf(TEXT("boneTrackCount:%d"), Model->GetNumBoneTracks()));
		Out.Add(FString::Printf(TEXT("floatCurveCount:%d"), Model->GetFloatCurves().Num()));
	}
	else
	{
		Out.Add(TEXT("dataModel:unavailable"));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetAnimNotifies(UAnimSequence* Sequence)
{
	TArray<FString> Out;
	if (!Sequence)
	{
		return Out;
	}
	for (const FAnimNotifyEvent& Notify : Sequence->Notifies)
	{
		FString NotifyClass = TEXT("AnimNotify");
		if (Notify.Notify)
		{
			NotifyClass = Notify.Notify->GetClass()->GetName();
		}
		else if (Notify.NotifyStateClass)
		{
			NotifyClass = Notify.NotifyStateClass.Get()->GetName();
		}
		Out.Add(FString::Printf(TEXT("%.4f:%s:%s"),
			Notify.GetTime(), *Notify.NotifyName.ToString(), *NotifyClass));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetSkeletonBoneTree(USkeleton* Skeleton)
{
	TArray<FString> Out;
	if (!Skeleton)
	{
		return Out;
	}
	const FReferenceSkeleton& Ref = Skeleton->GetReferenceSkeleton();
	const TArray<FMeshBoneInfo>& Info = Ref.GetRefBoneInfo();
	for (int32 i = 0; i < Info.Num(); ++i)
	{
		Out.Add(FString::Printf(TEXT("%d:%s:%d"), i, *Info[i].Name.ToString(), Info[i].ParentIndex));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetBlendSpaceInfo(UBlendSpace* BlendSpace)
{
	TArray<FString> Out;
	if (!BlendSpace)
	{
		return Out;
	}
	for (int32 i = 0; i < 2; ++i)
	{
		const FBlendParameter& Param = BlendSpace->GetBlendParameter(i);
		Out.Add(FString::Printf(TEXT("axis:%d:%s:%.3f:%.3f"), i, *Param.DisplayName, Param.Min, Param.Max));
	}
	for (const FBlendSample& Sample : BlendSpace->GetBlendSamples())
	{
		const FString AnimPath = Sample.Animation ? Sample.Animation->GetPathName() : FString(TEXT("none"));
		Out.Add(FString::Printf(TEXT("sample:%.3f,%.3f:%s"), Sample.SampleValue.X, Sample.SampleValue.Y, *AnimPath));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetMontageInfo(UAnimMontage* Montage)
{
	TArray<FString> Out;
	if (!Montage)
	{
		return Out;
	}
	for (int32 i = 0; i < Montage->GetNumSections(); ++i)
	{
		const FCompositeSection& Section = Montage->CompositeSections[i];
		Out.Add(FString::Printf(TEXT("section:%s:%.4f"), *Section.SectionName.ToString(), Section.GetTime()));
	}
	for (const FSlotAnimationTrack& Track : Montage->SlotAnimTracks)
	{
		Out.Add(FString::Printf(TEXT("slot:%s"), *Track.SlotName.ToString()));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetAnimGraphNodes(UEdGraph* Graph)
{
	TArray<FString> Out;
	if (!Graph)
	{
		return Out;
	}
	for (int32 i = 0; i < Graph->Nodes.Num(); ++i)
	{
		UEdGraphNode* Node = Graph->Nodes[i];
		if (!Node)
		{
			continue;
		}
		const FString Title = Node->GetNodeTitle(ENodeTitleType::FullTitle).ToString();
		Out.Add(FString::Printf(TEXT("%d:%s:%s:%s"),
			i, *Node->GetClass()->GetName(), *Node->GetName(), *Title));
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetAnimStateMachines(UEdGraph* Graph)
{
	TArray<FString> Out;
	if (!Graph)
	{
		return Out;
	}
	for (UEdGraphNode* Node : Graph->Nodes)
	{
		UAnimGraphNode_StateMachineBase* Machine = Cast<UAnimGraphNode_StateMachineBase>(Node);
		if (!Machine)
		{
			continue;
		}
		const FString MachineName = Machine->GetStateMachineName();
		UAnimationStateMachineGraph* MachineGraph = Machine->EditorStateMachineGraph;
		if (!MachineGraph)
		{
			continue;
		}
		for (UEdGraphNode* StateNode : MachineGraph->Nodes)
		{
			UAnimStateNode* State = Cast<UAnimStateNode>(StateNode);
			if (State)
			{
				Out.Add(FString::Printf(TEXT("%s:%s"), *MachineName, *State->GetStateName()));
			}
		}
	}
	return Out;
}

TArray<FString> UUEMCPRuntimeLibrary::GetRuntimeAnimState(const FString& ActorName)
{
	TArray<FString> Out;
	UWorld* World = GEditor ? GEditor->PlayWorld : nullptr;
	if (!World)
	{
		return Out;
	}
	for (TObjectIterator<AActor> It; It; ++It)
	{
		AActor* Actor = *It;
		if (!Actor || Actor->GetWorld() != World || Actor->GetName() != ActorName)
		{
			continue;
		}
		TArray<USkeletalMeshComponent*> Comps;
		Actor->GetComponents<USkeletalMeshComponent>(Comps);
		for (USkeletalMeshComponent* Mesh : Comps)
		{
			if (!Mesh)
			{
				continue;
			}
			UAnimInstance* Anim = Mesh->GetAnimInstance();
			if (!Anim)
			{
				Out.Add(FString::Printf(TEXT("noAnimInstance:%s"), *Mesh->GetName()));
				continue;
			}
			Out.Add(FString::Printf(TEXT("animInstance:%s:%s"), *Mesh->GetName(), *Anim->GetClass()->GetName()));
			if (UAnimMontage* Montage = Anim->GetCurrentActiveMontage())
			{
				Out.Add(FString::Printf(TEXT("montage:%s:%s"), *Mesh->GetName(), *Montage->GetPathName()));
				Out.Add(FString::Printf(TEXT("montagePosition:%s:%.4f"), *Mesh->GetName(), Anim->Montage_GetPosition(Montage)));
				Out.Add(FString::Printf(TEXT("montagePlayRate:%s:%.4f"), *Mesh->GetName(), Anim->Montage_GetPlayRate(Montage)));
				Out.Add(FString::Printf(TEXT("montageSection:%s:%s"), *Mesh->GetName(), *Anim->Montage_GetCurrentSection(Montage).ToString()));
			}
			TArray<FName> CurveNames;
			Anim->GetActiveCurveNames(EAnimCurveType::AttributeCurve, CurveNames);
			for (const FName& CurveName : CurveNames)
			{
				Out.Add(FString::Printf(TEXT("curve:%s:%s:%.4f"), *Mesh->GetName(), *CurveName.ToString(), Anim->GetCurveValue(CurveName)));
			}
			// GetCurrentStateName(MachineIndex) reverse-indexes AnimNodeProperties,
			// which holds EVERY anim node (not just state machines) and only
			// checkSlow-validates the struct type (disabled in Development). Probing
			// blind indices reinterprets a non-state-machine node as
			// FAnimNode_StateMachine and crashes with an access violation (live-caught
			// on UE 5.7). Enumerate the real state-machine properties and derive each
			// one's MachineIndex from the same array the engine uses.
			if (IAnimClassInterface* AnimClass = IAnimClassInterface::GetFromClass(Anim->GetClass()))
			{
				const TArray<FStructProperty*>& NodeProps = AnimClass->GetAnimNodeProperties();
				const int32 NumProps = NodeProps.Num();
				for (int32 i = 0; i < NumProps; ++i)
				{
					const FStructProperty* Prop = NodeProps[i];
					if (Prop && Prop->Struct && Prop->Struct->IsChildOf(FAnimNode_StateMachine::StaticStruct()))
					{
						const int32 MachineIndex = NumProps - 1 - i; // engine reverse indexing
						const FName State = Anim->GetCurrentStateName(MachineIndex);
						if (!State.IsNone())
						{
							Out.Add(FString::Printf(TEXT("state:%s:%d:%s"), *Mesh->GetName(), MachineIndex, *State.ToString()));
						}
					}
				}
			}
		}
		break;
	}
	return Out;
}

// ---------------------------------------------------------------------------
// PIE viewport identity (P2-12 capture observability)
// ---------------------------------------------------------------------------

FString UUEMCPRuntimeLibrary::GetPIEViewportIdentity()
{
	FViewport* Viewport = GEditor ? GEditor->GetPIEViewport() : nullptr;
	if (!Viewport && GEngine && GEngine->GameViewport)
	{
		Viewport = GEngine->GameViewport->Viewport;
	}
	if (!Viewport)
	{
		return TEXT("viewport=none");
	}
	const FIntPoint Size = Viewport->GetSizeXY();
	FString Identity = FString::Printf(TEXT("viewport=%dx%d"), Size.X, Size.Y);
	if (Viewport->IsSlateViewport() && FSlateApplication::IsInitialized())
	{
		FSceneViewport* SceneViewport = static_cast<FSceneViewport*>(Viewport);
		TSharedPtr<SViewport> Widget = SceneViewport->GetViewportWidget().Pin();
		if (Widget.IsValid())
		{
			TSharedPtr<SWindow> Window = FSlateApplication::Get().FindWidgetWindow(Widget.ToSharedRef());
			if (Window.IsValid())
			{
				Identity += FString::Printf(TEXT(";title=%s"), *Window->GetTitle().ToString());
			}
		}
	}
	return Identity;
}

// ---------------------------------------------------------------------------
// Generic asset metadata (Batch 3, P1-5 asset.detail, read-only)
// ---------------------------------------------------------------------------

TArray<FString> UUEMCPRuntimeLibrary::GetAssetProperties(UObject* Asset)
{
	TArray<FString> Out;
	if (!Asset)
	{
		return Out;
	}
	UClass* Class = Asset->GetClass();
	if (!Class)
	{
		return Out;
	}
	int32 Count = 0;
	for (TFieldIterator<FProperty> It(Class); It && Count < 256; ++It)
	{
		FProperty* Prop = *It;
		if (!Prop || Prop->HasAnyPropertyFlags(CPF_Deprecated))
		{
			continue;
		}
		FString ValueStr;
		// Pure property-memory export: no function invocation, no transient
		// UObject handed back to Python (object refs export as path strings).
		Prop->ExportTextItem_InContainer(ValueStr, Asset, nullptr, Asset, PPF_None);
		ValueStr.ReplaceInline(TEXT("\n"), TEXT(" "));
		ValueStr.ReplaceInline(TEXT("\r"), TEXT(" "));
		ValueStr.ReplaceInline(TEXT("\t"), TEXT(" "));
		if (ValueStr.Len() > 256)
		{
			ValueStr = ValueStr.Left(256) + TEXT("...");
		}
		Out.Add(FString::Printf(TEXT("%s:%s:%s"),
			*Prop->GetName(), *Prop->GetClass()->GetName(), *ValueStr));
		++Count;
	}
	return Out;
}

// ---------------------------------------------------------------------------
// Safe primitive property write (Batch 3, P1-8)
// ---------------------------------------------------------------------------

FString UUEMCPRuntimeLibrary::SetObjectProperty(UObject* Target, const FString& PropertyName, const FString& ValueString)
{
	if (!Target)
	{
		return TEXT("error:target_null");
	}
	UClass* Class = Target->GetClass();
	if (!Class)
	{
		return TEXT("error:class_null");
	}
	FProperty* Prop = Class->FindPropertyByName(FName(*PropertyName));
	if (!Prop)
	{
		return TEXT("error:property_not_found");
	}
	if (Prop->HasAnyPropertyFlags(CPF_Deprecated | CPF_Transient | CPF_DisableEditOnInstance))
	{
		return TEXT("error:property_not_editable");
	}
	// Only primitive scalar properties are writable. Object/struct/array writes
	// can destabilize the object graph (the P0-3 crash class) and stay out.
	const bool bPrimitive =
		Prop->IsA<FBoolProperty>() || Prop->IsA<FIntProperty>() ||
		Prop->IsA<FFloatProperty>() || Prop->IsA<FDoubleProperty>() ||
		Prop->IsA<FStrProperty>() || Prop->IsA<FNameProperty>() ||
		Prop->IsA<FTextProperty>() || Prop->IsA<FEnumProperty>() ||
		Prop->IsA<FByteProperty>();
	if (!bPrimitive)
	{
		return FString::Printf(TEXT("error:unsupported_property_type:%s"), *Prop->GetClass()->GetName());
	}
	void* ValuePtr = Prop->ContainerPtrToValuePtr<void>(Target);
	// ImportTextItem parses + type-validates the textual value into the property.
	const TCHAR* ParseResult = Prop->ImportText_Direct(*ValueString, ValuePtr, Target, PPF_None);
	if (!ParseResult)
	{
		return TEXT("error:import_failed");
	}
	FPropertyChangedEvent PropertyChangedEvent(Prop);
	Target->PostEditChangeProperty(PropertyChangedEvent);
	// Read back to verify the write actually landed.
	FString ReadBack;
	Prop->ExportTextItem_InContainer(ReadBack, Target, nullptr, Target, PPF_None);
	return FString::Printf(TEXT("ok:%s:%s"), *Prop->GetClass()->GetName(), *ReadBack);
}

// ---------------------------------------------------------------------------
// Blueprint graph editing (Batch 4, P1-6)
// Safety per P0-3 conclusion: loaded blueprint only, FScopedTransaction +
// Modify(), every node/pin pointer validated before use, no blind indexing,
// mark structurally modified so the caller compiles explicitly afterwards.
// ---------------------------------------------------------------------------

namespace
{
	UEdGraph* FindBlueprintGraph(UBlueprint* Blueprint, const FString& GraphName)
	{
		if (!Blueprint)
		{
			return nullptr;
		}
		auto Match = [&](const TArray<UEdGraph*>& Graphs) -> UEdGraph*
		{
			for (UEdGraph* Graph : Graphs)
			{
				if (Graph && Graph->GetFName().ToString() == GraphName)
				{
					return Graph;
				}
			}
			return nullptr;
		};
		if (UEdGraph* G = Match(Blueprint->UbergraphPages)) { return G; }
		if (UEdGraph* G = Match(Blueprint->FunctionGraphs)) { return G; }
		if (UEdGraph* G = Match(Blueprint->MacroGraphs)) { return G; }
		return nullptr;
	}

	UEdGraphNode* FindGraphNode(UEdGraph* Graph, const FString& NodeName)
	{
		if (!Graph)
		{
			return nullptr;
		}
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (Node && Node->GetFName().ToString() == NodeName)
			{
				return Node;
			}
		}
		// Fall back to a title match so callers can use a readable title.
		for (UEdGraphNode* Node : Graph->Nodes)
		{
			if (Node && Node->GetNodeTitle(ENodeTitleType::FullTitle).ToString() == NodeName)
			{
				return Node;
			}
		}
		return nullptr;
	}

	UEdGraphPin* FindNodePin(UEdGraphNode* Node, const FString& PinName)
	{
		if (!Node)
		{
			return nullptr;
		}
		for (UEdGraphPin* Pin : Node->Pins)
		{
			if (Pin && Pin->PinName.ToString() == PinName)
			{
				return Pin;
			}
		}
		return nullptr;
	}

	bool BlueprintHasVariable(UBlueprint* Blueprint, const FString& VarName)
	{
		if (!Blueprint)
		{
			return false;
		}
		for (const FBPVariableDescription& Var : Blueprint->NewVariables)
		{
			if (Var.VarName.ToString() == VarName)
			{
				return true;
			}
		}
		return false;
	}
}

FString UUEMCPRuntimeLibrary::ConnectBlueprintPins(UBlueprint* Blueprint, const FString& GraphName,
	const FString& SourceNode, const FString& SourcePin,
	const FString& TargetNode, const FString& TargetPin)
{
	if (!Blueprint) { return TEXT("error:blueprint_null"); }
	UEdGraph* Graph = FindBlueprintGraph(Blueprint, GraphName);
	if (!Graph) { return TEXT("error:graph_not_found"); }
	UEdGraphNode* SrcNode = FindGraphNode(Graph, SourceNode);
	if (!SrcNode) { return TEXT("error:source_node_not_found"); }
	UEdGraphNode* DstNode = FindGraphNode(Graph, TargetNode);
	if (!DstNode) { return TEXT("error:target_node_not_found"); }
	UEdGraphPin* SrcPin = FindNodePin(SrcNode, SourcePin);
	if (!SrcPin) { return TEXT("error:source_pin_not_found"); }
	UEdGraphPin* DstPin = FindNodePin(DstNode, TargetPin);
	if (!DstPin) { return TEXT("error:target_pin_not_found"); }
	if (SrcPin->Direction != EGPD_Output) { return TEXT("error:source_pin_not_output"); }
	if (DstPin->Direction != EGPD_Input) { return TEXT("error:target_pin_not_input"); }
	if (SrcPin == DstPin) { return TEXT("error:same_pin"); }

	const FScopedTransaction Transaction(NSLOCTEXT("UEMCP", "ConnectPins", "UEMCP Connect Blueprint Pins"));
	Blueprint->Modify();
	Graph->Modify();
	SrcNode->Modify();
	DstNode->Modify();
	SrcPin->MakeLinkTo(DstPin);
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	return TEXT("ok");
}

FString UUEMCPRuntimeLibrary::DisconnectBlueprintPins(UBlueprint* Blueprint, const FString& GraphName,
	const FString& SourceNode, const FString& SourcePin,
	const FString& TargetNode, const FString& TargetPin)
{
	if (!Blueprint) { return TEXT("error:blueprint_null"); }
	UEdGraph* Graph = FindBlueprintGraph(Blueprint, GraphName);
	if (!Graph) { return TEXT("error:graph_not_found"); }
	UEdGraphNode* SrcNode = FindGraphNode(Graph, SourceNode);
	if (!SrcNode) { return TEXT("error:source_node_not_found"); }
	UEdGraphNode* DstNode = FindGraphNode(Graph, TargetNode);
	if (!DstNode) { return TEXT("error:target_node_not_found"); }
	UEdGraphPin* SrcPin = FindNodePin(SrcNode, SourcePin);
	if (!SrcPin) { return TEXT("error:source_pin_not_found"); }
	UEdGraphPin* DstPin = FindNodePin(DstNode, TargetPin);
	if (!DstPin) { return TEXT("error:target_pin_not_found"); }

	const FScopedTransaction Transaction(NSLOCTEXT("UEMCP", "DisconnectPins", "UEMCP Disconnect Blueprint Pins"));
	Blueprint->Modify();
	Graph->Modify();
	SrcNode->Modify();
	DstNode->Modify();
	SrcPin->BreakLinkTo(DstPin);
	DstPin->BreakLinkTo(SrcPin);
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	return TEXT("ok");
}

FString UUEMCPRuntimeLibrary::DeleteBlueprintNode(UBlueprint* Blueprint, const FString& GraphName, const FString& NodeName)
{
	if (!Blueprint) { return TEXT("error:blueprint_null"); }
	UEdGraph* Graph = FindBlueprintGraph(Blueprint, GraphName);
	if (!Graph) { return TEXT("error:graph_not_found"); }
	UEdGraphNode* Node = FindGraphNode(Graph, NodeName);
	if (!Node) { return TEXT("error:node_not_found"); }

	const FScopedTransaction Transaction(NSLOCTEXT("UEMCP", "DeleteNode", "UEMCP Delete Blueprint Node"));
	Blueprint->Modify();
	Graph->Modify();
	Node->Modify();
	FBlueprintEditorUtils::RemoveNode(Blueprint, Node, true);
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	return TEXT("ok");
}

FString UUEMCPRuntimeLibrary::AddBlueprintNode(UBlueprint* Blueprint, const FString& GraphName,
	const FString& NodeType, const FString& MemberName)
{
	if (!Blueprint) { return TEXT("error:blueprint_null"); }
	UEdGraph* Graph = FindBlueprintGraph(Blueprint, GraphName);
	if (!Graph) { return TEXT("error:graph_not_found"); }

	const FScopedTransaction Transaction(NSLOCTEXT("UEMCP", "AddNode", "UEMCP Add Blueprint Node"));
	Blueprint->Modify();
	Graph->Modify();

	UEdGraphNode* NewNode = nullptr;
	if (NodeType == TEXT("knot"))
	{
		FGraphNodeCreator<UK2Node_Knot> Creator(*Graph);
		NewNode = Creator.CreateNode();
		Creator.Finalize();
	}
	else if (NodeType == TEXT("comment"))
	{
		FGraphNodeCreator<UEdGraphNode_Comment> Creator(*Graph);
		NewNode = Creator.CreateNode();
		Creator.Finalize();
	}
	else if (NodeType == TEXT("variable_get") || NodeType == TEXT("variable_set"))
	{
		if (MemberName.IsEmpty()) { return TEXT("error:member_name_required"); }
		if (!BlueprintHasVariable(Blueprint, MemberName)) { return TEXT("error:variable_not_found"); }
		if (NodeType == TEXT("variable_get"))
		{
			FGraphNodeCreator<UK2Node_VariableGet> Creator(*Graph);
			UK2Node_VariableGet* Node = Creator.CreateNode();
			Node->VariableReference.SetSelfMember(FName(*MemberName));
			Creator.Finalize();
			NewNode = Node;
		}
		else
		{
			FGraphNodeCreator<UK2Node_VariableSet> Creator(*Graph);
			UK2Node_VariableSet* Node = Creator.CreateNode();
			Node->VariableReference.SetSelfMember(FName(*MemberName));
			Creator.Finalize();
			NewNode = Node;
		}
	}
	else if (NodeType == TEXT("call_function"))
	{
		if (MemberName.IsEmpty()) { return TEXT("error:member_name_required"); }
		UClass* OwnerClass = Blueprint->ParentClass;
		if (!OwnerClass) { return TEXT("error:parent_class_null"); }
		UFunction* Func = OwnerClass->FindFunctionByName(FName(*MemberName));
		if (!Func) { return FString::Printf(TEXT("error:function_not_found:%s"), *MemberName); }
		FGraphNodeCreator<UK2Node_CallFunction> Creator(*Graph);
		UK2Node_CallFunction* Node = Creator.CreateNode();
		Node->FunctionReference.SetExternalMember(FName(*MemberName), OwnerClass);
		Creator.Finalize();
		Node->AllocateDefaultPins();
		NewNode = Node;
	}
	else if (NodeType == TEXT("event"))
	{
		if (MemberName.IsEmpty()) { return TEXT("error:member_name_required"); }
		UClass* OwnerClass = Blueprint->ParentClass;
		if (!OwnerClass) { return TEXT("error:parent_class_null"); }
		UFunction* Func = OwnerClass->FindFunctionByName(FName(*MemberName));
		if (!Func) { return FString::Printf(TEXT("error:event_not_found:%s"), *MemberName); }
		FGraphNodeCreator<UK2Node_Event> Creator(*Graph);
		UK2Node_Event* Node = Creator.CreateNode();
		Node->EventReference.SetExternalMember(FName(*MemberName), OwnerClass);
		Creator.Finalize();
		Node->AllocateDefaultPins();
		NewNode = Node;
	}
	else
	{
		return FString::Printf(TEXT("error:unsupported_node_type:%s"), *NodeType);
	}

	if (!NewNode) { return TEXT("error:create_node_failed"); }
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
	return FString::Printf(TEXT("ok:%s"), *NewNode->GetFName().ToString());
}