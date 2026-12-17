# Idempotent bootstrap for isolated community_db and moc_community role on shared_data_net
param(
    [string]$PostgresContainer = "postgres",
    [string]$AdminUser = $env:POSTGRES_ADMIN_USER,
    [string]$DbName = $env:POSTGRES_DB,
    [string]$DbUser = $env:POSTGRES_USER,
    [string]$DbPassword = $env:POSTGRES_PASSWORD
)

$ErrorActionPreference = "Stop"

if (-not $AdminUser) {
    $detected = docker exec $PostgresContainer printenv POSTGRES_USER 2>$null
    $AdminUser = if ($detected) { $detected.Trim() } else { "postgres" }
}
if (-not $DbName) { $DbName = "community_db" }
if (-not $DbUser) { $DbUser = "moc_community" }
if (-not $DbPassword) { $DbPassword = "moc_community_dev_pass" }

Write-Host "Bootstrapping isolated database '$DbName' and role '$DbUser' on container '$PostgresContainer' (admin: $AdminUser)..."

$createRoleSql = @"
DO `$`$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$DbUser') THEN
        CREATE ROLE $DbUser LOGIN PASSWORD '$DbPassword';
    END IF;
END
`$`$;
"@

$createRoleSql | docker exec -i $PostgresContainer psql -U $AdminUser -d postgres -v ON_ERROR_STOP=1
if ($LASTEXITCODE -ne 0) { throw "Failed to create or verify role '$DbUser'." }

$dbExists = docker exec -i $PostgresContainer psql -U $AdminUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$DbName'"
if ("$dbExists".Trim() -ne "1") {
    docker exec -i $PostgresContainer psql -U $AdminUser -d postgres -c "CREATE DATABASE $DbName OWNER $DbUser;"
    if ($LASTEXITCODE -ne 0) { throw "Failed to create database '$DbName'." }
    Write-Host "Created database '$DbName' owned by '$DbUser'."
} else {
    Write-Host "Database '$DbName' already exists (no changes needed)."
}

Write-Host "Running Django baseline migrations on '$DbName'..."
$apiRunning = docker compose -f infra/docker/compose.dev.yml ps --status running --services 2>$null | Where-Object { $_ -eq "api" }
if ($apiRunning) {
    docker compose -f infra/docker/compose.dev.yml exec -T api uv run python manage.py migrate --noinput
} else {
    docker compose -f infra/docker/compose.dev.yml run --rm api uv run python manage.py migrate --noinput
}
if ($LASTEXITCODE -ne 0) { throw "Failed to run Django migrations on '$DbName'." }

Write-Host "Bootstrap complete."
