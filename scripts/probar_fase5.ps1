# Fase 5: enrutador + cadena automatica. Misma tarea que la fase 4 para comparar consumo.
# Resultado: scripts\resultado_fase5.txt y scripts\resultado_fase5_runs.jsonl (no se suben a GitHub).
$ErrorActionPreference = "Continue"
$repo = Split-Path $PSScriptRoot -Parent
$out = Join-Path $PSScriptRoot "resultado_fase5.txt"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:ANTHROPIC_API_KEY = $null
$env:PYTHONPATH = Join-Path $repo "backend"
$env:PYTHONIOENCODING = "utf-8"
$demo = Join-Path $env:TEMP "cmm-demo5"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
$tarea = "Crea calc.py con suma(a, b) y division(a, b); division entre cero debe lanzar ValueError. Escribe pruebas unittest en tests/test_calc.py. Despues revisa el codigo."

& {
  "== 0/3 Pruebas automaticas (0 tokens) =="
  Push-Location $repo; python -m unittest discover -s tests 2>&1 | Select-Object -Last 3; Pop-Location
  "== 1/3 Proyecto de demostracion =="
  python -m cmm init $demo --test "python -m unittest discover -s tests -q"
  "== 2/3 Decision del enrutador (0 tokens) =="
  python -m cmm run $demo $tarea --explicar
  "== 3/3 Ejecucion real de la cadena =="
  python -m cmm run $demo $tarea
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8

$log = Join-Path $demo ".claude\logs\runs.jsonl"
if (Test-Path $log) { Copy-Item $log (Join-Path $PSScriptRoot "resultado_fase5_runs.jsonl") -Force }
Write-Host "`nTERMINADO. Resultado guardado en $out"
