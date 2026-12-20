# Fase 9: archivos, cambios y versiones. Usa la API como la interfaz. 1 llamada barata (Haiku).
# Resultado: scripts\resultado_fase9.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_fase9.txt"
$demo = Join-Path $env:TEMP "cmm-demo9"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
New-Item -ItemType Directory $demo | Out-Null

function Send($method, $url, $obj) {
  $body = [Text.Encoding]::UTF8.GetBytes(($obj | ConvertTo-Json -Depth 5))
  Invoke-RestMethod $url -Method $method -Headers $h -ContentType "application/json; charset=utf-8" -Body $body
}

& {
  "== 0/6 Pruebas automaticas en Windows (0 tokens) =="
  Push-Location $repo
  & $py -m unittest tests.test_workspace tests.test_api 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match "^(FAIL|ERROR):|^Ran |^OK|^FAILED" }
  Pop-Location
  "git: " + (git --version)
  "== 1/6 Arrancar la API en 127.0.0.1:8765 =="
  $srv = Start-Process -FilePath $py -ArgumentList "-m","app","--port","8765","--no-abrir" -WorkingDirectory (Join-Path $repo "backend") -PassThru -WindowStyle Hidden
  Start-Sleep -Seconds 4
  $token = (Get-Content (Join-Path $env:USERPROFILE ".cmm\token")).Trim()
  $script:h = @{ Authorization = "Bearer $token" }
  $base = "http://127.0.0.1:8765"
  try {
    # Si quedó registrada de una ejecución anterior, se quita de la lista (no borra archivos)
    $full = (Resolve-Path $demo).Path
    $todos = Invoke-RestMethod "$base/api/projects" -Headers $h
    foreach ($x in $todos) { if ($x.path -eq $full) { Invoke-RestMethod "$base/api/projects/$($x.id)" -Method Delete -Headers $h | Out-Null; "Proyecto de prueba anterior quitado de la lista." } }
    $p = Send Post "$base/api/projects" @{ path = $demo; name = "demo9" }
    $pid9 = $p.id
    "Proyecto: $pid9"
    "== 2/6 Crear, leer y editar un archivo con tildes y finales de linea de Windows =="
    Send Post "$base/api/projects/$pid9/fs/file" @{ path = "docs/notas año.md"; content = "# Notas`nPrimera línea`n" } | Out-Null
    [IO.File]::WriteAllText((Join-Path $demo "windows.txt"), "a`r`nb`r`n")
    $f = Invoke-RestMethod "$base/api/projects/$pid9/fs/file?path=windows.txt" -Headers $h
    Send Put "$base/api/projects/$pid9/fs/file" @{ path = "windows.txt"; content = "a`nb`nc`n"; base_sha = $f.sha } | Out-Null
    $bytes = [IO.File]::ReadAllBytes((Join-Path $demo "windows.txt"))
    "windows.txt conserva CRLF: " + ((($bytes -join ",") -eq "97,13,10,98,13,10,99,13,10"))
    try { Send Put "$base/api/projects/$pid9/fs/file" @{ path = "windows.txt"; content = "x"; base_sha = $f.sha } | Out-Null; "ERROR: piso un cambio" } catch { "Conflicto detectado: " + $_.Exception.Response.StatusCode.value__ }
    try { Invoke-RestMethod "$base/api/projects/$pid9/fs/file?path=..%2F..%2Fsecreto.txt" -Headers $h | Out-Null; "ERROR: salio del proyecto" } catch { "Ruta fuera del proyecto rechazada: " + $_.Exception.Response.StatusCode.value__ }
    try { Send Put "$base/api/projects/$pid9/fs/file" @{ path = ".claude/hooks/guard.py"; content = "" } | Out-Null; "ERROR: edito .claude" } catch { ".claude protegido: " + $_.Exception.Response.StatusCode.value__ }
    "Archivos: " + (((Invoke-RestMethod "$base/api/projects/$pid9/fs" -Headers $h).entries | ForEach-Object { $_.name + $(if ($_.status) { "(" + $_.status + ")" } else { "" }) }) -join ", ")
    "== 3/6 Guardar una version (commit) =="
    try { $c = Send Post "$base/api/projects/$pid9/git/commit" @{ message = "Primera versión" }; "Commit: $($c.short) $($c.message)" }
    catch { "No se pudo: " + (($_.ErrorDetails.Message | ConvertFrom-Json).detail) }
    "== 4/6 Tarea real: el developer crea un archivo (1 llamada Haiku) =="
    $t = Send Post "$base/api/projects/$pid9/tasks" @{ task = "Crea saludo.py con una funcion saludar(nombre) que devuelva 'Hola, ' + nombre. Nada mas."; agent = "developer" }
    for ($i = 0; $i -lt 120; $i++) { Start-Sleep -Seconds 1; $t = Invoke-RestMethod "$base/api/tasks/$($t.id)" -Headers $h; if ($t.status -notin @("en_cola","ejecutando")) { break } }
    "Estado: $($t.status) | archivos: $($t.result.files -join ', ')"
    "== 5/6 Cambios de esa tarea (versiones antes/despues guardadas por la app) =="
    $d = Invoke-RestMethod "$base/api/tasks/$($t.id)/diff" -Headers $h
    foreach ($x in $d.files) { "$($x.path) [$($x.status)] +$($x.added) -$($x.removed)"; foreach ($hk in $x.hunks) { foreach ($l in $hk.lines) { "    " + $l.t + " " + $l.text } } }
    "== 6/6 Estado de git del proyecto =="
    $g = Invoke-RestMethod "$base/api/projects/$pid9/git" -Headers $h
    "Rama: $($g.branch) | versiones: $($g.commits.Count) | cambios: " + (($g.changes | ForEach-Object { "$($_.path)($($_.status))" }) -join ", ")
  } finally {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    "API detenida."
  }
} 2>&1 | Tee-Object -Variable salida | Out-Host
$salida | Out-File -FilePath $out -Encoding utf8
Write-Host "`nTERMINADO. Resultado guardado en $out"
