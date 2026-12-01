# WADForge Windows build script
# Usage: powershell -ExecutionPolicy Bypass -File build_windows.ps1
# Produces build_output\WADForge.exe and release\WADForge-<version>-win64.zip

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Root = $PSScriptRoot

$Version = "2.0.0"

Write-Host "=== WADForge Windows Build $Version ==="
python --version

# Install the runtime + build dependencies only when something is missing.
python -c "import PIL, send2trash, PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    python -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
    python -m pip install -r requirements.txt pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "dependency install failed" }
}

Remove-Item -Recurse -Force build_temp, build_output, release -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force build_output, release | Out-Null

python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name "WADForge" `
    --icon "$Root\assets\wadforge.ico" `
    --version-file "$Root\assets\version_info.txt" `
    --add-data "$Root\assets\wadforge.ico;assets" `
    --add-data "$Root\assets\wadforge.png;assets" `
    --collect-all send2trash `
    --distpath "build_output" `
    --workpath "build_temp" `
    --specpath "build_temp" `
    main.py

if (-not (Test-Path "build_output\WADForge.exe")) {
    throw "Build failed: build_output\WADForge.exe was not produced."
}

Copy-Item README.md, LICENSE, CHANGELOG.md build_output\

Compress-Archive -Path "build_output\*" -DestinationPath "release\WADForge-$Version-win64.zip" -Force

Write-Host ""
Write-Host "=== Done ==="
Write-Host "Exe: build_output\WADForge.exe"
Write-Host "Zip: release\WADForge-$Version-win64.zip"
exit 0
