@echo off
chcp 936 >nul
cd /d "%~dp0"
set "PY=python"
where python >nul 2>nul
if errorlevel 1 set "PY=py -3"
echo 正在安装依赖（PySide6 / mss / rapidocr-onnxruntime / keyboard / pyyaml）...
echo 第一次会下载较多文件，请耐心等待。
%PY% -m pip install --disable-pip-version-check PySide6 mss rapidocr-onnxruntime keyboard pyyaml
pause
