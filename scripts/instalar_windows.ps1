# Instala lo necesario en Windows (sin Linux) y comprueba Claude Code. Registro: resultado_instalacion.txt
$ErrorActionPreference = "Continue"
Start-Transcript -Path (Join-Path $PSScriptRoot "resultado_instalacion.txt") -Force | Out-Null
function Refresh { $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") + ";$env:USERPROFILE\.local\bin" }
function Need($cmd, $id, $label) {
  if (Get-Command $cmd -ErrorAction SilentlyContinue) { Write-Host "OK   $label ya instalado" }
  else { Write-Host ">>   Instalando $label ($id)..."; winget install --id $id -e --accept-source-agreements --accept-package-agreements --silent; Refresh }
}
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Write-Host "ERROR: no hay winget. Instala "App Installer" desde Microsoft Store y vuelve a ejecutar este script."; Stop-Transcript; exit 1 }
Write-Host "== 1/4 Herramientas =="
Need git    "Git.Git"             "Git for Windows (Claude Code usa su Bash)"
Need python "Python.Python.3.12"  "Python 3.12"
Need node   "OpenJS.NodeJS.LTS"   "Node.js LTS"
Need php    "PHP.PHP.8.3"         "PHP 8.3"
if (Test-Path "C:\xampp") { Write-Host "OK   XAMPP encontrado en C:\xampp (MySQL para practicas)" } else { Write-Host "INFO XAMPP no encontrado (MySQL se vera mas adelante)" }
if ($env:ANTHROPIC_API_KEY) { Write-Host "AVISO: ANTHROPIC_API_KEY esta definida: cobraria por API. Hay que quitarla." }

Write-Host "== 2/4 Claude Code (instalador oficial) =="
if (Get-Command npm -ErrorAction SilentlyContinue) { npm uninstall -g @anthropic-ai/claude-code 2>$null | Out-Null }
irm https://claude.ai/install.ps1 | iex
Refresh
claude --version

Write-Host "== 3/4 Inicio de sesion =="
Write-Host "Se abrira Claude Code: inicia sesion con tu cuenta Pro en el navegador y luego escribe /exit"
claude

Write-Host "== 4/4 Comprobacion =="
"git: $(git --version)"; "python: $(python --version 2>&1)"; "node: $(node --version)"; "php: $(php --version 2>&1 | Select-Object -First 1)"
"--- claude auth status"; claude auth status 2>&1 | Select-Object -First 15
"--- prueba claude -p con haiku (1 llamada minima)"
claude -p "Responde solo: OK" --model haiku --output-format json 2>&1
New-Item -ItemType Directory -Force "$env:USERPROFILE\proyectos" | Out-Null
Write-Host "TERMINADO. Registro en scripts\resultado_instalacion.txt"
Stop-Transcript | Out-Null
