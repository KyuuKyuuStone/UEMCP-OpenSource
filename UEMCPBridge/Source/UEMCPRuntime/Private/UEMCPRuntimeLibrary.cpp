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