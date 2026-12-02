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
	const FInputKeyParams Params(Key, bPressed ? IE_Pressed : IE_Released, 1.0, false);
	PC->InputKey(Params);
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

bool UUEMCPRuntimeLibrary::AddWidget(const FString& BlueprintPath, const FString& ClassName,
	const FString& WidgetName, const FString& ParentName)
{
	UWidgetTree* Tree = GetWidgetTree(BlueprintPath);
	if (!Tree)
	{
		return false;
	}
	UClass* WidgetClass = LoadObject<UClass>(nullptr, *ClassName);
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
// In-editor PIE composites the scene + UMG through Slate, so reading the raw
// FViewport backbuffer yields a blank/white surface.  The correct surface is
// the PIE viewport's Slate widget: FSlateApplication::TakeScreenshot renders
// that widget (scene texture + game-layer/UMG overlay) exactly as displayed.
// Fall back to ReadPixels only when the widget is unavailable.
// ---------------------------------------------------------------------------

bool UUEMCPRuntimeLibrary::CapturePIEViewport(const FString& FilePath, int32& OutWidth, int32& OutHeight)
{
	OutWidth = 0;
	OutHeight = 0;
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

	// Preferred: render the PIE viewport's Slate widget (scene + UMG as shown).
	if (Viewport->IsSlateViewport() && FSlateApplication::IsInitialized())
	{
		FSceneViewport* SceneViewport = static_cast<FSceneViewport*>(Viewport);
		TSharedPtr<SViewport> Widget = SceneViewport->GetViewportWidget().Pin();
		if (Widget.IsValid())
		{
			FIntVector ShotSize(0, 0, 0);
			if (FSlateApplication::Get().TakeScreenshot(Widget.ToSharedRef(), Pixels, ShotSize))
			{
				Size = FIntPoint(ShotSize.X, ShotSize.Y);
				bGotPixels = Size.X > 0 && Size.Y > 0 && Pixels.Num() == Size.X * Size.Y;
			}
		}
	}

	// Fallback: raw backbuffer read (valid for standalone / new-window PIE).
	if (!bGotPixels)
	{
		Size = Viewport->GetSizeXY();
		if (Size.X <= 0 || Size.Y <= 0)
		{
			return false;
		}
		bGotPixels = Viewport->ReadPixels(Pixels) && Pixels.Num() == Size.X * Size.Y;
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
	auto Inputs = Expression->GetInputsView();
	for (int32 i = 0; i < Inputs.Num(); ++i)
	{
		const FName Name = Expression->GetInputName(i);
		Out.Add(Name.IsNone() ? FString::Printf(TEXT("Input%d"), i) : Name.ToString());
	}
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