#requires -Version 7.0
<#
.SYNOPSIS
    构建「鲸鲸最小安装」单文件安装包。

.DESCRIPTION
    只用系统自带工具：csc 编译、System.IO.Compression 压缩、文件拼接。
    产物结构：[Setup.exe][payload.zip][8 字节长度]

.PARAMETER RuntimeSource
    runtime 目录来源（node.exe + python）。默认先找仓库内 runtime，再找 ..\WhaleGirl\runtime。

.PARAMETER Version
    写进文件名和安装器显示的版本号。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\minimal\build.ps1
#>
[CmdletBinding()]
param(
    [string]$RuntimeSource = '',
    [string]$Version = '4.2.1'
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$minimal = $PSScriptRoot
$build = Join-Path $root '.build'
$staging = Join-Path $build 'staging'
$zipPath = Join-Path $build 'payload.zip'
$outExe = Join-Path $build "WhaleGirlMin-Setup-$Version.exe"

$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path $csc)) {
    throw "找不到 csc.exe：$csc"
}

function Write-Step([string]$text) {
    Write-Host "==> $text" -ForegroundColor Cyan
}

# ---------- 1. 找 runtime ----------
if (-not $RuntimeSource) {
    $candidates = @(
        (Join-Path $root 'runtime'),
        (Join-Path (Split-Path -Parent $root) 'WhaleGirl\runtime')
    )
    $RuntimeSource = $candidates | Where-Object { Test-Path (Join-Path $_ 'node.exe') } | Select-Object -First 1
}

if (-not $RuntimeSource -or -not (Test-Path (Join-Path $RuntimeSource 'node.exe'))) {
    throw '找不到 runtime（需要 node.exe 和 python\python.exe）。用 -RuntimeSource 指定正式版目录下的 runtime。'
}

Write-Step "runtime 来源：$RuntimeSource"

# ---------- 2. 图标 ----------
$ico = Join-Path $minimal 'whale.ico'
if (-not (Test-Path $ico)) {
    Write-Step '生成图标'
    $py = Join-Path $RuntimeSource 'python\python.exe'
    Push-Location $minimal
    try { & $py 'make_icon.py' } finally { Pop-Location }
}

if (-not (Test-Path $ico)) {
    throw '缺少 whale.ico，且自动生成失败。'
}

# ---------- 3. 编译托盘 ----------
Write-Step '编译 WhaleTray.exe'
& $csc /nologo /target:winexe "/out:$minimal\WhaleTray.exe" "/win32icon:$ico" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll /optimize+ "$minimal\WhaleTray.cs"
if ($LASTEXITCODE -ne 0) { throw 'WhaleTray 编译失败' }

# ---------- 4. 编译安装器 ----------
Write-Step '编译 Setup.exe'
& $csc /nologo /target:winexe "/out:$minimal\Setup.exe" "/win32icon:$ico" `
    /r:System.Windows.Forms.dll /r:System.Drawing.dll `
    /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll `
    /optimize+ "$minimal\Setup.cs"
if ($LASTEXITCODE -ne 0) { throw 'Setup 编译失败' }

# ---------- 5. 组装 staging ----------
Write-Step '组装 staging'
if (Test-Path $staging) { Remove-Item $staging -Recurse -Force }
New-Item -ItemType Directory -Force -Path $staging, (Join-Path $staging 'data'), (Join-Path $staging 'minimal') | Out-Null

foreach ($item in 'src', 'bridge', 'examples', 'config', 'assets', 'docs', 'tools', 'patches') {
    $src = Join-Path $root $item
    if (Test-Path $src) {
        Copy-Item -LiteralPath $src -Destination $staging -Recurse -Force
    }
}

foreach ($file in 'server.js', 'package.json', 'LICENSE') {
    $src = Join-Path $root $file
    if (Test-Path $src) {
        Copy-Item -LiteralPath $src -Destination $staging -Force
    }
}

Copy-Item -LiteralPath (Join-Path $minimal 'WhaleTray.exe') -Destination (Join-Path $staging 'WhaleTray.exe') -Force
Copy-Item -LiteralPath $ico -Destination (Join-Path $staging 'whale.ico') -Force
Copy-Item -LiteralPath $ico -Destination (Join-Path $staging 'minimal\whale.ico') -Force

Write-Step '复制 runtime（约 450MB）'
& robocopy $RuntimeSource (Join-Path $staging 'runtime') /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 | Out-Null
if ($LASTEXITCODE -gt 3) { throw "robocopy 失败：exit $LASTEXITCODE" }

# ---------- 6. 压缩 ----------
Write-Step '压缩 payload.zip'
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$sw = [System.Diagnostics.Stopwatch]::StartNew()
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $staging, $zipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)
$sw.Stop()
Write-Host ("    zip {0:N0} MB，{1:N0} 秒" -f ((Get-Item $zipPath).Length / 1MB), $sw.Elapsed.TotalSeconds)

# ---------- 7. 合并 ----------
Write-Step '合并单文件安装包'
if (Test-Path $outExe) { Remove-Item $outExe -Force }

$dest = [System.IO.File]::Create($outExe)
try {
    $s = [System.IO.File]::OpenRead((Join-Path $minimal 'Setup.exe'))
    try { $s.CopyTo($dest) } finally { $s.Close() }

    $s = [System.IO.File]::OpenRead($zipPath)
    try { $s.CopyTo($dest) } finally { $s.Close() }

    $lenBytes = [BitConverter]::GetBytes([Int64](Get-Item $zipPath).Length)
    $dest.Write($lenBytes, 0, 8)
}
finally {
    $dest.Close()
}

# ---------- 8. 校验 ----------
Write-Step '校验结构'
$fs = [System.IO.File]::OpenRead($outExe)
try {
    $total = $fs.Length
    $fs.Seek(-8, [System.IO.SeekOrigin]::End) | Out-Null
    $buf = New-Object byte[] 8
    $fs.Read($buf, 0, 8) | Out-Null
    $zipLen = [BitConverter]::ToInt64($buf, 0)
    $start = $total - 8 - $zipLen

    $fs.Seek(0, [System.IO.SeekOrigin]::Begin) | Out-Null
    $mz = New-Object byte[] 2
    $fs.Read($mz, 0, 2) | Out-Null

    $fs.Seek($start, [System.IO.SeekOrigin]::Begin) | Out-Null
    $pk = New-Object byte[] 4
    $fs.Read($pk, 0, 4) | Out-Null

    $okExe = [char]$mz[0] -eq 'M' -and [char]$mz[1] -eq 'Z'
    $okZip = $pk[0] -eq 0x50 -and $pk[1] -eq 0x4B

    Write-Host ("    总长 {0:N0}  zip {1:N0}  偏移 {2:N0}  EXE={3}  ZIP={4}" -f $total, $zipLen, $start, $okExe, $okZip)

    if (-not ($okExe -and $okZip)) { throw '安装包结构校验失败' }
}
finally {
    $fs.Close()
}

Write-Step "完成：$outExe （{0:N1} MB）" -f ((Get-Item $outExe).Length / 1MB)
