@echo off
REM Launch Open TCAD Workbench via Docker Desktop on Windows (browser UI on http://localhost:6080)
setlocal

set IMAGE=ghcr.io/cnassar82/open-tcad:latest
set PROJECTS=%USERPROFILE%\tcad_projects
if not exist "%PROJECTS%" mkdir "%PROJECTS%"

where docker >nul 2>&1
if errorlevel 1 (
    echo Docker was not found in PATH. Install Docker Desktop first: https://www.docker.com/products/docker-desktop/
    pause
    exit /b 1
)

echo Starting Open TCAD Workbench container (%IMAGE%)...
echo Projects folder: %PROJECTS%
echo Opening http://localhost:6080/vnc.html?autoconnect=1^&resize=scale in 4 seconds...
echo Interactive 2.5D WebGL viewer (when launched): http://localhost:8765/
start "" cmd /c "timeout /t 4 /nobreak >nul && start http://localhost:6080/vnc.html?autoconnect=1&resize=scale"

docker run --rm -p 6080:6080 -p 8765:8765 -v "%PROJECTS%:/work" %IMAGE%
endlocal
