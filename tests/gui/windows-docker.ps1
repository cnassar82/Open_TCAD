# CI only: give a Windows runner a Linux Docker engine, as Docker Desktop has: dockerd in an Ubuntu
# WSL2 distro, reached by the Windows docker.exe over localhost. Loads the image to test.
param([string]$Image = "")
$ErrorActionPreference = "Stop"
$env:WSL_UTF8 = "1"
wsl --update --web-download
wsl --set-default-version 2
wsl --install -d Ubuntu-24.04 --no-launch --web-download
ubuntu2404.exe install --root
wsl -l -v
wsl -d Ubuntu-24.04 -u root -- bash -c "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq docker.io zstd >/dev/null && docker --version && uname -r"
if ($LASTEXITCODE) { throw "Docker could not be installed in WSL2" }
Start-Process wsl -ArgumentList "-d Ubuntu-24.04 -u root -- bash -c `"service docker stop; pkill dockerd; sleep 2; exec dockerd -H unix:///var/run/docker.sock -H tcp://0.0.0.0:2375 > /var/log/dockerd.log 2>&1`"" -WindowStyle Hidden
$env:DOCKER_HOST = "tcp://localhost:2375"
"DOCKER_HOST=$env:DOCKER_HOST" | Out-File -Append $env:GITHUB_ENV
foreach ($i in 1..60) { docker info *> $null; if (!$LASTEXITCODE) { break }; Start-Sleep 1 }
docker version
if ($LASTEXITCODE) { wsl -d Ubuntu-24.04 -u root -- tail -30 /var/log/dockerd.log; throw "docker.exe cannot reach the engine in WSL2" }
if ($Image) {
    $path = (Resolve-Path $Image).Path -replace '\\', '/' -replace '^([A-Za-z]):', { '/mnt/' + $_.Groups[1].Value.ToLower() }
    wsl -d Ubuntu-24.04 -u root -- bash -c "zstd -dc '$path' | docker load"
    if ($LASTEXITCODE) { throw "the image did not load" }
}
