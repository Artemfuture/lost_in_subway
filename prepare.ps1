$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$envPath = Join-Path $PSScriptRoot '.env'
function New-LocalSecret {
    $randomBytes = New-Object byte[] 24
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($randomBytes) } finally { $generator.Dispose() }
    return [BitConverter]::ToString($randomBytes).Replace('-', '').ToLowerInvariant()
}
if (-not (Test-Path -LiteralPath $envPath)) {
    $dbSecret = New-LocalSecret
    $brokerSecret = New-LocalSecret
    @("DB_PASSWORD=$dbSecret", "BROKER_PASSWORD=$brokerSecret", 'DEMO_PASSWORD=metro-demo-2026', 'MODEL_REVISION=614241f622f53c4eeff9890bdc4f31cfecc418b3') | Set-Content -LiteralPath $envPath -Encoding utf8
    Write-Output 'Created .env with random infrastructure passwords. Local demo login password: metro-demo-2026'
}
foreach ($serviceName in @('api', 'passenger', 'staff')) {
    docker compose build $serviceName
    if ($LASTEXITCODE -ne 0) { throw "Build failed: $serviceName" }
}
docker compose up --no-build -d
if ($LASTEXITCODE -ne 0) { throw 'Compose start failed; inspect docker compose logs' }
Write-Output 'Passenger: http://localhost:18090  Staff: http://localhost:18091'
