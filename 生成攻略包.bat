@echo off
chcp 936 >nul
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul
if errorlevel 1 (
    where py >nul 2>nul
    if errorlevel 1 (
        echo 没找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH。
        pause
        exit /b 1
    )
    set "PY=py -3"
)
echo 正在生成攻略包 dist\guide_pack.json ...
%PY% tools\publish_guides.py %*
echo.
echo 把 dist\guide_pack.json 上传到任意直链后，其他人点「设置攻略源」填链接，再点「同步作者攻略」。
pause
