param(
    [Parameter(Mandatory=$true)][string]$RepoPath,
    [string]$Distribution = "Ubuntu",
    [string]$Manifest,
    [ValidateRange(1024,65535)][int]$Port = 8765
)
$ErrorActionPreference = "Stop"
if (-not $RepoPath.StartsWith("/") -or $RepoPath -match '^/mnt/[a-zA-Z]/') {
    throw "Cần đường dẫn checkout tuyệt đối trên filesystem Linux của WSL2."
}
$ScriptPath = "$($RepoPath.TrimEnd('/'))/start.sh"
if ($Manifest) {
    & wsl.exe --distribution $Distribution --exec bash $ScriptPath manifest $Manifest $Port
} else {
    & wsl.exe --distribution $Distribution --exec bash $ScriptPath fixture "" $Port
}
exit $LASTEXITCODE
