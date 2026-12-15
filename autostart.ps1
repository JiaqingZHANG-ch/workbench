# 开机自启：Startup 文件夹里的 workbench-autostart.vbs 等到 U 盘出现后，隐藏窗口跑这个脚本；看门狗计划任务每 3 分钟也跑它。
# 127.0.0.1:端口 没人监听就启动。有人监听就问 /api/health：有应答（ok / degraded）就不动；
# 隔 RecheckSec 秒两次都不应答（卡死）才考虑重启，而且只结束确认是本仓库工作台的那一个进程，1 小时最多 3 次。
# 不打开浏览器（手机经 Tailscale 访问）。手动用还是跑 workbench.ps1。-Port / -TimeoutSec / -RecheckSec 只给测试调。
param([int]$Port = 8790, [int]$TimeoutSec = 5, [int]$RecheckSec = 10)
$data = Join-Path $PSScriptRoot 'data'
$log = Join-Path $data 'autostart.log'
$restarts = Join-Path $data 'autostart-restarts.txt'  # 每行一次「结束卡住的工作台」的时间
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$venvPy = [IO.Path]::GetFullPath($py)
function Write-Log($msg) { Add-Content -LiteralPath $log -Value "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" -Encoding utf8 }
function Get-Listener { Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $Port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 }

# 有应答返回 $null（任何状态码都算：程序在跑，重启修不好）；不应答只返回固定原因，不带响应内容和异常原文
function Test-Alive {
    try {
        $null = Invoke-WebRequest "http://127.0.0.1:$Port/api/health" -TimeoutSec $TimeoutSec -UseBasicParsing
        return $null
    } catch [System.Net.WebException] {
        if ($_.Exception.Response) { return $null }
        if ($_.Exception.Status -eq [System.Net.WebExceptionStatus]::Timeout) { return '超时' }
        return '连不上'
    } catch {
        return '连不上'
    }
}

# 路径里有非法字符时 GetFullPath 会抛错：当作「不是本仓库的」，不往 stderr 打
function Test-OurPython($path) { try { [bool]($path -and ([IO.Path]::GetFullPath($path) -ieq $venvPy)) } catch { $false } }

# 本仓库的工作台：监听进程的命令行是「某个 python -m workbench」，并且
#  a) 直接跑的：自己的可执行文件和命令行里的路径都是本仓库 venv 的 python；或
#  b) 经 venv 启动器跑的（uv 的启动器拉起基础解释器，子进程命令行里是基础解释器的路径）：
#     父进程仍在世、可执行文件是本仓库 venv 的 python、命令行是「它 -m workbench」、而且不比子进程晚创建。
# 别的仓库、别的 worktree 的 python -m workbench 都不算。
$wbCmd = '^\s*"?([^"]+?)"?\s+-m\s+workbench\s*$'
function Test-Workbench($w) {
    if (-not $w -or $w.CommandLine -notmatch $wbCmd) { return $false }
    if ((Test-OurPython $Matches[1]) -and (Test-OurPython $w.ExecutablePath)) { return $true }
    $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($w.ParentProcessId)" -ErrorAction SilentlyContinue
    if (-not $parent -or -not (Test-OurPython $parent.ExecutablePath) -or $parent.CreationDate -gt $w.CreationDate) { return $false }
    return [bool]($parent.CommandLine -match $wbCmd -and (Test-OurPython $Matches[1]))
}

if (Get-Listener) {
    $why = Test-Alive
    if (-not $why) { exit 0 }  # 健康（ok / degraded）：照旧跳过，不刷日志
    Start-Sleep -Seconds $RecheckSec
    $why2 = Test-Alive
    if (-not $why2) {
        Write-Log "$Port 健康检查第一次$why，$RecheckSec 秒后再问有应答了，不动"
        exit 0
    }
    Write-Log "$Port 端口有人监听，健康检查两次都没应答（$why、$why2）"
    $conn = Get-Listener
    if ($conn) {
        $procId = $conn.OwningProcess
        try {
            $proc = Get-Process -Id $procId -ErrorAction Stop
            $null = $proc.Handle  # 先拿住句柄：之后 PID 就不会被别的进程复用
        } catch {
            Write-Log '拿不到监听端口的进程，不动它，也不启动'
            exit 1
        }
        $w = Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue
        if (-not (Test-Workbench $w)) {
            Write-Log "监听 $Port 的进程不是本仓库的工作台，不动它，也不启动"
            exit 1
        }
        $hourAgo = (Get-Date).AddHours(-1)
        $recent = @(Get-Content -LiteralPath $restarts -ErrorAction SilentlyContinue | Where-Object { ($_ -as [datetime]) -gt $hourAgo })
        if ($recent.Count -ge 3) {
            Write-Log "工作台进程 $procId 卡住了，但 1 小时内已经重启过 $($recent.Count) 次，这次不动，请人来看"
            exit 1
        }
        # 动手前再核一次：还活着、还在监听这个端口、命令行没变
        $again = Get-Listener
        $w2 = Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue
        if ($proc.HasExited -or -not $again -or $again.OwningProcess -ne $procId -or -not $w2 -or $w2.CommandLine -ne $w.CommandLine) {
            Write-Log '动手前再核对时情况变了，这次不动'
            exit 1
        }
        Write-Log "结束卡住的工作台进程 $procId"
        try {
            $proc.Kill()
            $null = $proc.WaitForExit(5000)  # 等它真退出，再轮换它还开着的日志
        } catch {
            Write-Log "结束进程失败（$($_.Exception.GetType().Name)），不启动"
            exit 1
        }
        Set-Content -LiteralPath $restarts -Value (@($recent) + (Get-Date -Format 'o')) -Encoding utf8
        for ($i = 0; $i -lt 20 -and (Get-Listener); $i++) { Start-Sleep -Milliseconds 500 }
        if (Get-Listener) {
            Write-Log "等了 10 秒 $Port 端口还没放开，不启动"
            exit 1
        }
    }
}
$loader = Join-Path $PSScriptRoot '..\..\加载AI工作空间.ps1'
if (Test-Path -LiteralPath $loader) { . $loader }
Set-Location $PSScriptRoot
# 直接用项目自己的虚拟环境：uv 的启动器挪过文件夹以后会坏（2026-11-26），venv 里的 python 不受影响
if (-not (Test-Path -LiteralPath $py)) {
    Write-Log '找不到 .venv（先在这里跑一次 uv sync），没启动'
    exit 1
}
# 输出留到文件里，崩溃时能看堆栈；上一份改名成 .prev
$out = Join-Path $data 'workbench.out.log'
$err = Join-Path $data 'workbench.err.log'
foreach ($f in $out, $err) { if (Test-Path -LiteralPath $f) { Move-Item -LiteralPath $f -Destination "$f.prev" -Force } }
# 后台起、脚本马上退出：看门狗计划任务是「已在运行就不再开」，要是等工作台退出，它就再也不会跑第二次检查
$env:WORKBENCH_PORT = "$Port"
$env:PYTHONIOENCODING = 'utf-8'  # 输出进文件时按 UTF-8 写中文日志
$p = Start-Process -FilePath $py -ArgumentList '-m', 'workbench' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput $out -RedirectStandardError $err
Write-Log "启动工作台（端口 $Port，进程 $($p.Id)）"
