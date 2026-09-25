# Sofi desktop shortcut target: starts hidden services + pet window.
# -WindowStyle Hidden prevents the console box; children are already no-window.
$ErrorActionPreference = "SilentlyContinue"
$BASE = Split-Path -Parent $MyInvocation.MyCommand.Path
$PYW  = "$BASE\backend\.venv\Scripts\pythonw.exe"
$SUP  = "$BASE\backend\supervisor.py"

function Test-Port([int]$port) {
    $c = New-Object Net.Sockets.TcpClient
    try {
        $c.Connect("127.0.0.1", $port)
        return $true
    } catch { return $false } finally { $c.Dispose() }
}

function Supervisor-Running([string]$role) {
    $hits = Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.CommandLine -like "*supervisor.py $role*" }
    return $null -ne $hits
}

function Ensure-Service([string]$role, [int]$port) {
    if (Supervisor-Running $role) { return }
    if ($port -gt 0) { if (Test-Port $port) { return } }
    Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine = "`"$PYW`" `"$SUP`" $role"
    } | Out-Null
}

Ensure-Service "backend" 8000 | Out-Null
Ensure-Service "wake" 0     | Out-Null
Ensure-Service "sovits" 9880 | Out-Null

$up = $false
for ($i = 0; $i -lt 20; $i++) {
    if (Test-Port 8000) { $up = $true; break }
    Start-Sleep -Seconds 2
}
if (-not $up) {
    Write-Host "backend did not come up in time" -ForegroundColor Red
}

$electron = "$BASE\frontend\node_modules\electron\dist\electron.exe"
$already = Get-Process -Name electron -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle }
if ((Test-Path $electron) -and (-not $already)) {
    Start-Process -FilePath $electron -ArgumentList "$BASE\frontend\electron\main.cjs" -WorkingDirectory "$BASE\frontend"
}