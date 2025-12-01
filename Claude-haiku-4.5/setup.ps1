# setup.sh — Initialize Project Environment
# PowerShell version (Windows)
# Purpose: Set up Python environment, install dependencies, verify setup

param(
    [switch]$SkipVenv = $false,
    [switch]$Verbose = $false
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = $ScriptDir

Write-Host "=== Slug Service v2: Setup ===" -ForegroundColor Cyan

# 1. Check Python
Write-Host "`n[1/5] Checking Python installation..." -ForegroundColor Yellow
$Python = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Python not found in PATH" -ForegroundColor Red
    exit 1
}
Write-Host "✓ Python $Python" -ForegroundColor Green

# 2. Create virtual environment (optional)
if (-not $SkipVenv) {
    Write-Host "`n[2/5] Creating virtual environment..." -ForegroundColor Yellow
    $VenvPath = Join-Path $ProjectRoot "venv"
    
    if (Test-Path $VenvPath) {
        Write-Host "✓ Virtual environment already exists at $VenvPath" -ForegroundColor Green
    } else {
        python -m venv $VenvPath
        Write-Host "✓ Virtual environment created at $VenvPath" -ForegroundColor Green
    }
    
    # Activate venv
    $ActivateScript = Join-Path $VenvPath "Scripts" "Activate.ps1"
    & $ActivateScript
    Write-Host "✓ Virtual environment activated" -ForegroundColor Green
} else {
    Write-Host "`n[2/5] Skipping virtual environment creation (--SkipVenv)" -ForegroundColor Yellow
}

# 3. Install dependencies
Write-Host "`n[3/5] Installing dependencies..." -ForegroundColor Yellow
$RequirementsFile = Join-Path $ProjectRoot "requirements.txt"
python -m pip install -r $RequirementsFile --quiet
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Failed to install dependencies" -ForegroundColor Red
    exit 1
}
Write-Host "✓ Dependencies installed" -ForegroundColor Green

# 4. Verify imports
Write-Host "`n[4/5] Verifying package imports..." -ForegroundColor Yellow
python -c "import pytest; print('pytest:', pytest.__version__)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: Failed to import required packages" -ForegroundColor Red
    exit 1
}
Write-Host "✓ All imports verified" -ForegroundColor Green

# 5. Create output directories
Write-Host "`n[5/5] Creating output directories..." -ForegroundColor Yellow
$Dirs = @("logs", "results", "mocks", "data")
foreach ($Dir in $Dirs) {
    $DirPath = Join-Path $ProjectRoot $Dir
    if (-not (Test-Path $DirPath)) {
        New-Item -ItemType Directory -Path $DirPath -Force | Out-Null
    }
}
Write-Host "✓ Output directories ready" -ForegroundColor Green

Write-Host "`n=== Setup Complete ===" -ForegroundColor Cyan
Write-Host "Next: Run 'powershell run_tests.ps1' to execute all tests" -ForegroundColor Cyan
