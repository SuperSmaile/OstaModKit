<#
  Osta Mod Kit: one entry point for everything.

    .\sdk.ps1 setup                       find Unreal 5.5 and Osta, build the LarpTools editor plugin
    .\sdk.ps1 build   <mod folder>        manifest -> editor assets -> cooked LogicMods pak
    .\sdk.ps1 install <mod folder>        copy the Lua mod and its pak into the game
    .\sdk.ps1 recover <pak> <mod folder>  rebuild ue/manifest.json + sources from a cooked pak
    .\sdk.ps1 new     <ModName> <folder>  start a fresh mod from the template

  A "mod folder" is a repo laid out like templates/NewMod: mod/<Name>/ (Lua) and ue/manifest.json.
#>
param(
    [Parameter(Position = 0)][ValidateSet("setup", "build", "install", "recover", "new", "help")][string]$Command = "help",
    [Parameter(Position = 1)][string]$Arg1,
    [Parameter(Position = 2)][string]$Arg2
)
$ErrorActionPreference = "Stop"
$Kit = $PSScriptRoot
. "$Kit\scripts\common.ps1"

switch ($Command) {
    "setup"   { & "$Kit\scripts\setup.ps1" }
    "build"   { & "$Kit\scripts\build.ps1" -ModDir $Arg1 }
    "install" { & "$Kit\scripts\install.ps1" -ModDir $Arg1 }
    "recover" { & "$Kit\scripts\recover.ps1" -Pak $Arg1 -ModDir $Arg2 }
    "new"     { & "$Kit\scripts\new.ps1" -Name $Arg1 -Dir $Arg2 }
    default   { Get-Help $MyInvocation.MyCommand.Path -Detailed | Out-Null; (Get-Content $PSCommandPath -TotalCount 12) -join "`n" | Write-Host }
}
