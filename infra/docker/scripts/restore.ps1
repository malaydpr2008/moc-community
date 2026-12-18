<#
.SYNOPSIS
Standalone restore for Panch Bhattmewara Samaj (moc-community) on Windows / local dev.
Requires explicit -ConfirmRestore switch to prevent accidental overwrites.
#>

param(
    [Parameter(Mandatory = $false)]
    [string]$Timestamp = "",
    [switch]$ConfirmRestore,
    [string]$BackupDir = ".\tmp-backups",
    [string]$PostgresContainer = "postgres",
    [string]$PostgresDb = "community_db",
    [string]$PostgresUser = "moc_community",
    [string]$MediaVolume = ""
)

$ErrorActionPreference = "Stop"

if (-not $Timestamp -or -not $ConfirmRestore) {
    Write-Error "Refusing to overwrite live data without -Timestamp <YYYYMMDD-HHMMSS> and -ConfirmRestore."
    exit 2
}

if (-not $MediaVolume) {
    $volumes = docker volume ls --format "{{.Name}}" | Where-Object { $_ -match "moc_community_media$" }
    if ($volumes) {
        $MediaVolume = ($volumes | Select-Object -First 1).Trim()
    } else {
        $MediaVolume = "moc_community_media"
    }
}

$resolvedDir = [System.IO.Path]::GetFullPath($BackupDir)
$dbArchive = Join-Path $resolvedDir "community_db-$Timestamp.dump"
$mediaArchive = Join-Path $resolvedDir "moc_community_media-$Timestamp.tar.gz"
$mediaFileName = Split-Path $mediaArchive -Leaf

if (-not (Test-Path $dbArchive) -or (Get-Item $dbArchive).Length -eq 0) {
    throw "Database archive not found or empty: $dbArchive"
}
if (-not (Test-Path $mediaArchive) -or (Get-Item $mediaArchive).Length -eq 0) {
    throw "Media archive not found or empty: $mediaArchive"
}

Write-Host "[moc-community restore] Verifying archives..."
cmd /c "docker exec -i $PostgresContainer pg_restore --list < `"$dbArchive`" > NUL"
if ($LASTEXITCODE -ne 0) { throw "Invalid database archive: $dbArchive" }

docker run --rm -v "${resolvedDir}:/backup:ro" alpine:3.20 tar -tzf "/backup/$mediaFileName" | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Invalid media archive: $mediaArchive" }

Write-Host "[moc-community restore] Restoring PostgreSQL database '$PostgresDb'..."
cmd /c "docker exec -i $PostgresContainer pg_restore --username=$PostgresUser --dbname=$PostgresDb --clean --if-exists --no-owner --no-privileges < `"$dbArchive`""
if ($LASTEXITCODE -ne 0) { throw "Database restore failed." }

Write-Host "[moc-community restore] Restoring Docker volume '$MediaVolume'..."
docker run --rm `
    -v "${MediaVolume}:/target" `
    -v "${resolvedDir}:/backup:ro" `
    alpine:3.20 `
    sh -c "rm -rf /target/* && tar -xzf /backup/$mediaFileName -C /target"
if ($LASTEXITCODE -ne 0) { throw "Media volume restore failed." }

Write-Host "[moc-community restore] Restore of '$Timestamp' completed successfully."
