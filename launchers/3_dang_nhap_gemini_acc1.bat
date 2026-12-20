@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Dang khoi tao (neu chua co) va mo Brave cho profile Gemini: acc1...
python ".agents\skills\gemini-web-vision\scripts\brave_gemini.py" profile create acc1 --label "Gemini chinh" --default >nul 2>&1
python ".agents\skills\gemini-web-vision\scripts\brave_gemini.py" login --profile acc1 --wait
echo.
echo Da dong cua so Brave Gemini acc1. Phien dang nhap da duoc luu!
pause
