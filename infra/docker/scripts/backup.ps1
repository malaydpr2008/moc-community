<#
.SYNOPSIS
Standalone backup for Panch Bhattmewara Samaj (moc-community) on Windows / local dev.
Backs up ONLY community_db and moc_community_media with integrity checks and rolling retention.
#>

param(
    [string]$BackupDir = ".\tmp-backups",
    [int]$RetentionDays = 14,
    [string]$PostgresContainer = "postgres",
    [string]$PostgresDb = "community_db",
    [string]$PostgresUser = "moc_community",
    [string]$MediaVolume = ""
)

$ErrorActionPreference = "Stop"

# Auto-detect the moc-community media volume if not explicitly provided
if (-not $MediaVolume) {
    $volumes = docker volume ls --format "{{.Name}}" | Where-Object { $_ -match "moc_community_media$" }
    if ($volumes) {
        $MediaVolume = ($volumes | Select-Object -First 1).Trim()
    } else {
        $MediaVolume = "moc_community_media"
    }
}

$resolvedDir = [System.IO.Path]::GetFullPath($BackupDir)
New-Item -ItemType Directory -Force -Path $resolvedDir | Out-Null

$timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$dbArchive = Join-Path $resolvedDir "community_db-$timestamp.dump"
$mediaArchive = Join-Path $resolvedDir "moc_community_media-$timestamp.tar.gz"
$mediaFileName = Split-Path $mediaArchive -Leaf

Write-Host "[moc-community backup] Dumping PostgreSQL database '$PostgresDb' from '$PostgresContainer'..."
$dumpCmd = "docker exec $PostgresContainer pg_dump --username=$PostgresUser --dbname=$PostgresDb --format=custom --no-owner --no-privileges"
cmd /c "$dumpCmd > `"$dbArchive`""
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $dbArchive) -or (Get-Item $dbArchive).Length -eq 0) {
    if (Test-Path $dbArchive) { Remove-Item $dbArchive -Force }
    throw "Database dump failed or produced an empty file: $dbArchive"
}

Write-Host "[moc-community backup] Verifying database dump integrity..."
cmd /c "docker exec -i $PostgresContainer pg_restore --list < `"$dbArchive`" > NUL"
if ($LASTEXITCODE -ne 0) {
    throw "Database dump integrity check failed for $dbArchive"
}

Write-Host "[moc-community backup] Archiving Docker volume '$MediaVolume'..."
docker run --rm `
    -v "${MediaVolume}:/source:ro" `
    -v "${resolvedDir}:/backup" `
    alpine:3.20 `
    tar -czf "/backup/$mediaFileName" -C /source .
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $mediaArchive) -or (Get-Item $mediaArchive).Length -eq 0) {
    if (Test-Path $mediaArchive) { Remove-Item $mediaArchive -Force }
    throw "Media volume archive failed or produced an empty file: $mediaArchive"
}

Write-Host "[moc-community backup] Verifying media archive integrity..."
docker run --rm `
    -v "${resolvedDir}:/backup:ro" `
    alpine:3.20 `
    tar -tzf "/backup/$mediaFileName" | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Media archive integrity check failed for $mediaArchive"
}

Write-Host "[moc-community backup] Pruning archives older than $RetentionDays days..."
$cutoff = (Get-Date).AddDays(-$RetentionDays)
Get-ChildItem -Path $resolvedDir -File | Where-Object {
    ($_.Name -like "community_db-*.dump" -or $_.Name -like "moc_community_media-*.tar.gz") -and
    $_.LastWriteTime -lt $cutoff
} | Remove-Item -Force

Write-Host "[moc-community backup] Completed successfully:"
Write-Host "  DB:    $dbArchive ($([Math]::Round((Get-Item $dbArchive).Length / 1KB, 1)) KB)"
Write-Host "  Media: $mediaArchive ($([Math]::Round((Get-Item $mediaArchive).Length / 1KB, 1)) KB)"
