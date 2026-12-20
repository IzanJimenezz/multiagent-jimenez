# Verifica la plantilla: pruebas del filtro (0 tokens) y una llamada mínima por agente.
# Copia claude-template a una carpeta temporal para no ensuciar el repositorio.
# Resultado: scripts\resultado_agentes.txt (no se sube a GitHub).
$ErrorActionPreference = "Continue"
$repo = Split-Path $PSScriptRoot -Parent
$out = Join-Path $PSScriptRoot "resultado_agentes.txt"
$env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
$env:ANTHROPIC_API_KEY = $null
$lines = New-Object System.Collections.Generic.List[string]
function Say($s) { Write-Host $s; $lines.Add($s) }

Say "== 1/2 Pruebas del filtro de seguridad (sin llamar a Claude) =="
Push-Location $repo
$t = python -m unittest discover -s tests 2>&1 | Out-String
Pop-Location
Say ($t.Trim().Split("`n") | Select-Object -Last 3 | Out-String).Trim()

Say "== 2/2 Una llamada minima por agente =="
$dest = Join-Path $env:TEMP "cmm-verificacion"
if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
New-Item -ItemType Directory $dest | Out-Null
$tpl = Join-Path $repo "claude-template"
Copy-Item (Join-Path $tpl "claude") (Join-Path $dest ".claude") -Recurse -Force
Copy-Item (Join-Path $tpl "CLAUDE.md"), (Join-Path $tpl ".gitignore") $dest -Force
Push-Location $dest
git init -q 2>$null

$expected = [ordered]@{
  "manager" = "haiku"; "developer" = "haiku"; "architect" = "haiku"; "code-reviewer" = "haiku";
  "tester" = "haiku"; "tutor" = "haiku"; "security-auditor" = "sonnet"
}
$prompt = "PRUEBA DE CONFIGURACION. No uses herramientas ni delegues. Responde solo con el bloque JSON del contrato de salida: status ok, summary 'prueba'."
Say ("{0,-17} {1,-6} {2,-22} {3,9} {4,7} {5,-8} {6}" -f "agente", "ok", "modelo usado", "contexto", "salida", "contrato", "herramientas")
foreach ($a in $expected.Keys) {
  $raw = claude -p $prompt --agent $a --output-format stream-json --verbose 2>&1
  $init = $null; $res = $null
  foreach ($l in $raw) {
    if ($l -notmatch '^\s*\{') { continue }
    try { $j = $l | ConvertFrom-Json } catch { continue }
    if ($j.type -eq "system" -and $j.subtype -eq "init") { $init = $j }
    if ($j.type -eq "result") { $res = $j }
  }
  if (-not $res) { Say ("{0,-17} ERROR sin resultado" -f $a); continue }
  $models = @($res.modelUsage.PSObject.Properties.Name)
  $ctx = 0; $outTok = 0
  foreach ($p in $res.modelUsage.PSObject.Properties) { $u = $p.Value; $ctx += $u.inputTokens + $u.cacheReadInputTokens + $u.cacheCreationInputTokens; $outTok += $u.outputTokens }
  $okModel = ($models -join ",") -match $expected[$a]
  $contract = if ($res.result -match '```json') { "si" } else { "no" }
  $tools = if ($init) { ($init.tools | Where-Object { $_ -notmatch '^mcp__' }) -join "," } else { "?" }
  $flag = if (-not $res.is_error -and $okModel) { "OK" } else { "REVISAR" }
  Say ("{0,-17} {1,-6} {2,-22} {3,9} {4,7} {5,-8} {6}" -f $a, $flag, ($models -join ","), $ctx, $outTok, $contract, $tools)
}
Pop-Location
Say "Contexto = tokens de entrada cargados (incluida cache). Salida = tokens generados."
$lines | Out-File -FilePath $out -Encoding utf8
Write-Host "`nResultado guardado en $out"
