$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$hostAddr = if ($env:BACKEND_HOST) { $env:BACKEND_HOST } else { "127.0.0.1" }
$portNum = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8000" }
$venvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$pythonExe = if (Test-Path $venvPython) { $venvPython } else { "python" }

Write-Host "Starting ArabicSpellBench FastAPI server on http://${hostAddr}:${portNum}..."
& $pythonExe -m uvicorn backend.app.main:app --reload --host $hostAddr --port $portNum
