param(
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [switch]$NoBrowser,
    [ValidateRange(1, 180)][int]$StartupTimeoutSeconds = 60
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location -LiteralPath $projectRoot
$hadMode = Test-Path Env:POLICY_AGENT_MODE
$previousMode = $env:POLICY_AGENT_MODE
try {
    # Check the port before installing or building anything.
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    try { $listener.Start() } catch {
        Write-Host "端口 $Port 已被占用；未安装依赖或停止任何进程。请改用 -Port。" -ForegroundColor Yellow
        exit 1
    } finally { $listener.Stop() }

    $python = Get-Command python -ErrorAction SilentlyContinue
    if (-not $python) { Write-Host '找不到 Python。请安装 Python 3.11 及 requirements.txt 中的依赖。' -ForegroundColor Yellow; exit 1 }
    $env:POLICY_AGENT_MODE = 'evidence'
    & $python.Source -c 'import app, uvicorn, pymupdf'
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Python 依赖或本地政策模块不可用。请核对 requirements.txt；本脚本不会联网安装。' -ForegroundColor Yellow
        exit 1
    }

    if (-not (Test-Path -LiteralPath 'intelli-policy/dist/index.html')) {
        $node = Get-Command node -ErrorAction SilentlyContinue
        $npm = Get-Command npm.cmd -ErrorAction SilentlyContinue
        if (-not $node -or -not $npm) { Write-Host '找不到 Node.js 或 npm.cmd；首次构建需要 Node.js 20+。' -ForegroundColor Yellow; exit 1 }
        $major = [int]((& $node.Source --version).TrimStart('v').Split('.')[0])
        if ($major -lt 20) { Write-Host "Node.js $major 不受支持；需要 20+。" -ForegroundColor Yellow; exit 1 }
        Push-Location -LiteralPath 'intelli-policy'
        try {
            if (-not (Test-Path -LiteralPath 'node_modules/.package-lock.json')) {
                Write-Host '仅从本机 npm 缓存安装锁定前端依赖，不联网、不执行安装脚本…'
                npm.cmd ci --offline --ignore-scripts --no-audit --no-fund
                if ($LASTEXITCODE -ne 0) { Write-Host '本机缓存缺少依赖；未联网，服务未启动。' -ForegroundColor Yellow; exit 1 }
            }
            npm.cmd run build
            if ($LASTEXITCODE -ne 0) { Write-Host '前端构建失败，服务未启动。' -ForegroundColor Yellow; exit 1 }
        } finally { Pop-Location }
    }

    # The offline launcher owns exactly its own child; do not delegate the legacy timeout path.
    $logDir = Join-Path $projectRoot 'logs'
    New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    $stdoutLog = Join-Path $logDir 'offline-evidence-startup.log'
    $stderrLog = Join-Path $logDir 'offline-evidence-error.log'
    $url = "http://127.0.0.1:$Port"
    $server = $null
    $ready = $false
    try {
        $server = Start-Process -FilePath $python.Source -ArgumentList @('-u','-m','uvicorn','app:app','--host','127.0.0.1','--port',"$Port") -WorkingDirectory $projectRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
        Write-Host "正在启动离线证据服务… PID $($server.Id)"
        $clock = [System.Diagnostics.Stopwatch]::StartNew()
        while ($clock.Elapsed.TotalSeconds -lt $StartupTimeoutSeconds) {
            if ($server.HasExited) { break }
            try {
                $health = Invoke-RestMethod -Uri "$url/api/health" -TimeoutSec 2
                if ($health.status -eq 'healthy' -and $health.mode -eq 'offline_evidence' -and $health.agent_ready -eq $false -and $health.kb_ready -eq $false -and -not $server.HasExited) {
                    # A foreign localhost listener cannot make this launch appear successful.
                    $ownListener = $false
                    try {
                        $ownListener = [bool](Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $Port -State Listen -ErrorAction Stop | Where-Object { $_.OwningProcess -eq $server.Id })
                    } catch {
                        $pattern = "^\s*TCP\s+127\.0\.0\.1:${Port}\s+0\.0\.0\.0:0\s+\S+\s+$($server.Id)\s*$"
                        $ownListener = [bool](& "$env:SystemRoot\System32\netstat.exe" -ano -p tcp | Where-Object { $_ -match $pattern })
                    }
                    if ($ownListener) { $ready = $true; break }
                }
            } catch { }
            Start-Sleep -Milliseconds 250
        }
        if (-not $ready) { Write-Host "离线证据服务未就绪；将清理本次启动的子进程。日志：$stderrLog" -ForegroundColor Red }
    } finally {
        if (-not $ready -and $null -ne $server -and -not $server.HasExited) {
            try {
                $server.Kill()
                if (-not $server.WaitForExit(5000)) { throw "子进程未退出" }
                Write-Host "已停止本次启动的子进程 PID $($server.Id)。"
            } catch { Write-Host "未能确认本次子进程已退出，需核对 PID $($server.Id)。" -ForegroundColor Red }
        }
    }
    if (-not $ready) { exit 1 }
    Write-Host "服务已启动：$url"
    Write-Host "停止服务：Stop-Process -Id $($server.Id)"
    if (-not $NoBrowser) { try { Start-Process $url } catch { Write-Host "请手动访问 $url" } }
} finally {
    if ($hadMode) { $env:POLICY_AGENT_MODE = $previousMode }
    else { Remove-Item Env:POLICY_AGENT_MODE -ErrorAction SilentlyContinue }
    Pop-Location
}
