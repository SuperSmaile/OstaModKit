# {{NAME}}

A mod for Osta, made with Osta Mod Kit.

## Layout

```
mod/{{NAME}}/          Lua, copied as-is into ue4ss\Mods\{{NAME}}
  Scripts/main.lua     entry point
  osta/                kit helpers (assets, world); update them by copying from the kit
ue/
  manifest.json        every asset in the pak: meshes, materials, blueprints, their defaults
  source/meshes/       .glb files the meshes are imported from
  source/textures/     .png files, if any
build/LogicMods/       the cooked pak, made by the kit (do not edit)
```

## Build and try it

```powershell
..\OstaModKit\sdk.ps1 build .
..\OstaModKit\sdk.ps1 install .
```

Then start the game and visit the stores in Estonia: the crate is on a shelf.

## Numbers that must never change

| What | Value | Where |
|------|-------|-------|
| Pak chunk | {{CHUNK}} | `ue/manifest.json` |
| Save id of {{ITEM}} | {{ID}} | `mod/{{NAME}}/Scripts/main.lua` |

Players' saves store items by these ids. Add new ids for new items; never reuse or renumber old ones.
