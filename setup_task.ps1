# DailyAuto 初始化：注册最高权限计划任务 FGOAuto + 创建桌面快捷方式
# 由 setup_task.bat 以管理员身份调用
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonw = Join-Path $root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pythonw)) {
    Write-Host "找不到 $pythonw，请确认在 daily-auto 目录下运行。"
    exit 1
}

# ---- 1) 计划任务：最高权限、交互登录用户，直接跑 GUI（0 次 UAC）
$action = New-ScheduledTaskAction -Execute $pythonw -Argument "app.py" -WorkingDirectory $root
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
Register-ScheduledTask -TaskName "FGOAuto" -Action $action -Settings $settings -Principal $principal `
    -Description "DailyAuto 一键日常（最高权限）" -Force | Out-Null
Write-Host "[1/2] 已注册计划任务 FGOAuto（最高权限）"

# ---- 2) 桌面快捷方式：schtasks /run /tn FGOAuto
$desktop = [Environment]::GetFolderPath("Desktop")
$lnkPath = Join-Path $desktop "DailyAuto 日常助手.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnkPath)
$sc.TargetPath = Join-Path $env:SystemRoot "System32\schtasks.exe"
$sc.Arguments = "/run /tn FGOAuto"
$sc.WorkingDirectory = $root
$sc.WindowStyle = 7
$sc.Description = "以最高权限启动 DailyAuto（无需 UAC）"
$sc.IconLocation = (Join-Path $env:SystemRoot "System32\shell32.dll") + ",137"
$sc.Save()
Write-Host "[2/2] 已创建桌面快捷方式: $lnkPath"
Write-Host ""
Write-Host "完成。以后双击桌面「DailyAuto 日常助手」即可打开界面。"
