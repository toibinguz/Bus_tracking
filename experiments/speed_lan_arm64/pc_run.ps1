# Quan ly cum PC va theo doi thu dong su kien realtime tu cac node Android.
# Cach dung:
#   .\experiments\speed_lan_arm64\pc_run.ps1 start [-Mode solo|pc-a|pc-b] [-NoWatch]
#   .\experiments\speed_lan_arm64\pc_run.ps1 provision
#   .\experiments\speed_lan_arm64\pc_run.ps1 status [-Mode solo|pc-a|pc-b]
#   .\experiments\speed_lan_arm64\pc_run.ps1 watch
#   .\experiments\speed_lan_arm64\pc_run.ps1 stop [-Mode solo|pc-a|pc-b]
param(
    [ValidateSet("start", "stop", "status", "watch", "provision")][string]$Action = "start",
    [ValidateSet("solo", "pc-a", "pc-b")][string]$Mode = "solo",
    [int]$EventPort = 9091,
    [switch]$NoWatch
)

$ErrorActionPreference = "Stop"

$ExpDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ExpDir "..\..")).Path
$EnvFile = Join-Path $ExpDir ".env"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Thieu $EnvFile. Hay copy experiments\speed_lan_arm64\env.example thanh .env va dien IP LAN + mat khau."
    exit 1
}

$EnvMap = @{}
Get-Content $EnvFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $k, $v = $line.Split("=", 2)
        $EnvMap[$k.Trim()] = $v.Trim()
    }
}

$ComposeMap = @{
    "solo" = (Join-Path $ExpDir "compose.pc-solo.yml")
    "pc-a" = (Join-Path $ExpDir "compose.pc-a.yml")
    "pc-b" = (Join-Path $ExpDir "compose.pc-b.yml")
}
$ComposeFile = $ComposeMap[$Mode]
$PcBIp = if ($EnvMap["PC_B_IP"]) { $EnvMap["PC_B_IP"] } else { "127.0.0.1" }
$PyExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $PyExe)) {
    $PyExe = "python"
}

function Invoke-Watch {
    Write-Host ""
    Write-Host "============================================================"
    Write-Host "[PC WATCH] Dang lang nghe phan hoi Android tai http://0.0.0.0:$EventPort/event"
    Write-Host "           va kiem tra http://${PcBIp}:8000/api/health moi 10s."
    Write-Host "Luu y: Ctrl+C chi tat man hinh theo doi nay, KHONG dung container PC."
    Write-Host "============================================================"

    & $PyExe -c @"
import datetime, json, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

health_url = 'http://${PcBIp}:8000/api/health'

class EventHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path.split('?', 1)[0] != '/event':
            self.send_response(404)
            self.end_headers()
            return
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(min(length, 65536))
        try:
            payload = json.loads(raw.decode('utf-8', errors='replace') or '{}')
        except Exception:
            payload = {'message': raw.decode('utf-8', errors='replace')}
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        node = payload.get('node', 'android')
        ev = payload.get('event', 'info')
        lvl = payload.get('level', 'INFO')
        msg = payload.get('message', '')
        print(f'[{ts}][ANDROID {node}][{ev}][{lvl}] {msg}', flush=True)
        body = b'{"ok":true}\n'
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return

def poll_health():
    while True:
        ts = datetime.datetime.now().strftime('%H:%M:%S')
        try:
            data = json.loads(urllib.request.urlopen(health_url, timeout=3.0).read())
            p = data.get('poller') or {}
            b = (p.get('backend_status') or {}).get('state')
            ws = []
            for wid, info in sorted((p.get('workers') or {}).items()):
                ws.append(f\"{wid}:live={info.get('live')}/st={info.get('status')}/cyc={info.get('cycle_count')}\")
            w_str = ', '.join(ws) if ws else 'none'
            print(f\"[{ts}][CLUSTER] status={data.get('status')} backend={b} workers=[{w_str}]\", flush=True)
        except Exception as exc:
            print(f'[{ts}][CLUSTER] Serving unreachable ({type(exc).__name__})', flush=True)
        time.sleep(10)

threading.Thread(target=poll_health, daemon=True).start()
srv = ThreadingHTTPServer(('0.0.0.0', $EventPort), EventHandler)
try:
    srv.serve_forever()
except KeyboardInterrupt:
    print('\nDa thoat man hinh theo doi (cac container PC van dang chay).', flush=True)
"@
}

function Invoke-Status {
    docker compose --env-file $EnvFile -f $ComposeFile ps
    Write-Host ""
    Write-Host "=== Serving Health (http://${PcBIp}:8000/api/health) ==="
    & $PyExe -c @"
import json, urllib.request
try:
    h = json.loads(urllib.request.urlopen('http://${PcBIp}:8000/api/health', timeout=3.0).read())
    p = h.get('poller') or {}
    print('status:', h.get('status'), '| model_available:', h.get('model_available'), '| backend:', (p.get('backend_status') or {}).get('state'))
    for wid, info in sorted((p.get('workers') or {}).items()):
        print(f\"  {wid}: live={info.get('live')} status={info.get('status')} cycle={info.get('cycle_count')} busmap_ok={(info.get('counts') or {}).get('busmap_ok')}\")
except Exception as exc:
    print('Serving unreachable:', exc)
"@
}

switch ($Action) {
    "start" {
        Write-Host "[PC START] Mode=$Mode ($ComposeFile)"
        docker compose --env-file $EnvFile -f $ComposeFile up -d
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        docker compose --env-file $EnvFile -f $ComposeFile ps
        if (-not $NoWatch) {
            Invoke-Watch
        }
    }
    "stop" {
        Write-Host "[PC STOP] Mode=$Mode ($ComposeFile)"
        docker compose --env-file $EnvFile -f $ComposeFile down
        exit $LASTEXITCODE
    }
    "status" {
        Invoke-Status
    }
    "watch" {
        Invoke-Watch
    }
    "provision" {
        Write-Host "[PROVISION] Dang tao/kiem tra 3 kho JetStream (--require-all-replicas)..."
        $env:SPEED_NATS_URLS = $EnvMap["SPEED_NATS_URLS"]
        $env:SPEED_NATS_USER = $EnvMap["SPEED_NATS_PROVISION_USER"]
        $env:SPEED_NATS_PASSWORD = $EnvMap["SPEED_NATS_PROVISION_PASSWORD"]
        Push-Location $RepoRoot
        try {
            & $PyExe infra\speed\provision_speed_nats.py --require-all-replicas
            exit $LASTEXITCODE
        }
        finally {
            Pop-Location
        }
    }
}
