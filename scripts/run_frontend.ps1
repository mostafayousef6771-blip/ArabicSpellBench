$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

Write-Host "Starting ArabicSpellBench Vite frontend on http://localhost:3000..."
& npm run dev
