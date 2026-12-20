<#
.SYNOPSIS
    Install Open TCAD on Windows 10/11 using WSL2 + WSLg and create Desktop / Start Menu shortcuts.
.DESCRIPTION
    1. Checks that WSL2 and an Ubuntu distro are installed (installing Ubuntu-24.04 if needed).
    2. Clones (or updates) Open TCAD inside WSL2 and runs ./install.sh --deps install.
    3. Creates Windows Desktop and Start Menu shortcuts for "Open TCAD Wafer Fab" (primary browser GUI)
       and "Open TCAD Workbench" (legacy Tk GUI via WSLg).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File packaging\windows\install-wsl2.ps1
#>
[CmdletBinding()]
param(
    [string]$Distro = "Ubuntu-24.04",
    [string]$Branch = "main",
    [string]$RepoUrl = "https://github.com/cnassar82/Open_TCAD.git",
    [string]$InstallPrefix = '$HOME/open-tcad'
)

$ErrorActionPreference = "Stop"

Write-Host "==> Checking WSL2 availability..." -ForegroundColor Cyan
if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
    Write-Error "wsl.exe not found. Enable WSL2 first from an Administrator PowerShell: wsl --install -d $Distro"
    exit 1
}

$distros = (& wsl.exe -l -q 2>$null | ForEach-Object { ($_ -replace "`0", "").Trim() } | Where-Object { $_ -ne "" })
if ($distros -notcontains $Distro) {
    # Fall back to plain 'Ubuntu' if already installed
    if ($distros -contains "Ubuntu") {
        $Distro = "Ubuntu"
        Write-Host "Using existing WSL2 distro: $Distro" -ForegroundColor Green
    } else {
        Write-Host "WSL2 distro '$Distro' not found. Installing via 'wsl --install -d $Distro'..." -ForegroundColor Yellow
        Write-Host "If prompted to reboot or create a Linux username/password, finish that step and re-run this script."
        & wsl.exe --install -d $Distro
        exit 0
    }
} else {
    Write-Host "Using WSL2 distro: $Distro" -ForegroundColor Green
}

Write-Host "==> Installing / updating Open TCAD inside WSL2 ($Distro)..." -ForegroundColor Cyan
$bashScript = @"
set -euo pipefail
if [ ! -d "\$HOME/Open_TCAD/.git" ]; then
    git clone --branch "$Branch" "$RepoUrl" "\$HOME/Open_TCAD"
else
    cd "\$HOME/Open_TCAD"
    git fetch origin
    git checkout "$Branch"
    git pull --ff-only origin "$Branch"
fi
cd "\$HOME/Open_TCAD"
./install.sh --prefix "$InstallPrefix" --deps install --no-desktop
"@

# Write script to a temp file in WSL first so bash runs with an interactive TTY (needed for sudo).
$bashScript = $bashScript -replace "`r`n", "`n"
$bashScript | & wsl.exe -d $Distro -- bash -c "cat > /tmp/open-tcad-wsl-install.sh"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to stage install script inside WSL2 (exit code $LASTEXITCODE)."
    exit $LASTEXITCODE
}
& wsl.exe -d $Distro -- bash /tmp/open-tcad-wsl-install.sh
$installExit = $LASTEXITCODE
& wsl.exe -d $Distro -- rm -f /tmp/open-tcad-wsl-install.sh 2>$null
if ($installExit -ne 0) {
    Write-Error "Open TCAD installation inside WSL2 failed (exit code $installExit)."
    exit $installExit
}

Write-Host "==> Creating Windows Desktop and Start Menu shortcuts..." -ForegroundColor Cyan
$wsh = New-Object -ComObject WScript.Shell
$shortcuts = @(
    @{
        Name = "Open TCAD Wafer Fab.lnk"
        Cmd  = "$InstallPrefix/bin/tcad-fab"
        Desc = "Open TCAD Wafer Fab (browser GUI via WSL2)"
    },
    @{
        Name = "Open TCAD Workbench.lnk"
        Cmd  = "$InstallPrefix/bin/tcad-workbench"
        Desc = "Open TCAD Workbench (legacy Tk GUI via WSL2/WSLg)"
    }
)

foreach ($entry in $shortcuts) {
    foreach ($folder in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
        $lnkPath = Join-Path $folder $entry.Name
        $sc = $wsh.CreateShortcut($lnkPath)
        $sc.TargetPath = "wsl.exe"
        $sc.Arguments = "-d $Distro -- bash -lc `"$($entry.Cmd)`""
        $sc.WorkingDirectory = $env:USERPROFILE
        $sc.WindowStyle = 7   # Minimized console
        $sc.Description = $entry.Desc
        $sc.Save()
        Write-Host "  Created: $lnkPath" -ForegroundColor Green
    }
}

Write-Host ""
Write-Host "Installation complete! Launch 'Open TCAD Wafer Fab' (or 'Open TCAD Workbench') from your Desktop or Start Menu." -ForegroundColor Green
Write-Host "Projects are saved in ~/tcad_projects inside $Distro (accessible in Explorer at \\wsl.localhost\$Distro\home)." -ForegroundColor Gray
