# Shared bits for the sdk.ps1 commands: where things live and a couple of helpers.
$Kit = Split-Path $PSScriptRoot -Parent
$Project = "$Kit\ue\Osta\Osta.uproject"
$Work = "$Kit\work"
$ConfigFile = "$Kit\sdk.config.json"

function Get-SdkConfig {
    if (-not (Test-Path $ConfigFile)) { throw "No sdk.config.json yet. Run: .\sdk.ps1 setup" }
    Get-Content $ConfigFile -Raw | ConvertFrom-Json
}

function Write-Step($text) { Write-Host "`n== $text" -ForegroundColor Cyan }

# Runs a Python script inside a headless editor. Extra environment variables go in $Env.
# Lines tagged SDK_ (and errors) are echoed; the full log stays in work\logs.
function Invoke-EditorPython([string]$Script, [hashtable]$Env = @{}) {
    $cfg = Get-SdkConfig
    New-Item -ItemType Directory -Force "$Work\logs" | Out-Null
    $log = "$Work\logs\" + [IO.Path]::GetFileNameWithoutExtension($Script) + ".log"
    foreach ($k in $Env.Keys) { Set-Item "env:$k" $Env[$k] }
    $exe = Join-Path $cfg.engine "Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
    & $exe $Project -run=pythonscript "-script=$Script" -unattended -nopause -nosplash -nullrhi -stdout -FullStdOutLogOutput *> $log
    $code = $LASTEXITCODE
    Clear-EditorNoise
    Select-String -Path $log -Pattern "LogPython: .*SDK_|LogPython: Error|Traceback|^\s+File " -CaseSensitive |
        ForEach-Object { $_.Line -replace "^.*?LogPython: (Warning: |Error: )?", "  " } | Select-Object -First 200 | Write-Host
    if (Select-String -Path $log -Pattern "Traceback" -CaseSensitive -Quiet) { throw "Python failed, see $log" }
    return $code
}

# The editor writes an AndroidFileServer section with a fresh random token into DefaultEngine.ini on
# every start. Disabling the plugin would turn the project into a C++ one, so we just sweep it out.
function Clear-EditorNoise {
    $ini = Join-Path (Split-Path $Project -Parent) "Config\DefaultEngine.ini"
    $text = Get-Content $ini -Raw
    $clean = [regex]::Replace($text, '(?ms)\r?\n?\[/Script/AndroidFileServerEditor\.[^\]]*\].*?(?=^\[|\z)', '')
    if ($clean -ne $text) { [IO.File]::WriteAllText($ini, $clean.TrimEnd() + "`r`n") }
}

function Get-ModManifest([string]$ModDir) {
    $m = Join-Path (Resolve-Path $ModDir) "ue\manifest.json"
    if (-not (Test-Path $m)) { throw "No ue\manifest.json in $ModDir" }
    return $m
}
