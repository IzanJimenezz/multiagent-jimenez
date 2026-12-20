# Fase 6: cuota real, frenos y cache. Una sola llamada barata a Claude (Haiku).
# Resultado: scripts\resultado_fase6.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
$repo = Split-Path $PSScriptRoot -Parent
$out = Join-Path $PSScriptRoot "resultado_fase6.txt"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:ANTHROPIC_API_KEY = $null
$env:PYTHONPATH = Join-Path $repo "backend"
$env:PYTHONIOENCODING = "utf-8"
$demo = Join-Path $env:TEMP "cmm-demo6"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
$pregunta = "Explica en 3 frases que es una cookie en PHP"

& {
  "== 0/4 Pruebas automaticas (0 tokens) =="
  Push-Location $repo; python -m unittest discover -s tests 2>&1 | Select-Object -Last 3; Pop-Location
  python -m cmm init $demo | Out-Null
  "== 1/4 Cuota antes (0 tokens) =="
  python -m cmm cuota
  "== 2/4 Pregunta real al tutor (1 llamada con Haiku) =="
  python -m cmm run $demo $pregunta
  "== 3/4 Cuota despues (leida de Claude Code) =="
  python -m cmm cuota
  "== 4/4 Misma pregunta otra vez (debe salir de cache, 0 tokens) =="
  python -m cmm run $demo $pregunta
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
