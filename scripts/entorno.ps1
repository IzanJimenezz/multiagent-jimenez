# Prepara el entorno de Python del backend (backend\.venv). Se usa desde iniciar.ps1 y las pruebas.
# Pide permiso antes de instalar nada.
$repo = Split-Path $PSScriptRoot -Parent
$venv = Join-Path $repo "backend\.venv"
$py = Join-Path $venv "Scripts\python.exe"
$req = Join-Path $repo "backend\requirements.txt"
if (-not (Test-Path $py)) {
  Write-Host "El backend necesita FastAPI, Uvicorn y websockets (gratuitos) en un entorno aislado: backend\.venv"
  $r = Read-Host "Instalarlos ahora? (S/N)"
  if ($r -ne "S" -and $r -ne "s") { Write-Host "Cancelado: no se ha instalado nada."; exit 1 }
  python -m venv $venv
  & $py -m pip install --disable-pip-version-check -q -r $req
  if ($LASTEXITCODE -ne 0) { Write-Host "ERROR instalando dependencias."; exit 1 }
  Set-Content (Join-Path $venv ".requirements.sha256") (Get-FileHash $req -Algorithm SHA256).Hash
}
# Si cambian las dependencias (requirements.txt), se actualiza el entorno, pidiendo permiso
$marker = Join-Path $venv ".requirements.sha256"
$hash = (Get-FileHash $req -Algorithm SHA256).Hash
$prev = if (Test-Path $marker) { (Get-Content $marker -Raw).Trim() } else { "" }
if ($hash -ne $prev) {
  Write-Host "Hay dependencias nuevas del backend:"; Get-Content $req | ForEach-Object { Write-Host "  $_" }
  $r = Read-Host "Instalarlas/actualizarlas en backend\.venv? (S/N)"
  if ($r -eq "S" -or $r -eq "s") {
    & $py -m pip install --disable-pip-version-check -q -r $req
    if ($LASTEXITCODE -eq 0) { Set-Content $marker $hash } else { Write-Host "ERROR instalando dependencias." }
  }
}
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:ANTHROPIC_API_KEY = $null
$env:PYTHONPATH = Join-Path $repo "backend"
$env:PYTHONIOENCODING = "utf-8"
