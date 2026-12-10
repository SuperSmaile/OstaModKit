# Osta Mod Kit

Everything you need to make content mods for Osta: new items, vehicles, props, with real meshes,
collision and game materials, cooked into a pak the game loads next to your UE4SS Lua.

No clicking around the Unreal editor. A mod is a folder with Lua, a `manifest.json` and some `.glb`
files. One command turns that into a pak, another drops it into the game. Since all of it is plain
text, an AI assistant can read and write your mod as easily as you can.

```
.\sdk.ps1 setup                       once: finds Unreal 5.5 and Osta, builds the editor plugin
.\sdk.ps1 new     MyMod               a working starter mod next to the kit
.\sdk.ps1 build   ..\MyMod            manifest + glb -> LogicMods\MyModAssets.pak
.\sdk.ps1 install ..\MyMod            copy Lua and pak into the game
.\sdk.ps1 recover <pak> ..\MyMod      lost your sources? rebuild them from a released pak
```

## What you need

| Tool | Why |
|------|-----|
| Unreal Engine **5.5** (Epic launcher) | cooks the pak, the same version as the game |
| Visual Studio 2022 Build Tools, "Desktop development with C++" | builds the small editor plugin once |
| .NET 10 SDK | only for `recover` |
| Osta with [UE4SS](https://github.com/UE4SS-RE/RE-UE4SS) | to run the result |
| Blender, optional | to make meshes; export as glTF binary (`.glb`) |

## How a mod is laid out

```
MyMod/
  mod/MyMod/              Lua, copied into ue4ss\Mods\MyMod
    Scripts/main.lua
    osta/                 kit helpers: assets.lua (pak classes and save ids), world.lua (spawning, hints)
  ue/
    manifest.json         the whole pak described as data
    source/meshes/*.glb
    source/textures/*.png
  build/LogicMods/        cooked output, never edit by hand
```

## The manifest

Four lists, built in this order: `textures`, `materials`, `meshes`, `blueprints`.

**meshes**: one entry per `.glb`. Material slots are matched by name (the material names in
Blender), so reordering them in Blender is safe. Point each slot at a game material such as
`/Game/Materials/OliveGreen.OliveGreen` or at one of your own material instances.

```json
{
  "name": "SM_Crate", "folder": "Meshes", "file": "source/meshes/SM_Crate.glb",
  "slots": [{"name": "Wood", "material": "/Game/Materials/FurnitureWood2.FurnitureWood2"}],
  "collision": {
    "trace": 0,
    "boxes": [{"center": [0, 0, 0], "size": [40, 30, 30], "rotation": [0, 0, 0]}],
    "hulls": [], "spheres": [], "capsules": []
  }
}
```

`trace` 3 means "use the visible mesh as collision": fine for big static things like a car body,
too heavy for something you pick up. Items want a few boxes or convex hulls (lists of points).

**blueprints**: a class with a parent from the game. You change the components the parent
already has (`inherited`), add your own (`components`), and set class defaults (`defaults`).

```json
{
  "name": "MyCrate", "folder": "Items", "parent": "/Game/Items/ItemParent",
  "inherited": {"RootMesh": {"StaticMesh": "/Game/Mods/MyModAssets/Meshes/SM_Crate.SM_Crate"}},
  "components": [],
  "defaults": {"ItemName": "Wooden crate", "DefaultPrice": 2500}
}
```

Parents the kit knows (with the exact component names and ids the game uses):

| Parent | Use it for | Components |
|--------|-----------|------------|
| `/Game/Items/ItemParent` | anything you pick up | RootMesh, PriceTag, PriceText |
| `/Game/Items/BookParent` | a book that identifies items (`CheckableItems`) | as ItemParent |
| `/Game/StaticInteractable` | big things you press E on | RootMesh |
| `/Game/StaticInteractables/Vehicles/PlayerCars/PlayerCarParent` | a drivable player car | RootMesh, StaticMesh (cargo volume), SpawnOrigin |

Prices are in cents. Numbers stay numbers, booleans stay booleans, object references are full
paths. When in doubt, look at how a finished mod does it: `VehicleLarpstoration/ue/manifest.json`
has 37 blueprints covering every case above.

## Save ids

Osta saves items as numbers. Your Lua tells the game which number is which class:

```lua
local Assets = dofile(MODDIR .. "osta/assets.lua")
local A = Assets.new({name = "MyMod", items = {[991001] = "/Game/Mods/MyModAssets/Items/MyCrate.MyCrate_C"}})
```

Pick a range nobody uses, then never change a number after release. Taken so far:

| Range | Mod |
|-------|-----|
| 990001 | LARP-Together |
| 990011 to 990113 | Vehicle Larpstoration |
| 990201 to 990203 | LARP Radio |

Pak chunks work the same way: 100, 101, 102 are taken. `new` picks free ones for you.

## Adding a new vehicle

1. Model it in Blender at 1 unit = 1 meter, origin on the ground under the middle of the car. The easy way to get the axes right: import `SM_ZIS5.glb` from Vehicle Larpstoration and line your model up with it. Name the materials after what they are (`Body`, `Glass`, `Rubber`).
2. Export `.glb` into `ue/source/meshes/`, plus a simple box for the cargo volume.
3. Add the mesh to the manifest with `"trace": 3`, and a blueprint with parent `PlayerCarParent`:
   set `RootMesh.StaticMesh`, `StaticMesh.StaticMesh` (the cargo box) and `SpawnOrigin.RelativeLocation` (where the player gets out).
4. Give it a vehicle save id in your Lua (`vehicles = {[id] = path}` in `Assets.new`).
5. `build`, `install`, and make it your car from Lua (`GameInstance.CurrentCar = id`).

## How it works under the hood

- `ue/Osta` is an empty Unreal project. `sdk_stubs.py` fills it with hollow copies of the game
  classes your mod builds on, at the same paths and with the same component ids, so inherited
  component overrides land on the real components in game. Stubs are never cooked.
- `sdk_build_mod.py` imports the glb files through Interchange, applies the manifest and tags the
  folder with a chunk label. The cook writes `pakchunk<N>`, renamed to `<Mod>Assets.pak`.
- `ue/LarpTools` is a tiny editor plugin for the few things Python cannot do: component ids,
  inherited component templates, exact collision shapes.
- `tools/Extract` reads cooked paks with CUE4Parse. `recover` uses it to turn a pak back into a manifest.
