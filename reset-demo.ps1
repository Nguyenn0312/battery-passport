# Resets the demo: rebuilds the API and interface, wipes Neo4j, reloads the dataset,
# regenerates the QR labels, then checks the result. Run it with reset-demo.bat.
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

function Say($m) { Write-Host ""; Write-Host ">> $m" -ForegroundColor Cyan }
function Fail($m) { Write-Host ""; Write-Host "!! $m" -ForegroundColor Red; Read-Host "Press Enter to close"; exit 1 }
function Wait-Http($url, $seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 -Uri $url; if ($r.StatusCode -eq 200) { return $true } } catch { }
        Start-Sleep -Seconds 3
    }
    return $false
}

Say "Checking Docker Desktop"
docker version --format "{{.Server.Version}}" *> $null
if ($LASTEXITCODE -ne 0) { Fail "Docker Desktop is not running. Start it, then run this script again." }

Say "Rebuilding the API and the interface with the latest code and data"
docker compose up -d --build backend frontend
if ($LASTEXITCODE -ne 0) { Fail "docker compose failed. Scroll up for the error." }
if (-not (Wait-Http "http://localhost:3000/api/health" 300)) { Fail "The app did not become healthy. Check: docker compose logs backend" }

Say "Wiping Neo4j and reloading the dataset"
docker compose exec -T backend python -m app.seed --reset
if ($LASTEXITCODE -ne 0) { Fail "The reset failed (see the error above). Send this window to the team." }

Say "Regenerating the QR labels"
try {
    $login = Invoke-RestMethod -Method Post -Uri "http://localhost:3000/api/auth/login" -ContentType "application/json" `
        -Body '{"email":"owner@voltara.example","password":"demo1234"}'
    $h = @{ Authorization = "Bearer $($login.token)" }
    Invoke-WebRequest -UseBasicParsing -Method Post -Uri "http://localhost:3000/api/passports/qr/batch" -Headers $h -OutFile "qr_labels.pdf" | Out-Null
    $rows = Invoke-RestMethod -Uri "http://localhost:3000/api/batteries" -Headers $h
} catch { Fail "Could not reach the API after the reset: $_" }

$inService = @($rows | Where-Object { $_.stage -eq "IN_SERVICE" }).Count
$atCentre = @($rows | Where-Object { $_.stage -eq "AT_CENTRE" }).Count
$decided = @($rows | Where-Object { $_.decision }).Count
Write-Host ""
Write-Host "==============================================================" -ForegroundColor Green
Write-Host " Reset done: $($rows.Count) batteries" -ForegroundColor Green
Write-Host "   $inService in service (BP-0001 to BP-0004, BP-0013 to BP-0020)" -ForegroundColor Green
Write-Host "   $atCentre Waste at the sorting centre (BP-0005 to BP-0012), $decided decisions" -ForegroundColor Green
Write-Host " qr_labels.pdf regenerated. Reload the page in your browser." -ForegroundColor Green
Write-Host "==============================================================" -ForegroundColor Green
if ($rows.Count -ne 20 -or $inService -ne 12 -or $decided -ne 0) {
    Write-Host "!! The numbers are not the expected 20 / 12 / 0. Send this window to the team." -ForegroundColor Yellow
}
Read-Host "Press Enter to close"
