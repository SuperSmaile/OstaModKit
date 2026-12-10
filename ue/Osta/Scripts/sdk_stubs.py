# Stand-ins for the game's own classes and assets.
#
# Mods subclass real Osta blueprints (ItemParent, PlayerCarParent...) and point at real game assets
# (materials, sounds). The editor has none of them, so we build hollow look-alikes at the exact same
# paths, with the same component names and GUIDs. The cooker only packs /Game/Mods, so these never
# ship: in game every reference lands on the real thing.
#
# Rule of thumb: if a GUID here changes, inherited component overrides silently stop working in game.
import json, os, struct, tempfile, wave
import unreal

EAL = unreal.EditorAssetLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
BPL = unreal.BlueprintEditorLibrary
MEL = unreal.MaterialEditingLibrary
LT = unreal.LarpToolsLibrary
T = BPL.get_basic_type_by_name


def log(msg):
    unreal.log("SDK_ " + msg)


def fresh(path):
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)


# Class stubs: path, parent, components (name, class, parent component, guid), variables.
# Parent "None" for a component means "make it the root".
ITEM_VARS = [
    ("DefaultPrice", "int64"), ("CurrentPrice", "int64"), ("SellingPrice", "int64"),
    ("IsForSale", "bool"), ("CanBeEquipped", "bool"), ("EquippedTransform", "transform"),
    ("PickUpSounds", "sound"), ("DropSounds", "sound"), ("UseSounds", "sound"),
    ("MetalsRestored", "bool"), ("WoodRestored", "bool"), ("Toggled", "bool"), ("InContainer", "bool"),
    ("Durability", "int"), ("MaxDurability", "int"), ("DurabilityAffectsPrice", "bool"),
    ("PartSlotNumber", "name"), ("MeshAttached", "mesh"),
    ("DefaultMetalContent", "int"), ("CurrentMetalContent", "real"), ("IsUpRight", "bool"),
    ("ForSaleSpawnTransformOffset", "transform"), ("IsPart", "bool"), ("IsInMuseumSlot", "bool"),
    ("ItemInBox", "actorclass"), ("ShippingBoxModel", "mesh"), ("BoxOffset", "transform"),
    ("ItemName", "string"), ("CrosshairDisplayName", "string"), ("IncompletePriceModifier", "int64"),
    ("BeyondRepair", "bool"), ("Satiation", "int"), ("Hydration", "int"),
    ("DurabilityOutItem", "actorclass"), ("DeletedOnDurabilityOut", "bool"),
    ("DurabilityOutSound", "sound"), ("PriceTagDisabled", "bool"), ("DebugItem", "bool"),
    ("PartsChanceMultiplier", "real"), ("Line1Text", "text"), ("Line2Text", "text"), ("Line3Text", "text"),
    ("Line4Text", "text"), ("AttachSound", "sound"), ("DetachSound", "sound"),
    ("ConfirmGrab", "bool"), ("ConfirmGrabText", "text"), ("IgnoreGunWalls", "bool"),
]

CLASSES = [
    {"path": "/Game/Items/ItemParent", "parent": "/Script/Engine.Actor", "vars": ITEM_VARS, "enum_vars": True,
     "components": [("RootMesh", "StaticMeshComponent", "None", "6AE44E2B-48841F66-36550F91-E829E728"),
                    ("PriceTag", "StaticMeshComponent", "RootMesh", "55E2E10F-4893C446-C28105B8-96F35883"),
                    ("PriceText", "TextRenderComponent", "RootMesh", "92F00A82-468E0716-90830FBE-60924921")]},
    {"path": "/Game/Items/BookParent", "parent": "/Game/Items/ItemParent",
     "vars": [("CheckableItems", "classarray")], "components": []},
    {"path": "/Game/StaticInteractable", "parent": "/Script/Engine.Actor", "vars": [],
     "components": [("RootMesh", "StaticMeshComponent", "None", "3B99DF7F-44669C45-976B15A1-478343A6")]},
    {"path": "/Game/StaticInteractables/Vehicles/TravelVehicle", "parent": "/Game/StaticInteractable", "vars": [],
     "components": [("StaticMesh", "StaticMeshComponent", "RootMesh", "DD1CF679-44554BFC-8969808F-100E504A"),
                    ("SpawnOrigin", "ArrowComponent", "RootMesh", "2AFDFFDA-4C089660-590879B3-FE376390")]},
    {"path": "/Game/StaticInteractables/Vehicles/PlayerCars/PlayerCarParent",
     "parent": "/Game/StaticInteractables/Vehicles/TravelVehicle", "vars": [], "components": []},
]


def load_class(path):
    if path.startswith("/Script/"):
        return unreal.load_class(None, path)
    return BPL.generated_class(unreal.load_asset(path))


def pin_type(kind, item_enum):
    obj = lambda c: LT.get_object_pin_type(c.static_class(), False, False)
    if kind in ("int", "int64", "bool", "real", "name", "string", "text"):
        return T(kind)
    return {
        "transform": lambda: BPL.get_struct_type(unreal.Transform.static_struct()),
        "sound": lambda: obj(unreal.SoundBase), "mesh": lambda: obj(unreal.StaticMesh),
        "actorclass": lambda: LT.get_object_pin_type(unreal.Actor.static_class(), True, False),
        # Osta keeps these as plain object references to classes, not as "class reference" pins
        "classarray": lambda: LT.get_object_pin_type(unreal.Class.static_class(), False, True),
    }[kind]()


