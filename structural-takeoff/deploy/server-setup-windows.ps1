# Office AI server (Windows). Run in PowerShell as Administrator AFTER installing Ollama (OllamaSetup.exe).
# Usage:  powershell -ExecutionPolicy Bypass -File server-setup-windows.ps1 [-Model qwen2.5:7b]
param([string]$Model = "qwen2.5:7b")
$ErrorActionPreference = "Stop"
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) { throw "Install Ollama first (OllamaSetup.exe)." }

# Listen on the office network (default is this machine only)
[Environment]::SetEnvironmentVariable("OLLAMA_HOST", "0.0.0.0", "Machine")

# Port 11434 open to the office subnet only, never the internet
Get-NetFirewallRule -DisplayName "Ollama (office LAN)" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName "Ollama (office LAN)" -Direction Inbound -Protocol TCP -LocalPort 11434 `
    -RemoteAddress LocalSubnet -Action Allow | Out-Null

ollama pull $Model
$ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -ne "WellKnown" } | Select-Object -First 1).IPAddress
Write-Host "Done. Quit Ollama from the tray and start it again, then on each engineer's machine run:"
Write-Host "  client-setup.bat $ip"
