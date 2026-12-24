# CI only: start the container on Windows with packaging/windows/run-docker.bat, projects folder on the C: drive, and
# run an example through the page in Edge.
param([string]$Image = "open-tcad:ci", [string]$Example = "rit_pmos150", [string]$Devices = "pmos_l10")
$ErrorActionPreference = "Stop"
# Docker Desktop turns C:\Users\... into the engine's path; a plain engine wants that path itself
New-Item -ItemType Directory -Force C:\tcad_projects | Out-Null
$env:TCAD_PROJECTS = "/mnt/c/tcad_projects"
$env:OPEN_TCAD_IMAGE = $Image
$env:OPEN_TCAD_VIEWER_TOKEN = "wafer-fab-page-test"
Start-Process cmd.exe -ArgumentList "/c packaging\windows\run-docker.bat > launcher.log 2>&1" -WindowStyle Hidden
foreach ($i in 1..120) {
    try { Invoke-WebRequest http://localhost:8765/fab.html -UseBasicParsing -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 }
}
Get-Content launcher.log
python -m pip install -q playwright
python tests/gui/drive_fab.py "http://localhost:8765/fab.html#t=wafer-fab-page-test" $Example out --devices $Devices --hours 0.6 --channel msedge
$code = $LASTEXITCODE
if (-not (Test-Path "C:\tcad_projects\$Example\runs\fab\report.html")) { Write-Error "no report in the projects folder on C:"; $code = 1 }
exit $code
