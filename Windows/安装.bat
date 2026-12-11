@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

echo ==========================================
echo   LocalQuota for Windows 安装与配置
echo ==========================================
echo.

set "PY_EXE="
set "PYW_EXE="

if exist "%ROOT%\runtime\python.exe" (
    set "PY_EXE=%ROOT%\runtime\python.exe"
    set "PYW_EXE=%ROOT%\runtime\pythonw.exe"
) else if exist "D:\Anaconda3\python.exe" (
    set "PY_EXE=D:\Anaconda3\python.exe"
    set "PYW_EXE=D:\Anaconda3\pythonw.exe"
) else (
    for /f "delims=" %%i in ('where python.exe 2^>nul') do (
        echo %%i | findstr /i "WindowsApps" >nul
        if errorlevel 1 if not defined PY_EXE (
            set "PY_EXE=%%i"
        )
    )
)

if not defined PY_EXE (
    echo [错误] 未找到可用的 Python 解释器。请先安装 Python 3.10+ 或 Anaconda。
    pause
    exit /b 1
)

if not defined PYW_EXE (
    for %%p in ("%PY_EXE%") do set "PYW_EXE=%%~dpppythonw.exe"
)
if not exist "%PYW_EXE%" set "PYW_EXE=%PY_EXE%"

echo 使用 Python: %PY_EXE%
"%PY_EXE%" -c "import PyQt5, psutil" 2>nul
if errorlevel 1 (
    echo [错误] 缺少 PyQt5 或 psutil，请运行:
    echo   "%PY_EXE%" -m pip install PyQt5 psutil
    pause
    exit /b 1
)

echo [1/3] 更新本机扩展连接器 native-host.cmd ...
(
    echo @echo off
    echo "%PY_EXE%" -I -B "%%~dp0localquota\bridge_win.py" %%*
) > "%ROOT%\native-host.cmd"

echo [2/3] 创建桌面与开始菜单快捷方式 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
    "$ws = New-Object -ComObject WScript.Shell; " ^
    "$desktop = [Environment]::GetFolderPath('Desktop'); " ^
    "$startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'; " ^
    "foreach ($dir in @($desktop, $startMenu)) { " ^
    "  $lnk = $ws.CreateShortcut((Join-Path $dir 'LocalQuota.lnk')); " ^
    "  $lnk.TargetPath = '%PYW_EXE%'; " ^
    "  $lnk.Arguments = '\"%ROOT%\run.pyw\"'; " ^
    "  $lnk.WorkingDirectory = '%ROOT%'; " ^
    "  $lnk.Description = 'LocalQuota AI 额度桌面小组件'; " ^
    "  $lnk.Save(); " ^
    "}"

echo [3/3] 是否开启开机登录自启？
set /p "AUTOSTART=输入 y 开启开机自启，直接回车保持原设置 [y/N]: "
if /i "%AUTOSTART%"=="y" (
    "%PY_EXE%" -c "import sys; sys.path.insert(0, r'%ROOT%'); from localquota import startup_win; startup_win.set_login_enabled(True)"
    echo 已开启开机自启。
)

echo.
echo 安装完成！正在启动 LocalQuota ...
start "" "%PYW_EXE%" "%ROOT%\run.pyw"
timeout /t 2 >nul
exit /b 0
