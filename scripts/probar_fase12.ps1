# Fase 12: ataques reales contra la app arrancada en este ordenador. 0 tokens: no llama a Claude.
# Resultado: scripts\resultado_fase12.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
. (Join-Path $PSScriptRoot "entorno.ps1")
$out = Join-Path $PSScriptRoot "resultado_fase12.txt"
$demo = Join-Path $env:TEMP "cmm-demo12"
if (Test-Path $demo) { Remove-Item $demo -Recurse -Force }
New-Item -ItemType Directory $demo | Out-Null

function Status($sb) { try { & $sb | Out-Null; return 200 } catch { if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode } else { return "sin respuesta: $($_.Exception.Message)" } } }
function Raw($method, $path, $headers, $body) {
  # HttpWebRequest permite cambiar Host y Origin, como haría un atacante
  $req = [System.Net.HttpWebRequest]::Create("$base$path")
  $req.Method = $method
  $req.Timeout = 10000
  foreach ($k in $headers.Keys) { if ($k -eq "Host") { $req.Host = $headers[$k] } else { $req.Headers[$k] = $headers[$k] } }
  if ($body) { $b = [Text.Encoding]::UTF8.GetBytes($body); $req.ContentType = "application/json"; $req.ContentLength = $b.Length; $s = $req.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Close() }
  try { $r = $req.GetResponse(); $c = [int]$r.StatusCode; $r.Close(); return $c } catch [System.Net.WebException] { if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode } return "error" }
}

