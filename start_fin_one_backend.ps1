$ErrorActionPreference = "Continue"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = "C:\Users\keell\AppData\Local\Programs\Python\Python313\python.exe"
$LogDir = Join-Path $ProjectRoot "logs"
$LogFile = Join-Path $LogDir "api_server.log"

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
Set-Location $ProjectRoot

Write-Host "FIN-ONE backend supervisor"
Write-Host "API: http://127.0.0.1:8000"
Write-Host "Log: $LogFile"
Write-Host "Press Ctrl+C to stop."

while ($true) {
    $startedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "`n[$startedAt] Starting api_server.py"
    & $Python "api_server.py" *>> $LogFile
    $exitCode = $LASTEXITCODE
    $stoppedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path $LogFile -Value "[$stoppedAt] api_server.py exited with code $exitCode. Restarting in 3 seconds."
    Start-Sleep -Seconds 3
}
