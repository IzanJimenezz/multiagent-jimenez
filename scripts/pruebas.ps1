# Ejecuta todas las pruebas automaticas del proyecto. 0 tokens: no llama a Claude.
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_pruebas.txt"
Push-Location $repo
# Las pruebas de la API usan httpx (solo para pruebas). Se pide permiso antes de instalarlo.
& $py -c "import httpx" 2>$null
if ($LASTEXITCODE -ne 0) {
  $r = Read-Host "Las pruebas de la API necesitan httpx (gratuito) en backend\.venv. Instalarlo? (S/N)"
  if ($r -eq "S" -or $r -eq "s") { & $py -m pip install --disable-pip-version-check -q -r (Join-Path $repo "backend\requirements-dev.txt") | Out-Null }
  else { Write-Host "Sin httpx: las pruebas de la API se saltaran." }
}
$salida = & $py -m unittest discover -s tests 2>&1 | ForEach-Object { "$_" }
Pop-Location
$salida | Where-Object { $_ -match "^(FAIL|ERROR):|^Ran |^OK|^FAILED|skipped" } | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
