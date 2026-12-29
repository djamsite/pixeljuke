# Pixeljuke helper: plays a game from Pixeljuke on this computer, with RetroBat.
# The browser opens pixeljuke://play/?server=...&t=...&system=...&file=...
# The game comes once from the Pixeljuke you installed this for, then stays in the cache.
param([string]$Url, [switch]$NoUi)  # -NoUi: for tests, answers in text and opens nothing
$ErrorActionPreference = "Stop"
$home2 = if ($env:PIXELJUKE_HELPER_HOME) { $env:PIXELJUKE_HELPER_HOME } else { Join-Path $env:LOCALAPPDATA "Pixeljuke" }
Add-Type -AssemblyName System.Windows.Forms

function Say([string]$text, [string]$icon = "Information") {
    if ($NoUi) { Write-Output "SAY: $text"; return }
    [void][System.Windows.Forms.MessageBox]::Show($text, "Pixeljuke", "OK", $icon)
}

try {
    $conf = Get-Content (Join-Path $home2 "helper.json") -Raw | ConvertFrom-Json
    $u = [uri]$Url
    if ($u.Scheme -ne "pixeljuke" -or $u.Host -ne "play") { throw "This is not a Pixeljuke link." }
    $q = @{}
    foreach ($pair in $u.Query.TrimStart("?").Split("&")) {
        $kv = $pair.Split("=", 2)
        if ($kv.Count -eq 2) { $q[[uri]::UnescapeDataString($kv[0])] = [uri]::UnescapeDataString($kv[1].Replace("+", " ")) }
    }
    # Only the Pixeljuke this helper was installed for, and only names that are plain
    if ($q["server"] -ne $conf.server) { throw "This link comes from another server ($($q['server'])). The helper only takes games from $($conf.server)." }
    if ($q["t"] -notmatch '^[A-Za-z0-9_-]{20,64}$') { throw "This link is broken." }
    if ($q["system"] -notmatch '^[a-z0-9-]{2,30}$') { throw "This link names no console." }
    $file = $q["file"]
    if (-not $file -or $file.Length -gt 250 -or $file -match '[\\/:*?"<>|]' -or $file -match '^\.' ) { throw "This link names no plain file." }

    $system = $q["system"]
    $dir = Join-Path (Join-Path $conf.cache $system) ""
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $path = Join-Path $dir $file
    if (-not (Test-Path -LiteralPath $path) -or (Get-Item -LiteralPath $path).Length -eq 0) {
        # A plain name while it comes: PowerShell reads [ ] in -OutFile as a pattern
        $part = Join-Path $dir ("download-" + [guid]::NewGuid().ToString("N") + ".part")
        Write-Host "Pixeljuke: getting $file ..."
        $ProgressPreference = "Continue"
        Invoke-WebRequest -Uri "$($conf.server)/media/ticket/$($q['t'])" -OutFile $part -UseBasicParsing
        Move-Item -LiteralPath $part -Destination $path -Force
    }

    # Disc games of many files come as one zip: unpack them, and play the file that holds the rest
    $play = $path
    $discs = @("gamecube", "wii", "ps2", "dreamcast", "naomi", "saturn", "psp", "neogeocd", "3ds", "wiiu", "switch")
    if ($path.ToLower().EndsWith(".zip") -and $discs -contains $system) {
        $out = $path.Substring(0, $path.Length - 4)
        if (-not (Test-Path -LiteralPath $out)) { Expand-Archive -LiteralPath $path -DestinationPath $out -Force }
        $first = Get-ChildItem -LiteralPath $out -Recurse -File | Sort-Object {
            switch -Regex ($_.Extension.ToLower()) { '\.m3u' { 0 } '\.(cue|gdi)' { 1 } '\.(chd|iso|rvz|gcz|wbfs|ciso|cso|cdi)' { 2 } '\.(nsp|xci|3ds|cci|wua|rpx)' { 3 } default { 9 } }
        } | Select-Object -First 1
        if ($first) { $play = $first.FullName }
    }

    $launcher = $null
    foreach ($root in @($conf.retrobat, "C:\RetroBat", "D:\RetroBat", "E:\RetroBat") | Where-Object { $_ }) {
        # Plain .NET here: PowerShell stops at a drive that isn't there
        $l = [IO.Path]::Combine($root, "emulationstation", "emulatorLauncher.exe")
        if ([IO.File]::Exists($l)) { $launcher = $l; break }
    }
    if (-not $launcher) {
        if (-not $NoUi) { Start-Process explorer.exe "/select,`"$play`"" } else { Write-Output "FILE: $play" }
        Say "The game is here now, but RetroBat isn't installed (or not in C:\RetroBat).`n`nInstall RetroBat from retrobat.org, or open the file with your own emulator."
        exit 0
    }
    Start-Process -FilePath $launcher -ArgumentList @("-system", $system, "-rom", "`"$play`"") -WorkingDirectory (Split-Path $launcher)
}
catch {
    Say ("The game could not start.`n`n" + $_.Exception.Message) "Warning"
    exit 1
}
