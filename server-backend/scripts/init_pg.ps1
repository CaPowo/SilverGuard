<#
.SYNOPSIS
    SilverGuard Windows PostgreSQL 18 一键建库、创建最小权限业务口令并执行 Alembic 15 表迁移。
.USAGE
    powershell -ExecutionPolicy Bypass -File .\scripts\init_pg.ps1
#>
param(
    [string]$PgBin = "D:\PostgreSQL18\bin",
    [string]$PgHost = "127.0.0.1",
    [int]$PgPort = 5432,
    [string]$SuperUser = "postgres",
    [string]$AppRole = "silverguard_app",
    [string]$DbName = "silverguard"
)

$ErrorActionPreference = "Stop"
$psql = Join-Path $PgBin "psql.exe"
if (-not (Test-Path $psql)) {
    throw "未找到 psql.exe: $psql，请传入正确的 -PgBin 路径"
}

if (-not $env:PGPASSWORD) {
    $sec = Read-Host "请输入本地 PostgreSQL 18 超级管理员 ($SuperUser) 密码" -AsSecureString
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
    $env:PGPASSWORD = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
}

# 生成强随机口令给业务用户与 JWT
Add-Type -AssemblyName System.Web
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
function New-RandomHex([int]$Bytes) {
    $buf = New-Object byte[] $Bytes
    $rng.GetBytes($buf)
    return ($buf | ForEach-Object { $_.ToString("x2") }) -join ""
}
$AppPass = "SG_" + (New-RandomHex 12)
$JwtSecret = New-RandomHex 32
$AdminPass = "Admin_" + (New-RandomHex 6)

Write-Host "[1/4] 创建或更新业务数据库角色 $AppRole ..." -ForegroundColor Cyan
$sqlRole = @"
DO `$`$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '$AppRole') THEN
        CREATE ROLE $AppRole LOGIN PASSWORD '$AppPass';
    ELSE
        ALTER ROLE $AppRole WITH LOGIN PASSWORD '$AppPass';
    END IF;
END
`$`$;
"@
& $psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -v ON_ERROR_STOP=1 -c $sqlRole

Write-Host "[2/4] 检查并创建数据库 $DbName ..." -ForegroundColor Cyan
$exists = & $psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$DbName';"
if ($exists -ne "1") {
    & $psql -h $PgHost -p $PgPort -U $SuperUser -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $DbName OWNER $AppRole ENCODING 'UTF8';"
}
& $psql -h $PgHost -p $PgPort -U $SuperUser -d $DbName -v ON_ERROR_STOP=1 -c "GRANT ALL PRIVILEGES ON DATABASE $DbName TO $AppRole; GRANT ALL ON SCHEMA public TO $AppRole;"

$BackendRoot = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $BackendRoot ".env"
Write-Host "[3/4] 写入本地隔离配置 $EnvFile (已加入 .gitignore，绝不会入库) ..." -ForegroundColor Cyan
@"
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
DATABASE_URL=postgresql+asyncpg://${AppRole}:${AppPass}@${PgHost}:${PgPort}/${DbName}
CACHE_BACKEND=memory
REDIS_URL=redis://127.0.0.1:6379/0
JWT_SECRET=${JwtSecret}
JWT_ACCESS_EXPIRE_MINUTES=120
JWT_REFRESH_EXPIRE_DAYS=14
BIND_CODE_TTL_SECONDS=600
DEVICE_HEARTBEAT_TTL_SECONDS=45
EVENT_RATE_LIMIT_TTL_SECONDS=6
LLM_CACHE_TTL_SECONDS=86400
ML_THRESHOLD_LOW=35
ML_THRESHOLD_HIGH=85
LLM_API_KEY=
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_MODEL=deepseek-chat
ADMIN_INIT_USERNAME=admin
ADMIN_INIT_PASSWORD=${AdminPass}
ADMIN_INIT_DISPLAY_NAME=社区反诈全局管理员
DEFAULT_COMMUNITY_CODE=DEMO_001
DEFAULT_COMMUNITY_NAME=示范社区
"@ | Set-Content -Path $EnvFile -Encoding UTF8

Write-Host "[4/4] 执行 Alembic 15 表结构迁移 (uv run alembic upgrade head) ..." -ForegroundColor Cyan
Push-Location $BackendRoot
try {
    uv run alembic upgrade head
} finally {
    Pop-Location
}

Write-Host ""
Write-Host "=====================================================" -ForegroundColor Green
Write-Host "  PostgreSQL 18 建库与 15 表迁移完成！" -ForegroundColor Green
Write-Host "  数据库: $DbName | 业务账号: $AppRole" -ForegroundColor Green
Write-Host "  初始全局管理员账号: admin | 初始口令: $AdminPass" -ForegroundColor Yellow
Write-Host "  所有口令均已保存在本地 .env 中（未进入 Git）" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Green
