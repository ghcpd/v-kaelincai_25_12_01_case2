# Setup script for Claude-Sonnet-4.5 project
# Run this to install dependencies and prepare the environment

Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Slugification Service v2 - Setup"
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host ""

# Check Python version
Write-Host "Checking Python version..."
$pythonVersion = python --version 2>&1
Write-Host "  $pythonVersion"
Write-Host ""

# Create virtual environment if it doesn't exist
if (-not (Test-Path "venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv venv
    Write-Host "  Virtual environment created"
} else {
    Write-Host "Virtual environment already exists"
}
Write-Host ""

# Activate virtual environment
Write-Host "Activating virtual environment..."
& ".\venv\Scripts\Activate.ps1"
Write-Host "  Virtual environment activated"
Write-Host ""

# Upgrade pip
Write-Host "Upgrading pip..."
python -m pip install --upgrade pip --quiet
Write-Host "  pip upgraded"
Write-Host ""

# Install dependencies
Write-Host "Installing dependencies..."
pip install -r requirements.txt --quiet
Write-Host "  Dependencies installed"
Write-Host ""

# Create necessary directories
Write-Host "Creating directory structure..."
$directories = @("logs", "results", "mocks")
foreach ($dir in $directories) {
    if (-not (Test-Path $dir)) {
        New-Item -ItemType Directory -Path $dir | Out-Null
        Write-Host "  Created: $dir/"
    } else {
        Write-Host "  Exists: $dir/"
    }
}
Write-Host ""

# Setup complete
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Setup complete!"
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Run tests: .\run_tests.ps1"
Write-Host "  2. Start API: python src\api_service.py"
Write-Host "  3. Run comparison: python tests\test_comparison.py"
Write-Host ""
