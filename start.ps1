param(
    [int]$Port = 8000,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $ProjectRoot

if (-not (Test-Path -LiteralPath '.env')) {
    Write-Host '缺少 .env。请复制 .env.example 为 .env，并填写 DEEPSEEK_API_KEY。' -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path -LiteralPath 'intelli-policy/dist/index.html')) {
    Write-Host '前端构建文件不存在，正在构建前端…'
    Push-Location 'intelli-policy'
    try { npm.cmd run build } finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
try {
    $listener.Start()
    $listener.Stop()
} catch {
    $listener.Stop()
    Write-Host "端口 $Port 已被占用，请关闭已有服务或改用 -Port 指定端口。" -ForegroundColor Yellow
    exit 1
}

$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) {
    Write-Host '找不到 Python。请先安装 Python 3.11 并安装 requirements.txt 中的依赖。' -ForegroundColor Yellow
    exit 1
}

$logDir = Join-Path $ProjectRoot 'logs'
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$stdoutLog = Join-Path $logDir 'server-startup.log'
$stderrLog = Join-Path $logDir 'server-error.log'
$server = Start-Process -FilePath $python.Source -ArgumentList @('-u', '-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', "$Port") -WorkingDirectory $ProjectRoot -PassThru -WindowStyle Minimized -RedirectStandardOutput $stdoutLog -RedirectStandardError $stderrLog
$url = "http://127.0.0.1:$Port"
Write-Host "正在启动问政济南… PID $($server.Id)"

$ready = $false
for ($attempt = 0; $attempt -lt 90; $attempt++) {
    if ($server.HasExited) {
        Write-Host "服务进程已退出。启动日志：$stderrLog" -ForegroundColor Red
        Get-Content -LiteralPath $stderrLog -Tail 30 -ErrorAction SilentlyContinue
        exit 1
    }
    try {
        $response = Invoke-WebRequest -Uri "$url/api/health" -TimeoutSec 2 -UseBasicParsing
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Seconds 2 }
}

if (-not $ready) {
    Write-Host "服务尚未就绪。日志位置：$stdoutLog；错误日志：$stderrLog" -ForegroundColor Yellow
    Get-Content -LiteralPath $stderrLog -Tail 30 -ErrorAction SilentlyContinue
    Get-Content -LiteralPath $stdoutLog -Tail 30 -ErrorAction SilentlyContinue
    exit 1
}

Write-Host "服务已启动：$url"
Write-Host "停止服务：Stop-Process -Id $($server.Id)"
if (-not $NoBrowser) { Start-Process $url }
