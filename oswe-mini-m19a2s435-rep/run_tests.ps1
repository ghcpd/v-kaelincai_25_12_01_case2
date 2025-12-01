# PowerShell version to run tests
$root = Split-Path -Path $MyInvocation.MyCommand.Definition -Parent
Set-Location $root

if (-Not (Test-Path results)) { New-Item -ItemType Directory -Path results }
if (-Not (Test-Path logs)) { New-Item -ItemType Directory -Path logs }

python -m pytest -q --maxfail=1

$p = python -m pytest --maxfail=1 -q --tb=no --durations=10 2>&1
$p | Out-File -FilePath results\results_post.txt -Encoding utf8

Write-Output "Wrote results_post.txt"
Write-Output "Done. Results in results/"