def item_types_enum():
    path = "/Game/ItemTypes"
    e = unreal.load_asset(path) if EAL.does_asset_exist(path) else AT.create_asset("ItemTypes", "/Game", unreal.UserDefinedEnum, unreal.EnumFactory())
    LT.set_user_enum_count(e, 15)
    EAL.save_asset(path, only_if_is_dirty=False)
    return e


def build_class(spec, item_enum):
    path = spec["path"]
    fresh(path)
    bp = BPL.create_blueprint_asset_with_parent(path, load_class(spec["parent"]))
    for name, cls, parent, guid in spec["components"]:
        comp = LT.add_scs_component(bp, getattr(unreal, cls), name, parent)
        assert comp, "could not add %s to %s" % (name, path)
        assert LT.set_scs_node_guid(bp, name, guid), name
        if name == "RootMesh":
            comp.set_editor_property("static_mesh", unreal.load_asset("/Engine/BasicShapes/Cube"))
    for name, kind in spec["vars"]:
        if not BPL.add_member_variable(bp, name, pin_type(kind, item_enum)):
            unreal.log_warning("SDK_ variable failed " + name)
    if spec.get("enum_vars"):
        BPL.add_member_variable(bp, "ItemTypes", BPL.get_array_type(LT.get_enum_pin_type(item_enum)))
    BPL.compile_blueprint(bp)
    EAL.save_asset(path, only_if_is_dirty=False)
    log("class %s\n%s" % (path, LT.describe_components(bp)))


def mesh_stub(path):
    if EAL.does_asset_exist(path):
        return
    m = unreal.DynamicMesh()
    unreal.GeometryScript_Primitives.append_box(m, unreal.GeometryScriptPrimitiveOptions(), unreal.Transform(), 20, 20, 20, 0, 0, 0,
                                                unreal.GeometryScriptPrimitiveOriginMode.CENTER)
    o = unreal.GeometryScriptCreateNewStaticMeshAssetOptions()
    o.set_editor_property("enable_collision", False)
    unreal.GeometryScript_NewAssetUtils.create_new_static_mesh_asset_from_mesh(m, path, o)
    EAL.save_asset(path, only_if_is_dirty=False)


def sound_stub(path):
    if EAL.does_asset_exist(path):
        return
    wav = os.path.join(tempfile.gettempdir(), "osta_sdk_silence.wav")
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050); w.writeframes(b"\0\0" * 2205)
    folder, name = path.rsplit("/", 1)
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.destination_name = wav, folder, name
    t.automated, t.save, t.replace_existing = True, True, True
    AT.import_asset_tasks([t])


def material_stub(path, texture_params):
    """A plain material, plus texture parameters when some mod instance overrides them
    (an instance can only override parameters its parent actually has)."""
    if EAL.does_asset_exist(path):
        mat = unreal.load_asset(path)
        have = {str(n) for n in MEL.get_texture_parameter_names(mat)}
        if set(texture_params) <= have:
            return
        EAL.delete_asset(path)
    folder, name = path.rsplit("/", 1)
    mat = AT.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    for i, p in enumerate(sorted(texture_params)):
        node = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -400, i * 250)
        node.set_editor_property("parameter_name", p)
        if i == 0:
            MEL.connect_material_property(node, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.recompile_material(mat)
    EAL.save_asset(path, only_if_is_dirty=False)


def game_refs(manifests):
    """Every /Game path outside /Game/Mods that the mods point at, sorted by what it is."""
    mats, sounds, meshes = {}, set(), set()

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and v.startswith("/Game/") and not v.startswith("/Game/Mods/"):
            pkg = v.split(".")[0]
            if pkg.startswith("/Game/Materials/"):
                mats.setdefault(pkg, set())
            elif pkg.startswith("/Game/Sound/"):
                sounds.add(pkg)
            elif pkg.startswith("/Game/Meshes/"):
                meshes.add(pkg)

    for m in manifests:
        walk(m["meshes"])
        walk(m["blueprints"])
        for mi in m["materials"]:
            if mi.get("parent"):
                mats.setdefault(mi["parent"].split(".")[0], set()).update(mi["textures"].keys())
    return mats, sounds, meshes


def main():
    manifests = []
    for p in filter(None, os.environ.get("SDK_MANIFESTS", "").split(";")):
        with open(p, encoding="utf-8") as f:
            manifests.append(json.load(f))
    item_enum = item_types_enum()
    for spec in CLASSES:
        build_class(spec, item_enum)
    mats, sounds, meshes = game_refs(manifests)
    for p in sorted(meshes | {"/Game/Meshes/Box/20x30Box", "/Game/Meshes/PriceTag", "/Game/Meshes/PriceSticker"}):
        mesh_stub(p)
    for p in sorted(sounds | {"/Game/Sound/PickUp", "/Game/Sound/MediumDrop"}):
        sound_stub(p)
    for p, params in sorted(mats.items()):
        material_stub(p, params)
    log("OK stubs: %d classes, %d materials, %d sounds, %d meshes" % (len(CLASSES), len(mats), len(sounds), len(meshes)))


main()
