@echo off
REM Launch Open TCAD Wafer Fab via Docker Desktop on Windows (browser UI on http://localhost:8765)
REM The port is published on this computer only (127.0.0.1).
setlocal

if not defined OPEN_TCAD_IMAGE set OPEN_TCAD_IMAGE=ghcr.io/cnassar82/open_tcad:latest
if not defined TCAD_PROJECTS set TCAD_PROJECTS=%USERPROFILE%\tcad_projects
if not defined OPEN_TCAD_WEBGL_PORT set OPEN_TCAD_WEBGL_PORT=8765
set IMAGE=%OPEN_TCAD_IMAGE%
set PROJECTS=%TCAD_PROJECTS%
set PORT=%OPEN_TCAD_WEBGL_PORT%
if not exist "%PROJECTS%" mkdir "%PROJECTS%"

where docker >nul 2>&1
if errorlevel 1 (
    echo Docker was not found in PATH. Install Docker Desktop first: https://www.docker.com/products/docker-desktop/
    pause
    exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
    echo Docker does not appear to be running. Start Docker Desktop and try again.
    pause
    exit /b 1
)

echo Getting the latest %IMAGE% ^(the first time takes a few minutes^)...
docker pull "%IMAGE%"
if errorlevel 1 (
    docker image inspect "%IMAGE%" >nul 2>&1
    if errorlevel 1 (
        echo Could not get %IMAGE%.
        pause
        exit /b 1
    )
    echo Could not check for a newer image: using the one on this computer.
)

if defined OPEN_TCAD_VIEWER_TOKEN (
    set TOKEN=%OPEN_TCAD_VIEWER_TOKEN%
) else (
    for /f "usebackq delims=" %%T in (`powershell -NoProfile -Command "[guid]::NewGuid().ToString('N')"`) do set TOKEN=%%T
)

set CHECK_URL=http://localhost:%PORT%/fab.html
set OPEN_URL=http://localhost:%PORT%/fab.html#t=%TOKEN%

echo Starting Open TCAD container (%IMAGE%)...
echo Projects folder: %PROJECTS%
echo Waiting for %CHECK_URL% to be ready...
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 120; $i++) { try { $r = Invoke-WebRequest -Uri '%CHECK_URL%' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { Start-Process '%OPEN_URL%'; break } } catch {}; Start-Sleep -Milliseconds 500 }"

docker run --rm -p 127.0.0.1:%PORT%:%PORT% -e OPEN_TCAD_WEBGL_PORT=%PORT% -e OPEN_TCAD_VIEWER_TOKEN=%TOKEN% -v "%PROJECTS%:/work" "%IMAGE%" %*
endlocal
