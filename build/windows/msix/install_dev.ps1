#Requires -Version 5.1
#Requires -RunAsAdministrator
<#
.SYNOPSIS
    把 EtymologyRAG 的 MSIX 包装到本机（自签证书场景）。

.DESCRIPTION
    为什么要一个脚本、而不是双击 .msix：
      MSIX 包**必须**带签名才能装，而自签证书的根不在 Windows 的受信任列表里，
      双击只会得到「此应用包未受信任」。这个脚本做两件事：
        1) 把自签证书的**公钥**装进「本地计算机 → 受信任人」（TrustedPeople）；
        2) 用 Add-AppxPackage 安装包。
    第 1 步需要管理员：受信任人库是机器级的，普通用户写不进去。

    正式版（用 ¥600 代码签名证书签的包）**不需要**这个脚本 ——
    那种证书的根由 CA 预置在系统里，双击就能装。

.PARAMETER Package
    .msix 路径。默认取 build\windows\_out\msix 下最新的那个。

.PARAMETER Cert
    .cer 路径（DER 公钥）。默认取 build\windows\_work\msix\devcert 下的自签证书。

.EXAMPLE
    # 在本仓库根目录，以管理员身份打开 PowerShell：
    powershell -ExecutionPolicy Bypass -File build\windows\msix\install_dev.ps1

.EXAMPLE
    # 装完卸载
    Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage
#>
[CmdletBinding()]
param(
    [string]$Package,
    [string]$Cert
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path

if (-not $Package) {
    $dir = Join-Path $repo 'build\windows\_out\msix'
    $latest = Get-ChildItem -Path $dir -Filter *.msix -ErrorAction SilentlyContinue |
              Where-Object { $_.Name -notlike '*-unsigned*' } |
              Sort-Object LastWriteTime -Descending |
              Select-Object -First 1
    if (-not $latest) {
        throw "在 $dir 里找不到已签名的 .msix。先跑：python build\windows\make_msix.py --dev-cert"
    }
    $Package = $latest.FullName
}

if (-not $Cert) {
    $devdir = Join-Path $repo 'build\windows\_work\msix\devcert'
    $c = Get-ChildItem -Path $devdir -Filter *.cer -ErrorAction SilentlyContinue |
         Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $c) {
        throw "在 $devdir 里找不到自签证书。先跑：python build\windows\make_msix.py --dev-cert"
    }
    $Cert = $c.FullName
}

Write-Host "包：   $Package" -ForegroundColor Cyan
Write-Host "证书： $Cert" -ForegroundColor Cyan

# 1) 信任证书（只装公钥，私钥始终留在当前用户的「个人」库里）
Write-Host "`n[1/2] 把证书公钥装进 本地计算机\受信任人 ..." -ForegroundColor Yellow
Import-Certificate -FilePath $Cert -CertStoreLocation 'Cert:\LocalMachine\TrustedPeople' | Out-Null

# 2) 安装
Write-Host "[2/2] 安装 MSIX ..." -ForegroundColor Yellow
Add-AppxPackage -Path $Package

$pkg = Get-AppxPackage -Name 'EtymologyRAG.Desktop'
if (-not $pkg) {
    throw '安装命令返回了，但 Get-AppxPackage 里找不到 EtymologyRAG.Desktop —— 请查看事件查看器里的 AppxDeployment-Server 日志。'
}

Write-Host "`n装好了：" -ForegroundColor Green
Write-Host ("  名称   " + $pkg.Name)
Write-Host ("  版本   " + $pkg.Version)
Write-Host ("  位置   " + $pkg.InstallLocation)
Write-Host "`n从开始菜单点 EtymologyRAG，或在终端里敲 EtymologyRAG.exe 启动。" -ForegroundColor Green
if ($Package -like '*withdata*') {
    Write-Host "这个包（-withdata）里带着词库，开箱即用，不需要另外装词库包。" -ForegroundColor Green
} else {
    Write-Host "第一次启动如果提示「词库未安装」，说明词库还没放到位：" -ForegroundColor Yellow
    Write-Host "  把词库装到 %LOCALAPPDATA%\EtymologyRAG\data（或 %LOCALAPPDATA%\Programs\EtymologyRAG\data）"
    Write-Host "  想一步到位就用 -withdata 那个包重装：词库在包内，卸载时一起清掉。"
}
Write-Host "`n卸载：Get-AppxPackage EtymologyRAG.Desktop | Remove-AppxPackage" -ForegroundColor DarkGray
Write-Host "撤销信任：Get-ChildItem Cert:\LocalMachine\TrustedPeople | Where-Object Subject -like '*EtymologyRAG*' | Remove-Item" -ForegroundColor DarkGray
