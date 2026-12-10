# Starts a new mod folder from templates\NewMod.
#   .\sdk.ps1 new <ModName> [folder]
param([Parameter(Mandatory)][string]$Name, [string]$Dir)
. "$PSScriptRoot\common.ps1"
$cfg = Get-SdkConfig
if ($Name -notmatch '^[A-Za-z][A-Za-z0-9]{1,30}$') { throw "Use letters and digits only, starting with a letter (it becomes a class and folder name)." }
if (-not $Dir) { $Dir = Join-Path (Split-Path $Kit -Parent) $Name }

# Chunk ids and save ids must not clash with other mods. Derive them from the name so two
# different mods are very unlikely to collide; change them in the manifest and main.lua if they do.
$h = 0; foreach ($c in $Name.ToCharArray()) { $h = ($h * 31 + [int]$c) % 100000 }
$chunk = 200 + ($h % 700)
$firstId = 991000 + ($h % 89) * 100        # 991000..999800, a block of 100 ids per mod

$py = Join-Path $cfg.engine "Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
& $py -I "$Kit\scripts\new_mod.py" $Name $Dir $chunk $firstId
if ($LASTEXITCODE -ne 0) { throw "Could not create the mod" }
Write-Host ""
Write-Host "  chunk $chunk, save id $firstId (both are yours now, keep them stable)"
Write-Host "  next:  .\sdk.ps1 build `"$Dir`"   then   .\sdk.ps1 install `"$Dir`"" -ForegroundColor Green
