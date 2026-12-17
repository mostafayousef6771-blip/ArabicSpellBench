param(
    [ValidateSet("O2", "O3")]
    [string]$OptLevel = "O2",
    [switch]$SkipCppTests
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

Write-Host "[1/4] Ensuring .env exists..."
if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
}

Write-Host "[2/4] Installing frontend Node dependencies..."
& npm install
if ($LASTEXITCODE -ne 0) { throw "npm install failed." }

Write-Host "[3/4] Setting up Python virtual environment (.venv)..."
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    $pythonCmd = Get-Command py -ErrorAction SilentlyContinue
}
if ($null -eq $pythonCmd) {
    throw "Python 3.10+ not found on PATH. Install Python 3.11+ before running setup."
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    & $pythonCmd.Source -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Failed to create Python virtual environment." }
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }

& .\.venv\Scripts\pip.exe install -r backend\requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install -r backend\requirements.txt failed." }

Write-Host "[4/4] Building C++17 engine ($OptLevel)..."
& (Join-Path $PSScriptRoot "build_cpp_engine.ps1") -OptLevel $OptLevel -SkipTests:$SkipCppTests
if ($LASTEXITCODE -ne 0) { throw "C++ engine build failed." }

Write-Host "Windows 11 development setup complete."
