# Arranca Claude Multiagent Manager en http://127.0.0.1:8000 (solo en este ordenador).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$front = Join-Path $repo "frontend"
if (-not (Test-Path (Join-Path $front "dist\index.html"))) {
  Write-Host "La interfaz aun no esta compilada. Hace falta instalar React, Vite y Tailwind (gratuitos) en frontend\node_modules."
  $r = Read-Host "Instalarlos y compilarla ahora? (S/N)"
  if ($r -eq "S" -or $r -eq "s") {
    Push-Location $front; npm install --no-audit --no-fund; npm run build; Pop-Location
  } else { Write-Host "Sin interfaz: la API funcionara igualmente." }
}
Push-Location (Join-Path $repo "backend")
& $py -m app --port 8000
Pop-Location
