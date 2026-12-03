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
#include "Misc/FileHelper.h"
#include "IImageWrapper.h"
#include "IImageWrapperModule.h"
#include "Modules/ModuleManager.h"
#if ENGINE_MAJOR_VERSION == 5 && ENGINE_MINOR_VERSION >= 6
#include "InputKeyEventArgs.h"
#endif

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