# Fase 10: una práctica real pequeña en modo desarrollo. 4 llamadas baratas (Haiku) + pruebas (0 tokens):
# tutor analiza, developer resuelve, reviewer revisa y tutor escribe el README.
# Resultado: scripts\resultado_fase10.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_fase10.txt"
$demo = Join-Path $env:TEMP "cmm-demo10"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
New-Item -ItemType Directory $demo | Out-Null

function Send($method, $url, $obj) {
  $body = [Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 6))
  Invoke-RestMethod $url -Method $method -Headers $h -ContentType "application/json; charset=utf-8" -Body $body
}
function WaitTask($id) {
  for ($i = 0; $i -lt 300; $i++) { Start-Sleep -Seconds 1; $t = Invoke-RestMethod "$base/api/tasks/$id" -Headers $h; if ($t.status -notin @("en_cola","ejecutando")) { return $t } }
  return $t
}

$enunciado = @"
Práctica 2. Conversor de temperaturas en Python.
1. Crea la función celsius_a_fahrenheit(c) que devuelva los grados Fahrenheit.
2. Crea la función fahrenheit_a_celsius(f). Si recibe un valor que no es un número, debe lanzar ValueError.
3. Pregunta: ¿por qué es mejor lanzar una excepción que devolver None?
"@

& {
  "== 0/5 Pruebas automaticas (0 tokens) =="
  Push-Location $repo
  & $py -m unittest tests.test_practice 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match "^(FAIL|ERROR):|^Ran |^OK|^FAILED" }
  Pop-Location
  $srv = Start-Process -FilePath $py -ArgumentList "-m","app","--port","8765","--no-abrir" -WorkingDirectory (Join-Path $repo "backend") -PassThru -WindowStyle Hidden
  Start-Sleep -Seconds 4
  $token = (Get-Content (Join-Path $env:USERPROFILE ".cmm\token")).Trim()
  $script:h = @{ Authorization = "Bearer $token" }
  $script:base = "http://127.0.0.1:8765"
  try {
    # Si quedó registrada de una ejecución anterior, se quita de la lista (no borra archivos)
    $full = (Resolve-Path $demo).Path
    $todos = Invoke-RestMethod "$base/api/projects" -Headers $h
    foreach ($x in $todos) { if ($x.path -eq $full) { Invoke-RestMethod "$base/api/projects/$($x.id)" -Method Delete -Headers $h | Out-Null; "Proyecto de prueba anterior quitado de la lista." } }
    $p = Send Post "$base/api/projects" @{ path = $demo; name = "demo10" }
    "== 1/5 Analizar el enunciado (tutor, Haiku) =="
    $r = Send Post "$base/api/projects/$($p.id)/practices" @{ title = "Conversor de temperaturas"; mode = "desarrollo"; text = $enunciado }
    $t = WaitTask $r.task.id
    $pr = Invoke-RestMethod "$base/api/practices/$($r.practice.id)" -Headers $h
    "Estado: $($t.status) | practica: $($pr.status) | carpeta: practicas/$($pr.slug)/"
    "Requisitos:"; $pr.plan.requirements | ForEach-Object { "  - $_" }
    "Conocimientos:"; $pr.plan.knowledge | ForEach-Object { "  - $($_.concept) [$($_.module)]" }
    "Apartados:"; $pr.plan.sections | ForEach-Object { "  $($_.id). $($_.title) [$($_.kind)] -> $($_.agent)" }
    "Comando de pruebas sugerido: $($pr.test_command)"
    "== 2/5 Aprobar el comando de pruebas (al ejecutar este script lo autorizas tu) =="
    if ($pr.test_command) { $pr = Send Patch "$base/api/practices/$($pr.id)" @{ tests_allowed = $true }; "Permitido: $($pr.tests_allowed)" }
    else { "El tutor no propuso comando: la app no ejecutara pruebas." }
    "== 3/5 Resolver la practica completa (developer, reviewer y tutor) =="
    $t = Send Post "$base/api/practices/$($pr.id)/run" @{ action = "completa" }
    $t = WaitTask $t.id
    "Estado: $($t.status) | archivos: $($t.result.files -join ', ')"
    "Agentes: " + (($t.result.agents_used.PSObject.Properties | ForEach-Object { "$($_.Name) x$($_.Value)" }) -join ", ")
    "Contexto por agente: " + (($t.result.runs | ForEach-Object { $a = $_.agent; ($_.usage.PSObject.Properties | ForEach-Object { "$a $($_.Value.context)" }) }) -join ", ")
    "== 4/5 Pruebas ejecutadas por la app (0 tokens) =="
    if ($t.result.tests.Count) { $t.result.tests | ForEach-Object { "ok=$($_.ok)"; ($_.output -split "`n" | Select-Object -Last 4) } }
    else {
      $pr = Invoke-RestMethod "$base/api/practices/$($pr.id)" -Headers $h
      "No se ejecutaron durante la tarea. Comando que propone la app: $($pr.test_command)"
      if ($pr.test_command) {
        $pr = Send Patch "$base/api/practices/$($pr.id)" @{ tests_allowed = $true }
        $t2 = Send Post "$base/api/practices/$($pr.id)/run" @{ action = "probar" }
        $t2 = WaitTask $t2.id
        "Ejecutar pruebas: $($t2.status) | tokens: $(@($t2.usage.PSObject.Properties).Count) llamadas a Claude"
        $t2.result.tests | ForEach-Object { "ok=$($_.ok)"; ($_.output -split "`n" | Select-Object -Last 4) }
      }
    }
    "== 5/5 README escrito por el tutor =="
    $readme = Join-Path $demo "practicas\$($pr.slug)\README.md"
    if (Test-Path $readme) { Get-Content $readme -Encoding UTF8 | Select-Object -First 30 } else { "No hay README." }
    $pr = Invoke-RestMethod "$base/api/practices/$($pr.id)" -Headers $h
    "Estado final: $($pr.status) | apartados: " + (($pr.plan.sections | ForEach-Object { "$($_.id)=$($_.status)" }) -join ", ")
  } finally {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    "API detenida."
  }
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
