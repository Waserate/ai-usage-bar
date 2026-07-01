$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$scriptPath = Join-Path $projectRoot "codex_usage_bar.pyw"
$shortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "AI Usage Bar.lnk"
$pythonwCandidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\pythonw.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Python\Python310\pythonw.exe")
)

$pythonw = $pythonwCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $pythonw) {
    $command = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if ($command) {
        $pythonw = $command.Source
    }
}

if (-not $pythonw) {
    throw "pythonw.exe was not found. Install Python 3.10+ first."
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = "`"$scriptPath`""
$shortcut.WorkingDirectory = $projectRoot
$shortcut.IconLocation = "$pythonw,0"
$shortcut.Description = "Launch AI Usage Bar overlay"
$shortcut.Save()

Write-Host "Created shortcut: $shortcutPath"
