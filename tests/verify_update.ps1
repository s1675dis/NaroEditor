# Run in a fresh PowerShell process. Only copies under a unique test folder are updated.
param(
    [string]$OldExe = "dist\NaroEditor.exe",
    [string]$Build = "dist\v1.3.0"
)
$ErrorActionPreference = "Stop"
$dir = Join-Path $PSScriptRoot ("..\tmp\update test " + [guid]::NewGuid().ToString("N"))
$dir = (New-Item -ItemType Directory -Path $dir).FullName
$target = Join-Path $dir "NaroEditor.exe"
$source = Join-Path $dir "download.tmp"
$updater = Join-Path $dir "NaroEditorUpdater.exe"
Copy-Item -LiteralPath $OldExe -Destination $target
Copy-Item -LiteralPath "$Build\NaroEditor.exe" -Destination $source
Copy-Item -LiteralPath "$Build\NaroEditorUpdater.exe" -Destination $updater
$hash = (Get-FileHash -LiteralPath $source).Hash

function Start-TestProcess([string]$file, [string]$arguments, [hashtable]$extra) {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = $file
    $info.Arguments = $arguments
    $info.UseShellExecute = $false
    $info.WorkingDirectory = $dir
    $info.EnvironmentVariables["APPDATA"] = $dir
    $info.EnvironmentVariables["LOCALAPPDATA"] = $dir
    $info.EnvironmentVariables["HTTPS_PROXY"] = "http://127.0.0.1:1"
    foreach ($key in $extra.Keys) { $info.EnvironmentVariables[$key] = $extra[$key] }
    return [System.Diagnostics.Process]::Start($info)
}

function Wait-TestWindow {
    for ($i = 0; $i -lt 300; $i++) {
        $window = Get-Process -Name NaroEditor -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -eq $target -and $_.MainWindowTitle -like "NaroEditor*" } |
            Select-Object -First 1
        if ($window) { return $window }
        Start-Sleep -Milliseconds 100
    }
    throw "Editor window not found in $dir"
}

$runtime = Join-Path $dir "NaroEditor\runtime"
$log = Join-Path $dir "NaroEditor\updater.log"
$old = Start-TestProcess $target "" @{}
$window = Wait-TestWindow
$mei = (Get-ChildItem -LiteralPath $runtime -Directory -Filter "_MEI*" | Select-Object -First 1).FullName
if (-not (Test-Path -LiteralPath "$mei\python314.dll")) { throw "Old DLL missing" }
Write-Output "Old PID $($window.Id), runtime $mei"
# Reconstruct the environment inherited by the C# updater from v1.2.34.
$inherited = @{
    _PYI_ARCHIVE_FILE = $target
    _PYI_APPLICATION_HOME_DIR = $mei
    _PYI_PARENT_PROCESS_LEVEL = "1"
    PYINSTALLER_RESET_ENVIRONMENT = "0"
}
$version = (Get-Item -LiteralPath $source).VersionInfo.ProductVersion
$arguments = '--pid {0} --source "{1}" --target "{2}" --version {3}' -f $window.Id, $source, $target, $version
$worker = Start-TestProcess $updater $arguments $inherited
Start-Sleep -Milliseconds 600
if (-not $window.CloseMainWindow() -or -not $old.WaitForExit(30000)) { throw "Old editor did not exit" }
if (-not $worker.WaitForExit(75000)) {
    Get-Content -LiteralPath $log
    throw "Updater failed or timed out"
}
Get-Content -LiteralPath $log
$window = Wait-TestWindow
try {
    $newMei = (Get-ChildItem -LiteralPath $runtime -Directory -Filter "_MEI*" |
        Where-Object { $_.FullName -ne $mei } | Select-Object -First 1).FullName
    if ((Test-Path -LiteralPath $mei) -or -not (Test-Path -LiteralPath "$newMei\python314.dll")) {
        throw "Expected a fresh Python runtime"
    }
    if (-not (Select-String -Path $log -SimpleMatch "NaroEditor signalled ready.")) { throw "No ready signal" }
    if ((Get-FileHash -LiteralPath $target).Hash -ne $hash) { throw "Unexpected installed bytes" }
    if (Get-ChildItem -LiteralPath $dir -Filter "*.bak") { throw "Backup left after success" }
    Write-Output "New PID $($window.Id), runtime $newMei"
} finally {
    if (-not $window.CloseMainWindow() -or -not $window.WaitForExit(15000)) { throw "New editor did not exit" }
}
Write-Output "PASS"
