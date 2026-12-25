@echo off
chcp 65001 >nul
powershell -NoProfile -ExecutionPolicy Bypass -File "E:\AI\WhaleGirl\tools\切换录音设备.ps1" -Target virtual
pause
