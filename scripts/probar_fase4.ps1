# Fase 4: prueba real del modo directo y del modo coordinado en un proyecto de demostracion.
# Resultado: scripts\resultado_fase4.txt y scripts\resultado_fase4_runs.jsonl (no se suben a GitHub).
$ErrorActionPreference = "Continue"
$repo = Split-Path $PSScriptRoot -Parent
$out = Join-Path $PSScriptRoot "resultado_fase4.txt"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:ANTHROPIC_API_KEY = $null
$env:PYTHONPATH = Join-Path $repo "backend"
$env:PYTHONIOENCODING = "utf-8"
$demo = Join-Path $env:TEMP "cmm-demo"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }

& {
  "== 0/3 Pruebas automaticas del codigo (0 tokens) =="
  Push-Location $repo; python -m unittest discover -s tests 2>&1 | Select-Object -Last 3; Pop-Location
  "== 1/3 Preparar proyecto de demostracion =="
  python -m cmm init $demo --test "python -m unittest discover -s tests -q"
  "== 2/3 Modo directo (tutor, sin cambios de codigo) =="
  python -m cmm run $demo --agente tutor "Modo aprendizaje. Explica en 3 frases que hace session_start() en PHP. No crees archivos."
  "== 3/3 Modo coordinado (tarea de 3 pasos) =="
  python -m cmm run $demo --coordinado "Crea calc.py con suma(a, b) y division(a, b); division entre cero debe lanzar ValueError. Escribe pruebas unittest en tests/test_calc.py. Despues revisa el codigo."
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8

$log = Join-Path $demo ".claude\logs\runs.jsonl"
if (Test-Path $log) { Copy-Item $log (Join-Path $PSScriptRoot "resultado_fase4_runs.jsonl") -Force }
Write-Host "`nTERMINADO. Resultado guardado en $out"