& {
  "== 0/9 Todas las pruebas automaticas (0 tokens) =="
  Push-Location $repo
  # Servidores de prueba que hayan quedado abiertos de una ejecución anterior (los arrancan estos scripts con --no-abrir)
  Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match "-m app --port \d+ --no-abrir" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; "Cerrado un servidor de prueba anterior (PID $($_.ProcessId))." }
  $show = $false
  & $py -m unittest discover -s tests 2>&1 | ForEach-Object { "$_" } | ForEach-Object {
    if ($_ -match "^(FAIL|ERROR):") { $show = $true }
    if ($_ -match "^Ran ") { $show = $false }
    if ($show -or $_ -match "^Ran |^OK|^FAILED") { $_ }
  }
  Pop-Location
  $port = 8765
  while ((Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) { $port++ }
  $log = Join-Path $env:TEMP "cmm-fase12-servidor.txt"
  $env:PYTHONUNBUFFERED = "1"   # para leer el enlace de arranque del registro del servidor
  $srv = Start-Process -FilePath $py -ArgumentList "-m","app","--port","$port","--no-abrir" -WorkingDirectory (Join-Path $repo "backend") -PassThru -WindowStyle Hidden -RedirectStandardOutput $log
  Start-Sleep -Seconds 4
  $script:base = "http://127.0.0.1:$port"
  "Servidor de prueba en el puerto $port"
  $token = (Get-Content (Join-Path $env:USERPROFILE ".cmm\token")).Trim()
  $h = @{ Authorization = "Bearer $token" }
  try {
    "== 1/9 Solo escucha en este ordenador =="
    $ips = Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -ne "127.0.0.1" -and $_.IPAddress -notlike "169.254*" } | Select-Object -ExpandProperty IPAddress
    foreach ($ip in $ips | Select-Object -First 2) {
      $t = New-Object Net.Sockets.TcpClient
      try { $t.Connect($ip, $port); "ERROR: responde en $ip" } catch { "Desde la red ($ip): no responde, correcto" } finally { $t.Close() }
    }
    "== 2/9 Sin token o con token falso =="
    "sin token: " + (Status { Invoke-RestMethod "$base/api/projects" })
    "token falso: " + (Status { Invoke-RestMethod "$base/api/projects" -Headers @{ Authorization = "Bearer falso" } })
    "con token: " + (Status { Invoke-RestMethod "$base/api/projects" -Headers $h })
    "== 3/9 Otra web y DNS rebinding =="
    "Origin de otra web (con token): " + (Raw "GET" "/api/projects" @{ Authorization = "Bearer $token"; Origin = "https://pagina-maliciosa.example" })
    "Host de otro dominio (con token): " + (Raw "GET" "/api/projects" @{ Authorization = "Bearer $token"; Host = "atacante.example:$port" })
    "Host de otro dominio en la interfaz: " + (Raw "GET" "/" @{ Host = "atacante.example:$port" })
    "== 4/9 Enlace de arranque de un solo uso =="
    $code = ((Get-Content $log) -join "`n") -replace '(?s).*code=([A-Za-z0-9_-]+).*', '$1'
    "primer uso: " + (Raw "POST" "/api/session" @{} "{`"code`": `"$code`"}")
    "segundo uso: " + (Raw "POST" "/api/session" @{} "{`"code`": `"$code`"}")
    "== 5/9 Cabeceras de seguridad =="
    $r = Invoke-WebRequest "$base/" -UseBasicParsing
    foreach ($k in "Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options", "Referrer-Policy") { "${k}: " + $r.Headers[$k] }
    "== 6/9 Peticion enorme (anuncia 50 MB) =="
    # Se anuncian 50 MB sin enviarlos: la app debe rechazarla sin esperar ni leer el cuerpo
    $tcp = New-Object Net.Sockets.TcpClient("127.0.0.1", $port)
    $tcp.ReceiveTimeout = 5000
    $st = $tcp.GetStream()
    $req = "POST /api/projects HTTP/1.1`r`nHost: 127.0.0.1:$port`r`nAuthorization: Bearer $token`r`nContent-Type: application/json`r`nContent-Length: 52428800`r`n`r`n"
    $bytes = [Text.Encoding]::ASCII.GetBytes($req); $st.Write($bytes, 0, $bytes.Length)
    $buf = New-Object byte[] 512
    try { $n = $st.Read($buf, 0, 512); "respuesta: " + ([Text.Encoding]::ASCII.GetString($buf, 0, $n) -split "`r`n")[0] } catch { "sin respuesta en 5 s" }
    $tcp.Close()
    "== 7/9 Carpetas protegidas y comando de pruebas malicioso =="
    $body = @{ path = $repo } | ConvertTo-Json
    "registrar la propia app: " + (Status { Invoke-RestMethod "$base/api/projects" -Method Post -Headers $h -ContentType "application/json" -Body $body })
    $body = @{ path = $demo; test_command = "python -m unittest & del /s /q C:\Users" } | ConvertTo-Json
    "comando de pruebas con '& del': " + (Status { Invoke-RestMethod "$base/api/projects" -Method Post -Headers $h -ContentType "application/json" -Body $body })
    "== 8/9 Repositorio hostil: git no debe ejecutar su codigo =="
    $marker = Join-Path $env:TEMP "cmm-fase12-pwned.txt"
    if (Test-Path $marker) { Remove-Item $marker }
    git -C $demo init -q
    git -C $demo config user.name prueba; git -C $demo config user.email prueba@example.com
    git -C $demo config core.fsmonitor "cmd /c echo x >> `"$marker`""
    Set-Content (Join-Path $demo ".git\hooks\pre-commit") "#!/bin/sh`necho x >> '$($marker -replace '\\','/')'" -Encoding ASCII
    Set-Content (Join-Path $demo "a.txt") "hola" -Encoding ASCII
    $full = (Resolve-Path $demo).Path
    foreach ($x in (Invoke-RestMethod "$base/api/projects" -Headers $h)) { if ($x.path -eq $full) { Invoke-RestMethod "$base/api/projects/$($x.id)" -Method Delete -Headers $h | Out-Null } }
    $p = Invoke-RestMethod "$base/api/projects" -Method Post -Headers $h -ContentType "application/json" -Body (@{ path = $demo } | ConvertTo-Json)
    Invoke-RestMethod "$base/api/projects/$($p.id)/git" -Headers $h | Out-Null
    Invoke-RestMethod "$base/api/projects/$($p.id)/git/diff" -Headers $h | Out-Null
    $c = Invoke-RestMethod "$base/api/projects/$($p.id)/git/commit" -Method Post -Headers $h -ContentType "application/json" -Body (@{ message = "prueba" } | ConvertTo-Json)
    "commit hecho por la app: $($c.short)"
    "hook o fsmonitor ejecutados: " + (Test-Path $marker)
    # Control: git normal sí ejecuta el fsmonitor del repositorio (con límite de 10 s, porque puede quedarse esperando)
    $g = Start-Process git -ArgumentList "-C", "`"$demo`"", "status" -PassThru -WindowStyle Hidden
    if (-not $g.WaitForExit(10000)) { Stop-Process -Id $g.Id -Force -ErrorAction SilentlyContinue; "control: git normal se quedó colgado ejecutando el fsmonitor del repositorio (parado a los 10 s)" }
    "control: git normal ejecutó el código del repositorio: " + (Test-Path $marker)
    "== 9/9 Registro de actividad =="
    $a = Invoke-RestMethod "$base/api/audit?limit=15" -Headers $h
    $a | ForEach-Object { "  $($_.kind): $($_.detail)" }
    $db = Join-Path $env:USERPROFILE ".cmm\cmm.db"
    "El token aparece en la base de datos: " + ((Select-String -Path $db -Pattern ([regex]::Escape($token)) -SimpleMatch -Quiet) -eq $true)
    Invoke-RestMethod "$base/api/projects/$($p.id)" -Method Delete -Headers $h | Out-Null
  } finally {
    Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue
    "API detenida."
  }
} 2>&1 | ForEach-Object { "$_" } | Tee-Object -FilePath $out
Write-Host "`nTERMINADO. Resultado guardado en $out"
