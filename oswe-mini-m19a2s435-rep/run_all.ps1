# Run legacy and v2 tests and produce a comparison report
$root = Split-Path -Path $MyInvocation.MyCommand.Definition -Parent
Set-Location $root

if (-Not (Test-Path results)) { New-Item -ItemType Directory -Path results }

Write-Output "Running legacy project tests..."
Push-Location ..\issue_project
python -m pytest -q --maxfail=1 > "${root}\results\results_pre.txt" 2>&1
Pop-Location

Write-Output "Running v2 project tests..."
python -m pytest -q --maxfail=1 > "${root}\results\results_post.txt" 2>&1

Write-Output "Done. Results in results/"
