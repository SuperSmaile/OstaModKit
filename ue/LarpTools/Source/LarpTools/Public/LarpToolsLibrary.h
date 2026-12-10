#pragma once
#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "EdGraph/EdGraphPin.h"
#include "LarpToolsLibrary.generated.h"

class UBlueprint;
class UUserDefinedEnum;
class UActorComponent;
class UStaticMesh;

UCLASS()
class LARPTOOLS_API ULarpToolsLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()
public:

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static bool SetSCSNodeGuid(UBlueprint* Blueprint, FName VariableName, const FString& Guid);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static UActorComponent* AddSCSComponent(UBlueprint* Blueprint, TSubclassOf<UActorComponent> ComponentClass, FName VariableName, FName ParentVariableName);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static FString DescribeComponents(UBlueprint* Blueprint);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static UActorComponent* GetInheritedComponentOverride(UBlueprint* ChildBlueprint, FName VariableName);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static int32 SetUserEnumCount(UUserDefinedEnum* Enum, int32 Count);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static FEdGraphPinType GetEnumPinType(UEnum* Enum);

	// Object (or class) reference pin type, optionally as an array. Python's own helpers give an
	// opaque struct that silently turns into an int for some classes, so build it here.
	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static FEdGraphPinType GetObjectPinType(UClass* ObjectClass, bool bClassReference, bool bArray);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static bool SetPropertyFromText(UObject* Object, FName PropertyName, const FString& Text);

	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static FString GetPropertyText(UObject* Object, FName PropertyName);

	// Replaces the simple collision of a static mesh with exact shapes (e.g. taken from a cooked mesh).
	// HullVerts holds all convex hull vertices back to back, HullSizes the vertex count of each hull.
	// Boxes: center, full size (X,Y,Z like FKBoxElem) and rotation per box.
	// TraceFlag: 0 = default, 1 = simple and complex, 2 = simple as complex, 3 = complex as simple.
	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static bool SetSimpleCollision(UStaticMesh* Mesh, const TArray<FVector>& HullVerts, const TArray<int32>& HullSizes,
		const TArray<FVector>& BoxCenters, const TArray<FVector>& BoxSizes, const TArray<FRotator>& BoxRotations, int32 TraceFlag);

	// Adds spheres (center, radius) and capsules (center, rotation, radius, length) to the simple collision.
	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static bool AddRoundCollision(UStaticMesh* Mesh, const TArray<FVector>& SphereCenters, const TArray<float>& SphereRadii,
		const TArray<FVector>& SphylCenters, const TArray<FRotator>& SphylRotations, const TArray<float>& SphylRadii, const TArray<float>& SphylLengths);

	// Counts of the simple collision shapes: "convex=N box=N sphere=N sphyl=N trace=N".
	UFUNCTION(BlueprintCallable, Category = "LarpTools")
	static FString DescribeCollision(UStaticMesh* Mesh);
};
