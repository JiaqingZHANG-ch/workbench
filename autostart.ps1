# 开机自启：Startup 文件夹里的 workbench-autostart.vbs 等到 U 盘出现后，隐藏窗口跑这个脚本。
# 工作台已经在跑就不再开第二份；不打开浏览器（手机经 Tailscale 访问）。手动用还是跑 workbench.ps1。
$log = Join-Path $PSScriptRoot 'data\autostart.log'
function Write-Log($msg) { Add-Content -LiteralPath $log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" -Encoding utf8 }

if (Get-NetTCPConnection -LocalPort 8790 -State Listen -ErrorAction SilentlyContinue) {
    Write-Log '8790 已在运行，跳过'
    exit 0
}
. (Join-Path $PSScriptRoot '..\..\加载AI工作空间.ps1')
Set-Location $PSScriptRoot
# 直接用项目自己的虚拟环境：uv 的启动器挪过文件夹以后会坏（2026-11-26），venv 里的 python 不受影响
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    Write-Log '找不到 .venv（先在这里跑一次 uv sync），没启动'
    exit 1
}
Write-Log '启动工作台'
& $py -m workbench *> $null
Write-Log "工作台退出（代码 $LASTEXITCODE）"
