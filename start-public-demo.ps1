# Starts the Battery Passport PoC and publishes it through a Cloudflare Quick Tunnel.
# Run it with start-public-demo.bat (double-click). Stop everything with stop-public-demo.bat.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Say($m) { Write-Host ""; Write-Host ">> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host ""; Write-Host "!! $m" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Wait-Http($url, $seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 -Uri $url
            if ($r.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Seconds 3
    }
    return $false
}
function Set-EnvValue($key, $value) {
    $lines = @()
    if (Test-Path .env) { $lines = @(Get-Content .env) }
    $found = $false
    $out = foreach ($l in $lines) {
        if ($l -match "^$key=") { $found = $true; "$key=$value" } else { $l }
    }
    if (-not $found) { $out = @($out) + "$key=$value" }
    Set-Content -Path .env -Value $out -Encoding ASCII
}
function Get-EnvValue($key) {
    if (-not (Test-Path .env)) { return "" }
    $m = Select-String -Path .env -Pattern "^$key=(.*)$" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value } else { return "" }
}

Say "Checking Docker Desktop"
docker version --format "{{.Server.Version}}" *> $null
if ($LASTEXITCODE -ne 0) { Fail "Docker Desktop is not running (or not installed). Start Docker Desktop, wait until it says 'Engine running', then run this script again." }

Say "Preparing .env for a public demo"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Set-EnvValue "ALLOW_RESET" "false"
$secret = Get-EnvValue "JWT_SECRET"
if (-not $secret -or $secret -eq "change-me-in-production-please") {
    Set-EnvValue "JWT_SECRET" ([guid]::NewGuid().ToString("N") + [guid]::NewGuid().ToString("N"))
}

Say "Building and starting Neo4j, the API and the interface (the first build takes a few minutes)"
docker compose up -d --build neo4j backend frontend
if ($LASTEXITCODE -ne 0) { Fail "docker compose failed. Scroll up for the error." }
if (-not (Wait-Http "http://localhost:3000/api/health" 300)) { Fail "The app did not become healthy. Check: docker compose logs backend" }

Say "Opening the Cloudflare Quick Tunnel"
docker compose --profile cloudflare up -d --force-recreate cloudflared
if ($LASTEXITCODE -ne 0) { Fail "Could not start cloudflared." }
$url = $null
$deadline = (Get-Date).AddSeconds(90)
while (-not $url -and (Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    $logs = (docker compose --profile cloudflare logs --no-log-prefix cloudflared 2>&1 | Out-String)
    $m = [regex]::Matches($logs, "https://[a-z0-9-]+\.trycloudflare\.com")
    if ($m.Count -gt 0) { $url = $m[$m.Count - 1].Value }
}
if (-not $url) { Fail "No tunnel URL found. Check: docker compose --profile cloudflare logs cloudflared" }

Say "Pointing the QR codes to $url"
Set-EnvValue "PUBLIC_BASE_URL" $url
docker compose up -d backend
if (-not (Wait-Http "http://localhost:3000/api/health" 120)) { Fail "The API did not restart. Check: docker compose logs backend" }

Say "Regenerating the QR label sheet"
try {
    $login = Invoke-RestMethod -Method Post -Uri "http://localhost:3000/api/auth/login" -ContentType "application/json" `
        -Body '{"email":"owner@voltara.example","password":"demo1234"}'
    Invoke-WebRequest -UseBasicParsing -Method Post -Uri "http://localhost:3000/api/passports/qr/batch" `
        -Headers @{ Authorization = "Bearer $($login.token)" } -OutFile "qr_labels.pdf" | Out-Null
    Write-Host "   qr_labels.pdf saved in $PSScriptRoot"
} catch { Write-Host "   Could not regenerate the labels: $_" -ForegroundColor Yellow }

Say "Waiting for the public URL to answer"
if (-not (Wait-Http "$url/api/health" 60)) { Write-Host "   The tunnel is still warming up, try the link in a few seconds." -ForegroundColor Yellow }

try { Set-Clipboard -Value $url } catch { }
Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " Public link (copied to the clipboard):" -ForegroundColor Green
Write-Host "   $url" -ForegroundColor Green
Write-Host " Test accounts: see the login page, password demo1234" -ForegroundColor Green
Write-Host " Keep this computer and Docker Desktop running while people use it." -ForegroundColor Green
Write-Host " Stop: stop-public-demo.bat" -ForegroundColor Green
Write-Host "==============================================================" -ForegroundColor Green
Set-Content -Path "PUBLIC_URL.txt" -Value $url -Encoding ASCII
Start-Process $url
Read-Host "Press Enter to close this window (the app keeps running)"
