// 에디터 파이썬에서 못 하는 거 여기서
#include "LarpToolsLibrary.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/SimpleConstructionScript.h"
#include "Engine/SCS_Node.h"
#include "Engine/InheritableComponentHandler.h"
#include "Components/ActorComponent.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Modules/ModuleManager.h"
#include "Engine/UserDefinedEnum.h"
#include "Kismet2/EnumEditorUtils.h"
#include "EdGraphSchema_K2.h"
#include "Engine/StaticMesh.h"
#include "PhysicsEngine/BodySetup.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, LarpTools)

static FString GuidStr(const FGuid& G) { return FString::Printf(TEXT("%08X-%08X-%08X-%08X"), G.A, G.B, G.C, G.D); }

static bool ParseGuid(const FString& S, FGuid& Out)
{
	TArray<FString> P; S.ParseIntoArray(P, TEXT("-"));
	if (P.Num() != 4) return false;
	uint32 V[4];
	for (int i = 0; i < 4; ++i) V[i] = (uint32)FParse::HexNumber64(*P[i]);
	Out = FGuid(V[0], V[1], V[2], V[3]);
	return true;
}

bool ULarpToolsLibrary::SetSCSNodeGuid(UBlueprint* BP, FName Var, const FString& Guid)
{
	if (!BP || !BP->SimpleConstructionScript) return false;
	USCS_Node* N = BP->SimpleConstructionScript->FindSCSNode(Var);
	FGuid G;
	if (!N || !ParseGuid(Guid, G)) return false;
	BP->Modify(); N->Modify();
	N->VariableGuid = G;
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(BP);
	return true;
}

UActorComponent* ULarpToolsLibrary::AddSCSComponent(UBlueprint* BP, TSubclassOf<UActorComponent> Cls, FName Var, FName ParentVar)
{
	if (!BP || !BP->SimpleConstructionScript || !*Cls) return nullptr;
	USimpleConstructionScript* SCS = BP->SimpleConstructionScript;
	if (SCS->FindSCSNode(Var)) return nullptr;
	SCS->Modify();
	USCS_Node* N = SCS->CreateNode(Cls, Var);
	if (ParentVar.IsNone())
	{
		TArray<USCS_Node*> Roots = SCS->GetRootNodes();
		for (USCS_Node* R : Roots) if (R == SCS->GetDefaultSceneRootNode()) SCS->RemoveNode(R, false);
		SCS->AddNode(N);
	}
	else if (USCS_Node* P = SCS->FindSCSNode(ParentVar))
	{
		P->AddChildNode(N);
	}
	else
	{

		USCS_Node* PN = nullptr;
		for (UClass* C = BP->ParentClass; C && !PN; C = C->GetSuperClass())
			if (UBlueprintGeneratedClass* BPGC = Cast<UBlueprintGeneratedClass>(C))
				if (BPGC->SimpleConstructionScript) PN = BPGC->SimpleConstructionScript->FindSCSNode(ParentVar);
		if (!PN) return nullptr;
		TArray<USCS_Node*> Roots = SCS->GetRootNodes();
		for (USCS_Node* R : Roots) if (R == SCS->GetDefaultSceneRootNode()) SCS->RemoveNode(R, false);
		SCS->AddNode(N);
		N->SetParent(PN);
	}
	SCS->ValidateSceneRootNodes();
	FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(BP);
	return N->ComponentTemplate;
}

