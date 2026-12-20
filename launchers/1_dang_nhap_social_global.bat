@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Dang khoi tao va mo Brave cho profile: social-global (YouTube, TikTok, FB, IG, Threads, X)...
python ".agents\skills\social-research-vault\scripts\social_reader.py" init-profiles >nul
python ".agents\skills\social-research-vault\scripts\social_reader.py" login --profile social-global --wait
echo.
echo Da dong cua so Brave social-global. Phien dang nhap da duoc luu!
pause
