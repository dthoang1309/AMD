$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$environmentPath = Join-Path $projectRoot '.env'
if (Test-Path -LiteralPath $environmentPath) {
    Write-Output '.env already exists; preserving existing configuration.'
    exit 0
}
$template = Get-Content -LiteralPath (Join-Path $projectRoot '.env.example') -Raw
$lines = foreach ($line in ($template -split "`r?`n")) {
    # Names may contain digits (S3_PASSWORD), so match them too.
    if ($line -match '^([A-Z0-9_]+)=replace-me$') {
        $secret = [Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
        "$($Matches[1])=$secret"
    } else {
        $line
    }
}
[IO.File]::WriteAllText($environmentPath, ($lines -join "`n"), [Text.UTF8Encoding]::new($false))
Write-Output 'Created .env with generated development secrets.'