FString ULarpToolsLibrary::DescribeComponents(UBlueprint* BP)
{
	if (!BP) return TEXT("null");
	FString R;
	if (USimpleConstructionScript* SCS = BP->SimpleConstructionScript)
	{
		for (USCS_Node* N : SCS->GetAllNodes())
		{
			USCS_Node* P = SCS->FindParentNode(N);
			R += FString::Printf(TEXT("node %s guid=%s class=%s parent=%s tmpl=%s\n"), *N->GetVariableName().ToString(), *GuidStr(N->VariableGuid),
				N->ComponentClass ? *N->ComponentClass->GetName() : TEXT("?"), P ? *P->GetVariableName().ToString() : TEXT("<root>"),
				N->ComponentTemplate ? *N->ComponentTemplate->GetName() : TEXT("?"));
		}
	}
	if (UInheritableComponentHandler* ICH = BP->GetInheritableComponentHandler(false))
	{
		TArray<UActorComponent*> T; ICH->GetAllTemplates(T);
		for (auto It = ICH->CreateRecordIterator(); It; ++It)
		{
			const FComponentKey& K = It->ComponentKey;
			R += FString::Printf(TEXT("ich owner=%s var=%s guid=%s tmpl=%s\n"), K.GetComponentOwner() ? *K.GetComponentOwner()->GetPathName() : TEXT("?"),
				*K.GetSCSVariableName().ToString(), *GuidStr(K.GetAssociatedGuid()), It->ComponentTemplate ? *It->ComponentTemplate->GetName() : TEXT("?"));
		}
	}
	return R;
}

UActorComponent* ULarpToolsLibrary::GetInheritedComponentOverride(UBlueprint* Child, FName Var)
{
	if (!Child) return nullptr;
	for (UClass* C = Child->ParentClass; C; C = C->GetSuperClass())
	{
		UBlueprintGeneratedClass* BPGC = Cast<UBlueprintGeneratedClass>(C);
		if (!BPGC || !BPGC->SimpleConstructionScript) continue;
		if (USCS_Node* N = BPGC->SimpleConstructionScript->FindSCSNode(Var))
		{
			Child->Modify();
			UInheritableComponentHandler* ICH = Child->GetInheritableComponentHandler(true);
			FComponentKey Key(N);
			UActorComponent* T = ICH->GetOverridenComponentTemplate(Key);
			if (!T) T = ICH->CreateOverridenComponentTemplate(Key);
			if (T) T->Modify();
			return T;
		}
	}
	return nullptr;
}

int32 ULarpToolsLibrary::SetUserEnumCount(UUserDefinedEnum* Enum, int32 Count)
{
	if (!Enum) return -1;
	while (Enum->NumEnums() - 1 < Count) FEnumEditorUtils::AddNewEnumeratorForUserDefinedEnum(Enum);
	return Enum->NumEnums() - 1;
}

FEdGraphPinType ULarpToolsLibrary::GetEnumPinType(UEnum* Enum)
{
	FEdGraphPinType T;
	T.PinCategory = UEdGraphSchema_K2::PC_Byte;
	T.PinSubCategoryObject = Enum;
	return T;
}

FEdGraphPinType ULarpToolsLibrary::GetObjectPinType(UClass* ObjectClass, bool bClassReference, bool bArray)
{
	FEdGraphPinType T;
	T.PinCategory = bClassReference ? UEdGraphSchema_K2::PC_Class : UEdGraphSchema_K2::PC_Object;
	T.PinSubCategoryObject = ObjectClass ? ObjectClass : UObject::StaticClass();
	T.ContainerType = bArray ? EPinContainerType::Array : EPinContainerType::None;
	return T;
}

bool ULarpToolsLibrary::SetPropertyFromText(UObject* Obj, FName Name, const FString& Text)
{
	if (!Obj) return false;
	FProperty* P = Obj->GetClass()->FindPropertyByName(Name);
	if (!P) return false;
	Obj->Modify();
	const TCHAR* R = P->ImportText_InContainer(*Text, Obj, Obj, PPF_None);
	Obj->PostEditChange();
	Obj->MarkPackageDirty();
	return R != nullptr;
}

FString ULarpToolsLibrary::GetPropertyText(UObject* Obj, FName Name)
{
	if (!Obj) return TEXT("<null>");
	FProperty* P = Obj->GetClass()->FindPropertyByName(Name);
	if (!P) return TEXT("<no property>");
	FString S; P->ExportText_InContainer(0, S, Obj, Obj, Obj, PPF_None);
	return S;
}

