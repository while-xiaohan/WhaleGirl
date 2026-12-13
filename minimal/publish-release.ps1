#requires -Version 7.0
<#
.SYNOPSIS
    把「鲸鲸最小安装」上传到 GitLab 的 Generic Package Registry，并创建 Release。

.DESCRIPTION
    需要一个带 api 权限的 Personal Access Token（glpat-...）。
    git 推送用的 OAuth 凭据只有 write_repository，不能调 Release API。

.PARAMETER Token
    GitLab Personal Access Token，scope 勾 api。

.PARAMETER Version
    版本号，默认 4.2.1。

.PARAMETER Installer
    安装包路径，默认 .build\WhaleGirlMin-Setup-<Version>.exe。

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\minimal\publish-release.ps1 -Token "glpat-xxxx"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Token,
    [string]$Version = '4.2.1',
    [string]$Installer = ''
)

$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $PSScriptRoot
$project = '2301762741%2FWhaleGirl'
$packageName = 'whalegirl-min'

if (-not $Installer) {
    $Installer = Join-Path $root ".build\WhaleGirlMin-Setup-$Version.exe"
}

if (-not (Test-Path $Installer)) {
    throw "找不到安装包：$Installer"
}

$fileName = Split-Path -Leaf $Installer
$sizeMb = [math]::Round((Get-Item $Installer).Length / 1MB, 1)
$uploadUrl = "https://gitlab.com/api/v4/projects/$project/packages/generic/$packageName/$Version/$fileName"

Write-Host "==> 上传 $fileName（$sizeMb MB）" -ForegroundColor Cyan
& curl.exe --fail --show-error --progress-bar `
    --header "PRIVATE-TOKEN: $Token" `
    --upload-file $Installer `
    $uploadUrl

if ($LASTEXITCODE -ne 0) {
    throw "上传失败（exit $LASTEXITCODE）。检查 token 是否有 api 权限、项目是否允许 Package Registry。"
}

Write-Host '==> 创建 Release「鲸鲸最小安装」' -ForegroundColor Cyan

$description = @"
## 鲸鲸最小安装 $Version

不含启动器的轻量版：38KB 托盘程序 + 内核 + 微信桥接，内存比原版低约 120MB。

### 安装
- 双击下面的安装包，不需要管理员权限
- 默认装到 ``%LOCALAPPDATA%\Programs\WhaleGirlMin``
- 装完右下角出现托盘图标，自动启动内核和桥接

### 第一次使用
1. 确保这台机器的微信 4.x 已登录
2. 托盘右键 →「打开设置文件」→ 填 ``apiKey``（默认模板是 DeepSeek）
3. 托盘右键 →「重启」

apiKey 留空也能跑，但只用内置台词（演示模式）。

### 注意
- 桥接有全局单实例锁（47821）：**同一台机器不能同时跑正式版和最小版**
- 端口默认 8787，被占会自动退 8788 / 8789
- 详细说明见仓库 ``minimal/README.md``
"@

$payload = @{
    name        = '鲸鲸最小安装'
    tag_name    = "v$Version-min"
    description = $description
    assets      = @{
        links = @(
            @{
                name      = "鲸鲸最小安装 $Version（Windows 安装包，$sizeMb MB）"
                url       = $uploadUrl
                link_type = 'package'
            }
        )
    }
} | ConvertTo-Json -Depth 8

try {
    $release = Invoke-RestMethod -Method Post `
        -Uri "https://gitlab.com/api/v4/projects/$project/releases" `
        -Headers @{ 'PRIVATE-TOKEN' = $Token } `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([System.Text.Encoding]::UTF8.GetBytes($payload)) `
        -TimeoutSec 60

    Write-Host "==> 完成：$($release.name)  tag=$($release.tag_name)" -ForegroundColor Green
    Write-Host "    $($release._links.self)"
}
catch {
    $detail = $_.ErrorDetails.Message
    if ($detail) {
        throw "创建 Release 失败：$detail"
    }
    throw
}
