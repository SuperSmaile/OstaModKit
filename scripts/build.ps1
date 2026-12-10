# manifest -> editor assets -> cooked pak -> <mod folder>\build\LogicMods\<Mod>.pak/.ucas/.utoc
param([Parameter(Mandatory)][string]$ModDir, [switch]$NoCook)
. "$PSScriptRoot\common.ps1"
$cfg = Get-SdkConfig
$manifest = Get-ModManifest $ModDir
$m = Get-Content $manifest -Raw | ConvertFrom-Json
$ModDir = Split-Path (Split-Path $manifest -Parent) -Parent

Write-Step "Stubs for the game classes ($($m.mod))"
Invoke-EditorPython "$Kit\ue\Osta\Scripts\sdk_stubs.py" @{ SDK_MANIFESTS = $manifest } | Out-Null

Write-Step "Building /Game/Mods/$($m.mod) from the manifest"
Invoke-EditorPython "$Kit\ue\Osta\Scripts\sdk_build_mod.py" @{ SDK_MANIFEST = $manifest } | Out-Null
if ($NoCook) { return }

Write-Step "Cooking (this takes a few minutes)"
# The cooked game must not depend on our editor-only plugins, so park them for the cook.
$proj = Split-Path $Project -Parent
$park = "$Work\cook_park"
New-Item -ItemType Directory -Force $park | Out-Null
Copy-Item $Project "$park\Osta.uproject.bak" -Force
if (Test-Path "$proj\Plugins\LarpTools") { Move-Item "$proj\Plugins\LarpTools" "$park\LarpTools" -Force }
try {
    $j = Get-Content $Project -Raw | ConvertFrom-Json
    $j.Plugins = @($j.Plugins | Where-Object { $_.Name -notin "LarpTools", "GeometryScripting" })
    $j | ConvertTo-Json -Depth 5 | Set-Content $Project -Encoding utf8
    $log = "$Work\logs\cook.log"
    $staged = "$proj\Saved\StagedBuilds"
    if (Test-Path $staged) { Remove-Item -Recurse -Force $staged }   # no stale chunks from an older cook
    # -VersionCookedContent matters: the game has no schema for mod classes, so our packages must
    # carry their own property tags (versioned), unlike the game's own unversioned packages.
    & "$($cfg.engine)\Engine\Build\BatchFiles\RunUAT.bat" BuildCookRun "-project=$Project" -noP4 -platform=Win64 -clientconfig=Development `
        -cook -stage -pak -iostore -compressed -VersionCookedContent -nocompileeditor -nocompile -unattended -utf8output *> $log
    $code = $LASTEXITCODE
} finally {
    if (Test-Path "$park\LarpTools") { Move-Item "$park\LarpTools" "$proj\Plugins\LarpTools" -Force }
    Copy-Item "$park\Osta.uproject.bak" $Project -Force
    Clear-EditorNoise
}
if ($code -ne 0) { Get-Content $log -Tail 30 | Write-Host; throw "Cook failed, see $log" }

$staged = "$proj\Saved\StagedBuilds\Windows\Osta\Content\Paks"
$out = Join-Path $ModDir "build\LogicMods"
New-Item -ItemType Directory -Force $out | Out-Null
foreach ($e in "pak", "ucas", "utoc") {
    $src = "$staged\pakchunk$($m.chunk)-Windows.$e"
    if (-not (Test-Path $src)) { throw "Cook did not produce $src. Is the chunk label in /Game/Mods/$($m.mod)?" }
    Copy-Item $src "$out\$($m.mod).$e" -Force
}
Get-ChildItem "$out\$($m.mod).*" | ForEach-Object { "  {0,-28} {1,12:N0} bytes" -f $_.Name, $_.Length } | Write-Host
Write-Host "  done" -ForegroundColor Green
