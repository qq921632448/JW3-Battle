@echo off
chcp 936 >nul
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo 没找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH。
        echo 也可以双击运行「安装依赖.bat」查看提示。
        pause
        exit /b 1
    )
    set "PY=py -3"
)
echo 正在启动百战小抄（悬浮窗 + 备战窗口）...
echo 没反应请看同目录的「使用说明.png」。
%PY% main.py --prep
if errorlevel 1 pause
