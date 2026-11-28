# Builds dist\DK61 Lighting\DK61 Lighting.exe
# First time: python -m venv .venv ; .\.venv\Scripts\python -m pip install -r requirements.txt
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Project environment not found. See the comment at the top of this file.' }

& $python -m PyInstaller --noconfirm --clean --windowed --name 'DK61 Lighting' `
    --icon "$PSScriptRoot\assets\dk61.ico" `
    --version-file "$PSScriptRoot\packaging\version_info.txt" `
    --add-data "$PSScriptRoot\dk61\ui;dk61\ui" `
    --specpath "$PSScriptRoot\build" `
    run_app.py
if ($LASTEXITCODE -ne 0) { throw "Build failed (exit code $LASTEXITCODE)." }
Write-Host 'Built: dist\DK61 Lighting\DK61 Lighting.exe'
