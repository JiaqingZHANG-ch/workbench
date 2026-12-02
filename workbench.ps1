$ws = Join-Path $PSScriptRoot '..\..\加载AI工作空间.ps1'; if (Test-Path -LiteralPath $ws) { . $ws }
Set-Location $PSScriptRoot
Start-Process 'http://127.0.0.1:8790'
& (Join-Path $PSScriptRoot '.venv\Scripts\python.exe') -m workbench
