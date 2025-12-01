# Test runner script for Claude-Sonnet-4.5 project

Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Slugification Service v2 - Test Suite"
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host ""

# Ensure we're in the virtual environment
if (-not $env:VIRTUAL_ENV) {
    Write-Host "Activating virtual environment..."
    & ".\venv\Scripts\Activate.ps1"
}

# Set PYTHONPATH to include src directory
$env:PYTHONPATH = "$PWD\src;$PWD\..\issue_project\src"

# Run pytest with coverage
Write-Host "Running integration tests..."
Write-Host "-" -NoNewline; Write-Host ("-" * 79)
python -m pytest tests/test_integration.py -v --tb=short --color=yes

Write-Host ""
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Running resilience pattern tests..."
Write-Host "-" -NoNewline; Write-Host ("-" * 79)
python -m pytest tests/test_resilience.py -v --tb=short --color=yes

Write-Host ""
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Running comparison tests (v1 vs v2)..."
Write-Host "-" -NoNewline; Write-Host ("-" * 79)
python tests/test_comparison.py

Write-Host ""
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host "Test Suite Complete"
Write-Host "=" -NoNewline; Write-Host ("=" * 79)
Write-Host ""
Write-Host "Results saved in: results/"
Write-Host ""
