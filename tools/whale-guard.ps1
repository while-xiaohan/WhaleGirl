# 鲸鲸托盘兜底：只要鲸鲸在跑、托盘图标却不在，就把图标补上
# 由计划任务每分钟跑一次，跑完即退出，不常驻、不占内存
$ErrorActionPreference = 'SilentlyContinue'

$Root = 'E:\AI\WhaleGirl'
$Tray = Join-Path $Root 'tools\whale-tray.ps1'

# 托盘已在跑就不管
$trayProcs = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*whale-tray.ps1*' })
if ($trayProcs.Count -gt 0) { exit }

# 鲸鲸是否在跑：启动器 / 内核 / 桥接 任一存在即算
$running = $false
if (@(Get-Process -Name WhaleLauncher -ErrorAction SilentlyContinue).Count -gt 0) { $running = $true }
if (-not $running) {
  if (@(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -like '*server.js*' }).Count -gt 0) { $running = $true }
}
if (-not $running) {
  if (@(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*wechatauto_bridge*' }).Count -gt 0) { $running = $true }
}

if (-not $running) { exit }

# 用户主动"只关图标"过，且这一套鲸鲸没重启过：尊重选择，不补图标
$MuteF = Join-Path $Root 'data\tray-muted.json'
if (Test-Path $MuteF) {
  $sig = @()
  $l = @(Get-Process -Name WhaleLauncher -ErrorAction SilentlyContinue) | Select-Object -First 1
  if ($l) { $sig += ('L' + $l.StartTime.ToString('yyyyMMddHHmmss')) }
  $k = @(Get-CimInstance Win32_Process -Filter "Name='node.exe'" | Where-Object { $_.CommandLine -like '*server.js*' }) | Select-Object -First 1
  if ($k) { $sig += ('K' + $k.CreationDate.ToString('yyyyMMddHHmmss')) }
  $b = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*wechatauto_bridge*' }) | Select-Object -First 1
  if ($b) { $sig += ('B' + $b.CreationDate.ToString('yyyyMMddHHmmss')) }
  $cur = ($sig -join '_')
  $mutedSig = $null
  try { $mutedSig = (Get-Content $MuteF -Raw -Encoding UTF8 | ConvertFrom-Json).sig } catch { }
  if ($mutedSig -eq $cur -and $cur) { exit }
}

Start-Process -FilePath 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' `
  -ArgumentList '-STA','-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',('"' + $Tray + '"') `
  -WindowStyle Hidden

try {
  ('{0} 兜底：鲸鲸在跑但托盘不在，已补起图标' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) |
    Add-Content -LiteralPath (Join-Path $Root 'data\tray.log') -Encoding UTF8
} catch { }