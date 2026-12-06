<#
.SYNOPSIS
  Creates the virtual environment and installs the project requirements.

.DESCRIPTION
  Run once from the repository folder in a PowerShell terminal:
      powershell -ExecutionPolicy Bypass -File .\setup.ps1
  Requires Python 3.10 or newer on the PATH (the "py" launcher also works).
#>
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# Find Python
$python = $null
foreach ($candidate in @("py", "python")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) { $python = $candidate; break }
}
if (-not $python) { throw "Python was not found. Install Python 3.10 or newer and try again." }

$versionText = & $python --version
Write-Host "Using $versionText"
$ok = & $python -c "import sys; print(int(sys.version_info >= (3, 10)))"
if ($ok -ne "1") { throw "Python 3.10 or newer is required." }

# Create the environment
if (-not (Test-Path ".venv")) {
    Write-Host "Creating .venv ..."
    & $python -m venv .venv
} else {
    Write-Host ".venv already exists."
}

# Install requirements
$venvPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements.txt

Write-Host ""
Write-Host "Setup complete." -ForegroundColor Green
Write-Host "Activate:  .\.venv\Scripts\Activate.ps1"
Write-Host "Test:      python -m pytest -q"
Write-Host "Run:       python -m streamlit run app.py"
