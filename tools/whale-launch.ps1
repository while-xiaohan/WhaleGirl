﻿# 鲸鲸启动器入口：点「鲸鲸」时先把托盘图标挂上，再打开启动器
# 效果和正常程序一致——程序起来，通知区就有图标；程序全退出，图标跟着消失
# 快捷方式指向本脚本：powershell.exe -STA -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File whale-launch.ps1

$ErrorActionPreference = 'SilentlyContinue'
$Root = 'E:\AI\WhaleGirl'
$Exe  = Join-Path $Root 'WhaleLauncher.exe'
$Tray = Join-Path $Root 'tools\whale-tray.ps1'

Add-Type -Namespace Wing -Name Api -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int c);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);
'@

# 1. 托盘没在跑就挂上（脚本内部有单实例保护，重复起会自己退出）
$trayProcs = @(Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -like '*whale-tray.ps1*' })
if ($trayProcs.Count -eq 0) {
  Start-Process -FilePath 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' `
    -ArgumentList '-STA','-NoProfile','-ExecutionPolicy','Bypass','-WindowStyle','Hidden','-File',('"' + $Tray + '"') `
    -WindowStyle Hidden
  Start-Sleep -Milliseconds 600
}

# 2. 启动器开着就拉到前台，没开就启动
$win = Get-Process -Name WhaleLauncher | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if ($win) {
  [Wing.Api]::ShowWindow($win.MainWindowHandle, 9) | Out-Null
  [Wing.Api]::SetForegroundWindow($win.MainWindowHandle) | Out-Null
} else {
  # 进程在但没窗口（后台驻留）时，再拉一次启动器，让它自己激活已有实例
  Start-Process -FilePath $Exe -WorkingDirectory $Root
}
