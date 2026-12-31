@echo off
chcp 936 >nul
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul
if errorlevel 1 set "PY=py -3"
echo 框选枫影「百战信息」面板区域（只读识别用）...
echo 框完后把输出的 team_region 填进 config.yaml 的 detect 段，并把 enabled 改成 true。
%PY% main.py --calibrate-team
pause
