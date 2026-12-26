# Build the Windows onedir app and the Inno Setup installer.
# Output stays in dist/windows and is not committed.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    throw "Repository-local .venv is missing. Create it before packaging."
}

$Version = & $Python (Join-Path $PSScriptRoot "read_version.py")
if (-not $Version) {
    throw "Could not read the KARA version."
}

& $Python -c "import PyInstaller" | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is not installed in .venv. Install the packaging extra first."
}

& $Python (Join-Path $PSScriptRoot "make_icon.py")
if ($LASTEXITCODE -ne 0) {
    throw "Could not create packaging/kara.ico."
}

$DistRoot = Join-Path $Root "dist\windows"
$WorkRoot = Join-Path $Root "build\pyinstaller"
New-Item -ItemType Directory -Force -Path $DistRoot | Out-Null
New-Item -ItemType Directory -Force -Path $WorkRoot | Out-Null

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --distpath $DistRoot `
    --workpath $WorkRoot `
    (Join-Path $PSScriptRoot "kara.spec")
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed."
}

$AppExe = Join-Path $DistRoot "KARA\KARA.exe"
if (-not (Test-Path $AppExe)) {
    throw "Frozen KARA.exe was not created."
}

$IsccCandidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$Iscc = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    throw "Inno Setup 6 compiler ISCC.exe was not found."
}

& $Iscc "/DMyAppVersion=$Version" (Join-Path $PSScriptRoot "kara.iss")
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup failed."
}

$Installer = Join-Path $DistRoot "KARA-Setup-$Version.exe"
if (-not (Test-Path $Installer)) {
    throw "Installer was not created: $Installer"
}

Write-Host "Built $Installer"
