# Copies a mod into the game: Lua to ue4ss\Mods\<Name>, the pak trio to Content\Paks\LogicMods.
# Runtime files the mod writes for itself (saves, logs, state) are left alone.
param([Parameter(Mandatory)][string]$ModDir)
. "$PSScriptRoot\common.ps1"
$cfg = Get-SdkConfig
if (-not $cfg.game) { throw "Game folder unknown. Set 'game' in sdk.config.json." }
$ModDir = (Resolve-Path $ModDir).Path
$game = Join-Path $cfg.game "Osta"
$mods = Join-Path $game "Binaries\Win64\ue4ss\Mods"
if (-not (Test-Path $mods)) { throw "UE4SS is not installed in $game (no ue4ss\Mods folder)." }

foreach ($src in Get-ChildItem (Join-Path $ModDir "mod") -Directory) {
    $dst = Join-Path $mods $src.Name
    Write-Step "Lua: $($src.Name)"
    New-Item -ItemType Directory -Force $dst | Out-Null
    # mirror the source, but never delete what the mod created at runtime
    robocopy $src.FullName $dst /E /NJH /NJS /NFL /NDL /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed for $($src.Name)" }
    Write-Host "  -> $dst"
}

$paks = Join-Path $ModDir "build\LogicMods"
if (Test-Path $paks) {
    Write-Step "Paks"
    $dst = Join-Path $game "Content\Paks\LogicMods"
    New-Item -ItemType Directory -Force $dst | Out-Null
    Get-ChildItem $paks -File | ForEach-Object { Copy-Item $_.FullName $dst -Force; Write-Host "  $($_.Name)" }
}
Write-Host "  installed" -ForegroundColor Green
