@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo Dang khoi tao va mo Brave cho profile: social-cn (Douyin, Xiaohongshu, Bilibili)...
python ".agents\skills\social-research-vault\scripts\social_reader.py" init-profiles >nul
python ".agents\skills\social-research-vault\scripts\social_reader.py" login --profile social-cn --wait
echo.
echo Da dong cua so Brave social-cn. Phien dang nhap da duoc luu!
pause
