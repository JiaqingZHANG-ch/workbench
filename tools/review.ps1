# 一键审查：Bandit（Python 安全）、Semgrep（Python/JS 规则）、pip-audit（依赖漏洞）、gitleaks（git 历史里的密钥）、axe-core（页面无障碍）
# 用法（仓库根目录）：powershell -File tools/review.ps1 [-Url http://127.0.0.1:8794]
#   只报数量和位置，不打印密钥原文。-Url 给了才跑 axe：要先起一个开发实例（页面会自己发写请求，别对 8790 真服务跑）。
#   看过判为误报的：Python 行尾 `# nosec Bxxx -- 理由` / `# nosemgrep`，密钥写进 .gitleaksignore，axe 写进 tools/a11y_check.mjs 的 KNOWN。
param([string]$Url)
$ErrorActionPreference = 'Continue'
$Repo = Split-Path $PSScriptRoot -Parent
# 工具装在哪：REVIEW_TOOLS 指定，没指定就从仓库往上找第一个放着「工具与运行环境」的文件夹，再没有就用仓库里的 .tools
$T = $env:REVIEW_TOOLS
for ($d = $Repo; -not $T -and $d; $d = Split-Path $d -Parent) { if (Test-Path "$d/工具与运行环境/审查工具") { $T = "$d/工具与运行环境/审查工具" } }
if (-not $T) { $T = "$Repo/.tools" }
$Out = Join-Path ([IO.Path]::GetTempPath()) "workbench-review-$PID"
New-Item -ItemType Directory -Force $Out | Out-Null
$env:PYTHONUTF8 = '1'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$total = 0
Set-Location $Repo

function Need($path, $how) {
  if (Test-Path $path) { return $true }
  Write-Host "  没装：$path`n  装法：$how" -ForegroundColor Yellow
  return $false
}
function Report($name, $rows) {
  $rows = @($rows | Where-Object { $_ }) # 没有结果时管道给的是 $null，@($null) 也算 1 条
  $script:total += $rows.Count
  Write-Host ("{0} {1}：{2} 条" -f $(if ($rows.Count) { '✗' } else { '✓' }), $name, $rows.Count)
  $rows | ForEach-Object { Write-Host "    $_" }
}
$pipHow = "uv venv `"$T/.venv`" --python 3.12; uv pip install --python `"$T/.venv/Scripts/python.exe`" bandit pip-audit semgrep"

if (Need "$T/.venv/Scripts/bandit.exe" $pipHow) {
  & "$T/.venv/Scripts/bandit.exe" -r src -f json -o "$Out/bandit.json" -q 2>$null | Out-Null
  $b = Get-Content "$Out/bandit.json" -Raw -Encoding utf8 | ConvertFrom-Json
  Report 'Bandit' ($b.results | ForEach-Object { "$($_.filename):$($_.line_number)  $($_.test_id) $($_.issue_severity)  $($_.issue_text)" })
}
if (Need "$T/.venv/Scripts/semgrep.exe" $pipHow) {
  # 规则包从 semgrep.dev 下载（要联网），只下规则、不上传代码；--metrics=off 不发统计
  & "$T/.venv/Scripts/semgrep.exe" scan --metrics=off --config p/python --config p/javascript --config p/xss --config p/fastapi --json -o "$Out/semgrep.json" --quiet src web 2>$null | Out-Null
  $s = Get-Content "$Out/semgrep.json" -Raw -Encoding utf8 | ConvertFrom-Json
  Report 'Semgrep' ($s.results | ForEach-Object { "$($_.path):$($_.start.line)  $(($_.check_id -split '\.')[-1])" })
}
if (Need "$T/.venv/Scripts/pip-audit.exe" $pipHow) {
  & "$T/.venv/Scripts/pip-audit.exe" --path .venv/Lib/site-packages -f json -o "$Out/pip-audit.json" 2>$null | Out-Null
  $p = Get-Content "$Out/pip-audit.json" -Raw -Encoding utf8 | ConvertFrom-Json
  Report 'pip-audit' ($p.dependencies | Where-Object { $_.vulns } | ForEach-Object { $d = $_; $d.vulns | ForEach-Object { "$($d.name) $($d.version)  $($_.id)  修复版本：$($_.fix_versions -join ', ')" } })
}
if (Need "$T/gitleaks/gitleaks.exe" "从 https://github.com/gitleaks/gitleaks/releases 下 windows_x64.zip，对过 checksums.txt 再解压到 $T/gitleaks/") {
  & "$T/gitleaks/gitleaks.exe" git . --redact --no-banner --log-level error -f json -r "$Out/gitleaks.json" 2>$null | Out-Null
  $g = Get-Content "$Out/gitleaks.json" -Raw -Encoding utf8 | ConvertFrom-Json
  Report 'gitleaks（git 历史）' ($g | ForEach-Object { "$($_.File):$($_.StartLine)  $($_.RuleID)  提交 $($_.Commit.Substring(0, 8))" })
}
if ($Url) {
  node tools/a11y_check.mjs $Url
  if ($LASTEXITCODE) { $total++ }
} else {
  Write-Host '- axe（无障碍）：没给 -Url，跳过。先起开发实例，再加 -Url http://127.0.0.1:<端口>'
}

Remove-Item -Recurse -Force $Out
Write-Host $(if ($total) { "`n共 $total 处要看" } else { "`n全部通过" })
exit [int]($total -gt 0)
