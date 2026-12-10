# Lost your editor project? Rebuild the editable source of a mod from its released pak.
#   .\sdk.ps1 recover <path\to\Name.pak> <mod folder>
# Writes <mod folder>\ue\manifest.json plus ue\source\meshes\*.glb and ue\source\textures\*.png.
param([Parameter(Mandatory)][string]$Pak, [Parameter(Mandatory)][string]$ModDir, [int]$Chunk = 0)
. "$PSScriptRoot\common.ps1"
$cfg = Get-SdkConfig
$Pak = (Resolve-Path $Pak).Path
$name = [IO.Path]::GetFileNameWithoutExtension($Pak)
$tmp = "$Work\recover\$name"
if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
New-Item -ItemType Directory -Force "$tmp\paks" | Out-Null
foreach ($e in "pak", "ucas", "utoc") { Copy-Item ([IO.Path]::ChangeExtension($Pak, $e)) "$tmp\paks\" }

$exe = "$Kit\tools\Extract\bin\Release\net10.0\win-x64\Extract.exe"
if (-not (Test-Path $exe)) {
    Write-Step "Building the extractor"
    dotnet build "$Kit\tools\Extract" -c Release | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Extractor build failed. Needs the .NET 10 SDK." }
}
Write-Step "Reading $name"
& $exe (Join-Path $cfg.game "Osta\Content\Paks") "$tmp\paks" "$tmp\out" export | Select-Object -Last 3 | Write-Host
if ($LASTEXITCODE -ne 0) { throw "Extract failed" }

if ($Chunk -eq 0) {
    # keep the chunk the mod already had; otherwise pick a free one above the known ones
    $known = @{ LARPTogetherAssets = 100; ZIS5Assets = 101; LARPRadioAssets = 102 }
    $Chunk = if ($known.ContainsKey($name)) { $known[$name] } else { 200 + ([Math]::Abs($name.GetHashCode()) % 700) }
}
Write-Step "Writing the manifest (chunk $Chunk)"
$py = Join-Path $cfg.engine "Engine\Binaries\ThirdParty\Python3\Win64\python.exe"
& $py -I "$Kit\scripts\make_manifest.py" "$tmp\out" $name $Chunk (Join-Path (Resolve-Path $ModDir) "ue")
if ($LASTEXITCODE -ne 0) { throw "make_manifest failed" }
Write-Host "  done: now run .\sdk.ps1 build $ModDir" -ForegroundColor Green