bool ULarpToolsLibrary::SetSimpleCollision(UStaticMesh* Mesh, const TArray<FVector>& HullVerts, const TArray<int32>& HullSizes,
	const TArray<FVector>& BoxCenters, const TArray<FVector>& BoxSizes, const TArray<FRotator>& BoxRotations, int32 TraceFlag)
{
	if (!Mesh) return false;
	Mesh->Modify();
	if (!Mesh->GetBodySetup()) Mesh->CreateBodySetup();
	UBodySetup* BS = Mesh->GetBodySetup();
	BS->Modify();
	BS->RemoveSimpleCollision();
	int32 Off = 0;
	for (int32 N : HullSizes)
	{
		if (N <= 0 || Off + N > HullVerts.Num()) return false;
		FKConvexElem E;
		E.VertexData.Append(&HullVerts[Off], N);
		E.UpdateElemBox();
		BS->AggGeom.ConvexElems.Add(E);
		Off += N;
	}
	for (int32 i = 0; i < BoxCenters.Num() && i < BoxSizes.Num(); ++i)
	{
		FKBoxElem B(BoxSizes[i].X, BoxSizes[i].Y, BoxSizes[i].Z);
		B.Center = BoxCenters[i];
		B.Rotation = BoxRotations.IsValidIndex(i) ? BoxRotations[i] : FRotator::ZeroRotator;
		BS->AggGeom.BoxElems.Add(B);
	}
	BS->CollisionTraceFlag = (ECollisionTraceFlag)FMath::Clamp(TraceFlag, 0, 3);
	BS->InvalidatePhysicsData();
	BS->CreatePhysicsMeshes();
	Mesh->bCustomizedCollision = true;   // keep these shapes on reimport
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	return true;
}

FString ULarpToolsLibrary::DescribeCollision(UStaticMesh* Mesh)
{
	if (!Mesh || !Mesh->GetBodySetup()) return TEXT("no body setup");
	const FKAggregateGeom& G = Mesh->GetBodySetup()->AggGeom;
	return FString::Printf(TEXT("convex=%d box=%d sphere=%d sphyl=%d trace=%d"), G.ConvexElems.Num(), G.BoxElems.Num(),
		G.SphereElems.Num(), G.SphylElems.Num(), (int32)Mesh->GetBodySetup()->CollisionTraceFlag);
}

bool ULarpToolsLibrary::AddRoundCollision(UStaticMesh* Mesh, const TArray<FVector>& SphereCenters, const TArray<float>& SphereRadii,
	const TArray<FVector>& SphylCenters, const TArray<FRotator>& SphylRotations, const TArray<float>& SphylRadii, const TArray<float>& SphylLengths)
{
	if (!Mesh) return false;
	if (!Mesh->GetBodySetup()) Mesh->CreateBodySetup();
	UBodySetup* BS = Mesh->GetBodySetup();
	BS->Modify();
	for (int32 i = 0; i < SphereCenters.Num() && i < SphereRadii.Num(); ++i)
	{
		FKSphereElem S(SphereRadii[i]);
		S.Center = SphereCenters[i];
		BS->AggGeom.SphereElems.Add(S);
	}
	for (int32 i = 0; i < SphylCenters.Num() && i < SphylRadii.Num() && i < SphylLengths.Num(); ++i)
	{
		FKSphylElem C(SphylRadii[i], SphylLengths[i]);
		C.Center = SphylCenters[i];
		C.Rotation = SphylRotations.IsValidIndex(i) ? SphylRotations[i] : FRotator::ZeroRotator;
		BS->AggGeom.SphylElems.Add(C);
	}
	BS->InvalidatePhysicsData();
	BS->CreatePhysicsMeshes();
	Mesh->bCustomizedCollision = true;
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	return true;
}
