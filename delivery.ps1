param([ValidateSet('start','stop','health')][string]$Action='start',[ValidateRange(1024,65535)][int]$Port=8103,[switch]$NoBrowser,[ValidateRange(1,180)][int]$TimeoutSeconds=40)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $MyInvocation.MyCommand.Path
$stateDir=Join-Path $root 'logs'
$state=Join-Path $stateDir 'delivery-demo-owner.json'
$runner=Join-Path $root 'scripts\delivery_demo_server.py'
function Read-Owned {
 if (!(Test-Path -LiteralPath $state)) {return $null}
 $s=Get-Content -LiteralPath $state -Raw | ConvertFrom-Json
 if ($s.root -ne $root -or $s.token -notmatch '^[0-9a-f]{32}$' -or [int]$s.pid -le 0) {throw 'Owner state invalid. No process touched.'}
 $p=Get-Process -Id ([int]$s.pid) -ErrorAction SilentlyContinue
 if(!$p){return $null}
 $cmd=(Get-CimInstance Win32_Process -Filter ("ProcessId="+[int]$s.pid)).CommandLine
 if ($p.StartTime.ToUniversalTime().Ticks.ToString() -ne $s.started -or !$cmd -or !$cmd.Contains($runner) -or !$cmd.Contains($s.token)) {throw 'PID ownership mismatch. No process touched.'}
 return @{process=$p;record=$s}
}
function Free-Port([int]$p) {
 $s=[System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback,$p)
 try{$s.Start();return $true}catch{return $false}finally{$s.Stop()}
}
function Own-Listener([int]$p,[int]$id){
 $pattern="^\s*TCP\s+127\.0\.0\.1:${p}\s+0\.0\.0\.0:0\s+\S+\s+$id\s*$"
 return [bool](& "$env:SystemRoot\System32\netstat.exe" -ano -p tcp | Where-Object {$_ -match $pattern})
}
Push-Location -LiteralPath $root
try{
 $owned=Read-Owned
 if($Action -eq 'stop'){
  if(!$owned){Write-Host 'No active owned demo.';exit 0}
  $owned.process.Kill();if(!$owned.process.WaitForExit(5000)){throw 'Owned process did not exit'}
  Remove-Item -LiteralPath $state -Force
  Write-Host "Stopped owned PID $($owned.record.pid).";exit 0
 }
 if($Action -eq 'health'){
  if(!$owned){Write-Host 'No active owned demo.';exit 1}
  $p=[int]$owned.record.port
  if(!(Own-Listener $p $owned.process.Id)){throw 'Owner is not listening'}
  $h=Invoke-RestMethod "http://127.0.0.1:$p/api/health" -TimeoutSec 3
  $h | ConvertTo-Json -Depth 6
  if($h.status -ne 'healthy' -or $h.assistance.state -ne 'mock_ready' -or $h.assistance.external_connection_verified){exit 1}
  Write-Host "http://127.0.0.1:$p/ (PID $($owned.process.Id))";exit 0
 }
 if($owned){Write-Host "Already running: http://127.0.0.1:$($owned.record.port)/. Use health.cmd or stop.cmd.";exit 0}
 if(!(Free-Port $Port)){
  $candidate=8113..8123|Where-Object {Free-Port $_}|Select-Object -First 1
  if(!$candidate){throw 'Requested and alternate ports occupied; use -Port. No process touched.'}
  Write-Host "Requested port $Port occupied; using $candidate without stopping anyone."; $Port=$candidate
 }
 $python=Get-Command python.exe -ErrorAction Stop
 # Only local, already installed dependencies: no pip call.
 & $python.Source -B -c 'import uvicorn,fastapi,pymupdf'
 if($LASTEXITCODE){throw 'Install documented Python dependencies first; no automatic network install.'}
 if(!(Test-Path -LiteralPath 'intelli-policy/dist/index.html')){
  $node=Get-Command node.exe -ErrorAction Stop
  $npmcli=Join-Path (Split-Path -Parent $node.Source) 'node_modules\npm\bin\npm-cli.js'
  Push-Location -LiteralPath 'intelli-policy'
  try{
   if(!(Test-Path -LiteralPath 'node_modules/vite/bin/vite.js')){
    if(!(Test-Path -LiteralPath $npmcli)){throw 'npm CLI missing; install dependencies before offline demo'}
    & $node.Source $npmcli ci --offline --ignore-scripts --no-audit --no-fund
    if($LASTEXITCODE){throw 'Offline npm cache incomplete; no network was requested. Prepare dependencies separately.'}
   }
   & $node.Source .\node_modules\vite\bin\vite.js build
   if($LASTEXITCODE){throw 'Frontend build failed'}
  }finally{Pop-Location}
 }
 New-Item -ItemType Directory -Path $stateDir -Force|Out-Null
 $token=[Guid]::NewGuid().ToString('N')
 $server=$null;$ready=$false
 try{
  $server=Start-Process -FilePath $python.Source -ArgumentList @('-B','-u',('"' + $runner + '"'),"$Port",$token) -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $stateDir "delivery-$token.out.log") -RedirectStandardError (Join-Path $stateDir "delivery-$token.err.log")
  $clock=[System.Diagnostics.Stopwatch]::StartNew()
  while($clock.Elapsed.TotalSeconds -lt $TimeoutSeconds -and !$server.HasExited){
   try{
    $h=Invoke-RestMethod "http://127.0.0.1:$Port/api/health" -TimeoutSec 2
    if($h.status -eq 'healthy' -and $h.assistance.state -eq 'mock_ready' -and !$h.assistance.external_connection_verified -and (Own-Listener $Port $server.Id)){
     $obj=@{root=$root;pid=$server.Id;port=$Port;token=$token;started=$server.StartTime.ToUniversalTime().Ticks.ToString()}
     $obj | ConvertTo-Json | Set-Content -LiteralPath $state -Encoding UTF8
     $ready=$true;break
    }
   }catch{}
   Start-Sleep -Milliseconds 250
  }
  if(!$ready){throw 'Demo startup failed; see logs. Own process cleaned up.'}
 }finally{if(!$ready -and $server -and !$server.HasExited){$server.Kill();$server.WaitForExit(5000)|Out-Null}}
 Write-Host "Running local synthetic mock: http://127.0.0.1:$Port/ PID $($server.Id)"
 if(!$NoBrowser){Start-Process "http://127.0.0.1:$Port/"}
}finally{Pop-Location}
