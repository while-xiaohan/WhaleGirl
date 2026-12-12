$ErrorActionPreference = 'Stop'
$root = 'E:\AI\WhaleGirl'

# 只杀正在跑的微信桥，不动 WhaleLauncher / Node 服务
$bridges = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'bridge\\__main__\.py' }
foreach ($b in $bridges) {
    & taskkill.exe /PID $b.ProcessId /T /F 2>$null | Out-Null
}
Start-Sleep -Seconds 2

# 以管理员身份启动桥，语音工作进程才能跟着继承管理员权限
$py = Join-Path $root 'runtime\python\python.exe'
$out = Join-Path $root 'data\_bridge-admin.out'
$err = Join-Path $root 'data\_bridge-admin.err'
$p = Start-Process -FilePath $py -ArgumentList 'bridge\__main__.py' -WorkingDirectory $root `
    -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
$p.Id | Set-Content (Join-Path $root 'data\bridge-admin.pid') -Encoding ASCII
Start-Sleep -Seconds 3
Get-Content (Join-Path $root 'data\bridge-ready.json') -Raw
