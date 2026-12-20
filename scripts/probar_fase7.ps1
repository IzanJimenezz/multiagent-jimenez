# Fase 7: arranca la API, la usa como lo hara la interfaz y la para. 1 llamada barata (Haiku).
# Resultado: scripts\resultado_fase7.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_fase7.txt"
$demo = Join-Path $env:TEMP "cmm-demo7"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
New-Item -ItemType Directory $demo | Out-Null

& {
  "== 0/5 Pruebas automaticas, incluida la API (0 tokens) =="
  Push-Location $repo; & $py -m pip install --disable-pip-version-check -q httpx | Out-Null
  & $py -m unittest discover -s tests 2>&1 | Select-Object -Last 3; Pop-Location
  "== 1/5 Arrancar la API en 127.0.0.1:8765 =="
  $srv = Start-Process -FilePath $py -ArgumentList "-m","app","--port","8765","--no-abrir" -WorkingDirectory (Join-Path $repo "backend") -PassThru -WindowStyle Hidden
  Start-Sleep -Seconds 4
  $token = (Get-Content (Join-Path $env:USERPROFILE ".cmm\token")).Trim()
  $h = @{ Authorization = "Bearer $token" }
  $base = "http://127.0.0.1:8765"
  try {
    "== 2/5 Sin token debe rechazar (401) =="
    try { Invoke-RestMethod "$base/api/health" | Out-Null; "ERROR: acepto sin token" } catch { "OK: " + $_.Exception.Response.StatusCode.value__ }
    "== 3/5 Estado de Claude Code y cuota =="
    Invoke-RestMethod "$base/api/health" -Headers $h | ConvertTo-Json -Depth 5
    "== 4/5 Registrar proyecto y lanzar una pregunta (1 llamada Haiku) =="
    $p = Invoke-RestMethod "$base/api/projects" -Method Post -Headers $h -ContentType "application/json; charset=utf-8" -Body (@{ path = $demo; name = "demo7" } | ConvertTo-Json)
    "Proyecto: $($p.id) $($p.name)"
    $body = [Text.Encoding]::UTF8.GetBytes((@{ task = "Explica en 2 frases que es PDO en PHP" } | ConvertTo-Json))
    $t = Invoke-RestMethod "$base/api/projects/$($p.id)/tasks" -Method Post -Headers $h -ContentType "application/json; charset=utf-8" -Body $body
    for ($i = 0; $i -lt 60; $i++) { Start-Sleep -Seconds 1; $t = Invoke-RestMethod "$base/api/tasks/$($t.id)" -Headers $h; if ($t.status -notin @("en_cola","ejecutando")) { break } }
    "Estado: $($t.status) | modo: $($t.mode)"
    "Resumen: $($t.result.contract.summary)"
    "Eventos: " + (($t.events | ForEach-Object { "$($_.agent):$($_.kind)" }) -join ", ")
    "== 5/5 Consumo registrado =="
    Invoke-RestMethod "$base/api/usage" -Headers $h | ConvertTo-Json -Depth 5
  } finally {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    "API detenida."
  }
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
