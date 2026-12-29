# Installs the Pixeljuke helper for this Windows user: pixeljuke:// links then open games in RetroBat.
# Nothing needs an administrator: all of it lives in your own profile and your own part of the registry.
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Server https://pixeljuke.example.lan
#   powershell -ExecutionPolicy Bypass -File install.ps1 -Remove
param(
    [string]$Server,
    [string]$Cache = (Join-Path $env:LOCALAPPDATA "Pixeljuke\games"),
    [string]$RetroBat = "",
    [switch]$Remove
)
$ErrorActionPreference = "Stop"
$home2 = Join-Path $env:LOCALAPPDATA "Pixeljuke"
$key = "HKCU:\Software\Classes\pixeljuke"

if ($Remove) {
    if (Test-Path $key) { Remove-Item $key -Recurse -Force }
    Remove-Item (Join-Path $home2 "pixeljuke-play.ps1"), (Join-Path $home2 "helper.json") -ErrorAction SilentlyContinue
    Write-Host "The Pixeljuke helper is gone. Games in $Cache stay; delete that folder to free the space."
    exit 0
}
if ($Server -notmatch '^https?://[A-Za-z0-9.-]+(:\d{1,5})?$') { throw "Give the address of your Pixeljuke, like -Server https://pixeljuke.example.lan (no slash at the end)." }

New-Item -ItemType Directory -Force -Path $home2, $Cache | Out-Null
Copy-Item (Join-Path $PSScriptRoot "pixeljuke-play.ps1") (Join-Path $home2 "pixeljuke-play.ps1") -Force
@{ server = $Server; cache = $Cache; retrobat = $RetroBat } | ConvertTo-Json | Set-Content (Join-Path $home2 "helper.json") -Encoding UTF8

$script = Join-Path $home2 "pixeljuke-play.ps1"
New-Item -Path $key -Force | Out-Null
Set-ItemProperty -Path $key -Name "(default)" -Value "URL:Pixeljuke"
Set-ItemProperty -Path $key -Name "URL Protocol" -Value ""
New-Item -Path "$key\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path "$key\shell\open\command" -Name "(default)" -Value "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$script`" `"%1`""
Write-Host "Done. Press 'Play on this PC' in Pixeljuke ($Server). Games are kept in $Cache."
