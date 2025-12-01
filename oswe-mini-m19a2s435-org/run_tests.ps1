# PowerShell script to run tests on Windows
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
python -m pytest -q --disable-warnings --maxfail=1 --junitxml=results/pytest_results.xml
