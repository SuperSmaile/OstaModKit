# First run: find the engine and the game, remember them, build the LarpTools editor plugin.
. "$PSScriptRoot\common.ps1"

Write-Step "Looking for Unreal Engine 5.5"
$candidates = @("C:\Program Files\Epic Games\UE_5.5") + (Get-PSDrive -PSProvider FileSystem | ForEach-Object {
    "$($_.Root)Program Files\Epic Games\UE_5.5", "$($_.Root)games\UE_5.5", "$($_.Root)UE_5.5", "$($_.Root)Epic Games\UE_5.5" })
$engine = $candidates | Where-Object { Test-Path "$_\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" } | Select-Object -First 1
if (-not $engine) { throw "Unreal Engine 5.5 not found. Install it from the Epic launcher, or put its path into sdk.config.json by hand." }
Write-Host "  $engine"

Write-Step "Looking for Osta"
$steam = (Get-ItemProperty "HKLM:\SOFTWARE\WOW6432Node\Valve\Steam" -ErrorAction SilentlyContinue).InstallPath
$libs = @()
if ($steam) {
    $libs += $steam
    $vdf = "$steam\steamapps\libraryfolders.vdf"
    if (Test-Path $vdf) { $libs += [regex]::Matches((Get-Content $vdf -Raw), '"path"\s+"([^"]+)"') | ForEach-Object { $_.Groups[1].Value -replace '\\\\', '\' } }
}
$game = $libs | ForEach-Object { "$_\steamapps\common\Osta" } | Where-Object { Test-Path "$_\Osta\Binaries\Win64\Osta-Win64-Shipping.exe" } | Select-Object -First 1
if (-not $game) { Write-Warning "Osta not found in Steam libraries. 'install' will not work until you set 'game' in sdk.config.json." }
else { Write-Host "  $game" }

[ordered]@{ engine = $engine; game = $game } | ConvertTo-Json | Set-Content $ConfigFile -Encoding utf8
Write-Host "  saved sdk.config.json"

Write-Step "Building the LarpTools editor plugin (needs Visual Studio 2022 C++ build tools)"
$host_ = "$Work\LarpToolsHost"
New-Item -ItemType Directory -Force "$host_\Plugins" | Out-Null
if (Test-Path "$host_\Plugins\LarpTools") { Remove-Item -Recurse -Force "$host_\Plugins\LarpTools" }
Copy-Item -Recurse "$Kit\ue\LarpTools" "$host_\Plugins\LarpTools"
'{ "FileVersion": 3, "Plugins": [ { "Name": "LarpTools", "Enabled": true } ] }' | Set-Content "$host_\HostProject.uproject" -Encoding utf8
$dotnet = Get-ChildItem "$engine\Engine\Binaries\ThirdParty\DotNet\*\win-x64\dotnet.exe" | Select-Object -First 1
$ubt = "$engine\Engine\Binaries\DotNET\UnrealBuildTool\UnrealBuildTool.dll"
$log = "$Work\logs\plugin.log"
New-Item -ItemType Directory -Force "$Work\logs" | Out-Null
& $dotnet.FullName $ubt UnrealEditor Win64 Development "-Project=$host_\HostProject.uproject" "-plugin=$host_\Plugins\LarpTools\LarpTools.uplugin" -NoUBA -noubtmakefiles -nohotreload *> $log
if ($LASTEXITCODE -ne 0) {
    Select-String -Path $log -Pattern "error" | Select-Object -First 15 | ForEach-Object { Write-Host $_.Line -ForegroundColor Red }
    throw "Plugin build failed, see $log"
}
$dst = "$Kit\ue\Osta\Plugins\LarpTools"
if (Test-Path $dst) { Remove-Item -Recurse -Force $dst }
New-Item -ItemType Directory -Force $dst | Out-Null
Copy-Item "$Kit\ue\LarpTools\LarpTools.uplugin" $dst
Copy-Item -Recurse "$host_\Plugins\LarpTools\Binaries" $dst
Write-Host "  plugin ready in ue\Osta\Plugins\LarpTools" -ForegroundColor Green
