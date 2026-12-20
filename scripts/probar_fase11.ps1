# Fase 11: terminal y ejecución en Windows, por la API como la interfaz. 0 tokens: no llama a Claude.
# Resultado: scripts\resultado_fase11.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_fase11.txt"
$demo = Join-Path $env:TEMP "cmm-demo11"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
New-Item -ItemType Directory $demo | Out-Null
Set-Content (Join-Path $demo "hola.py") "n = input('Nombre: ')`nprint('Hola,', n)`nprint(10 / 0)" -Encoding UTF8
Set-Content (Join-Path $demo "lento.py") "import time`ntime.sleep(60)" -Encoding UTF8
Set-Content (Join-Path $demo "index.html") "<h1>Hola</h1>" -Encoding UTF8
Set-Content (Join-Path $demo "requirements.txt") "" -Encoding UTF8

function Send($method, $url, $obj) {
  $body = [Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 6))
  try { Invoke-RestMethod $url -Method $method -Headers $h -ContentType "application/json; charset=utf-8" -Body $body }
  catch { $code = $_.Exception.Response.StatusCode.value__; $d = $_.ErrorDetails.Message | ConvertFrom-Json; $d | Add-Member code $code -Force; $d }
}
function Run($cmd, $extra = @{}) { $b = @{ command = $cmd } + $extra; Send Post "$base/api/projects/$script:pid11/terminal" $b }
function WaitRun($id, $secs = 60) {
  for ($i = 0; $i -lt $secs * 4; $i++) { $r = Invoke-RestMethod "$base/api/terminal/$id" -Headers $h; if ($r.status -ne "ejecutando") { return $r }; Start-Sleep -Milliseconds 250 }
  return $r
}

& {
  "== 0/8 Pruebas automaticas (0 tokens) =="
  Push-Location $repo
  & $py -m unittest tests.test_terminal 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match "^(FAIL|ERROR):|^Ran |^OK|^FAILED" }
  Pop-Location
  $srv = Start-Process -FilePath $py -ArgumentList "-m","app","--port","8765","--no-abrir" -WorkingDirectory (Join-Path $repo "backend") -PassThru -WindowStyle Hidden
  Start-Sleep -Seconds 4
  $token = (Get-Content (Join-Path $env:USERPROFILE ".cmm\token")).Trim()
  $script:h = @{ Authorization = "Bearer $token" }
  $script:base = "http://127.0.0.1:8765"
  try {
    $full = (Resolve-Path $demo).Path
    $todos = Invoke-RestMethod "$base/api/projects" -Headers $h
    foreach ($x in $todos) { if ($x.path -eq $full) { Invoke-RestMethod "$base/api/projects/$($x.id)" -Method Delete -Headers $h | Out-Null } }
    $p = Send Post "$base/api/projects" @{ path = $demo; name = "demo11" }
    $script:pid11 = $p.id
    $t = Invoke-RestMethod "$base/api/projects/$pid11/terminal" -Headers $h
    "Objetivos detectados: " + (($t.targets.run | ForEach-Object { $_.command }) -join " | ")
    "Dependencias: " + (($t.targets.deps | ForEach-Object { $_.command }) -join " | ")

    "== 1/8 Programa con entrada por teclado y error =="
    $r = WaitRun (Run "python hola.py" @{ stdin = "Ana" }).id
    "Estado: $($r.status) | codigo: $($r.exit_code)"
    ($r.output -split "`n" | Select-Object -First 2) -join " / "
    "Error en: " + (($r.errors | ForEach-Object { "$($_.file):$($_.line) $($_.message)" }) -join "; ")

    "== 2/8 Bloqueados y sin shell =="
    "powershell: " + (Run "powershell -c Get-ChildItem").detail
    "encadenar: " + (Run "python hola.py && del hola.py").detail
    "fuera: " + (Run "python hola.py" @{ cwd = ".." }).detail

    "== 3/8 Permiso por comando (python -c) =="
    $a = Run "python -c `"print('con permiso')`""
    "Sin permiso: $($a.code) | motivos: $($a.reasons -join '; ')"
    $b = Run "python -c `"print('con permiso')`"" @{ confirm = $a.token }
    $r = WaitRun $b.id
    "Con permiso: $($r.status) | salida: $($r.output.Trim()) | confirmado: $($r.confirmed)"
    "Repetir el mismo permiso: " + (Run "python -c `"print('con permiso')`"" @{ confirm = $a.token }).code

    "== 4/8 Entorno limpio (sin claves) =="
    $r = WaitRun (Run "python -c `"print(sorted(k for k in __import__('os').environ if 'KEY' in k or 'TOKEN' in k))`"" @{ confirm = (Run "python -c `"print(sorted(k for k in __import__('os').environ if 'KEY' in k or 'TOKEN' in k))`"").token }).id
    "Variables con KEY o TOKEN dentro del proceso: $($r.output.Trim())"

    "== 5/8 Dependencias aisladas en .venv =="
    "pip sin .venv: " + (Run "pip install requests" @{ confirm = (Run "pip install requests").token }).detail
    $r = WaitRun (Run "python -m venv .venv" @{ timeout = 300 }).id 300
    "Crear .venv: $($r.status) | notas: $($r.notes -join '; ')"
    $r = WaitRun (Run "python -c `"print(__import__('sys').prefix)`"" @{ confirm = (Run "python -c `"print(__import__('sys').prefix)`"").token }).id
    "python ahora usa: $($r.output.Trim())"
    ".gitignore: " + ((Get-Content (Join-Path $demo ".gitignore")) -join ", ")

    "== 6/8 Tiempo maximo (5 s) =="
    $r = WaitRun (Run "python lento.py" @{ timeout = 5 }).id 30
    "Estado: $($r.status)"

    "== 7/8 Servidor en segundo plano, solo en 127.0.0.1 =="
    "0.0.0.0 pide permiso: " + (Run "python -m http.server 8766 --bind 0.0.0.0" @{ background = $true }).code
    $s = Run "python -m http.server 8766 --bind 127.0.0.1" @{ background = $true }
    $url = $null
    for ($i = 0; $i -lt 40 -and -not $url; $i++) { Start-Sleep -Milliseconds 250; $url = (Invoke-RestMethod "$base/api/terminal/$($s.id)" -Headers $h).url }
    "URL detectada: $url"
    try { $web = Invoke-WebRequest "http://127.0.0.1:8766/index.html" -UseBasicParsing -TimeoutSec 5; "Responde: $($web.StatusCode) $($web.Content.Trim())" } catch { "No responde: $_" }
    Invoke-RestMethod "$base/api/terminal/$($s.id)/stop" -Method Post -Headers $h | Out-Null
    $r = WaitRun $s.id 20
    "Parado: $($r.status)"
    Start-Sleep -Seconds 1
    try { Invoke-WebRequest "http://127.0.0.1:8766/" -UseBasicParsing -TimeoutSec 3 | Out-Null; "ERROR: sigue respondiendo" } catch { "Ya no responde: correcto" }

    "== 8/8 Registro de actividad =="
    $t = Invoke-RestMethod "$base/api/projects/$pid11/terminal" -Headers $h
    "Comandos registrados: $($t.history.Count) | en marcha: $($t.running.Count)"
    $t.history | Select-Object -First 6 | ForEach-Object { "  [$($_.category)] $($_.command) -> $($_.status)" }
  } finally {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    "API detenida."
  }
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
