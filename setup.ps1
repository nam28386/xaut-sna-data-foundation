param(
    [Parameter(Mandatory=$true)][string]$RepoPath,
    [string]$Distribution = "Ubuntu"
)
$ErrorActionPreference = "Stop"
if (-not $RepoPath.StartsWith("/") -or $RepoPath -match '^/mnt/[a-zA-Z]/') {
    throw "Cần đường dẫn checkout tuyệt đối trên filesystem Linux của WSL2."
}
& wsl.exe --distribution $Distribution --exec bash "$($RepoPath.TrimEnd('/'))/setup.sh"
exit $LASTEXITCODE
