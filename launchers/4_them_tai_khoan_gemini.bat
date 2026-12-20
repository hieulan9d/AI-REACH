@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo ============================================================
echo   DANG NHAP THEM TAI KHOAN GOOGLE / GEMINI (XOAY VONG)
echo ============================================================
echo.
echo Danh sach profile hien co:
python ".agents\skills\gemini-web-vision\scripts\brave_gemini.py" profile list
echo.
set /p ACC_NAME=Nhap ten profile moi (vi du: acc2, acc3, acc4 - Enter de dung acc2): 
if "%ACC_NAME%"=="" set ACC_NAME=acc2
echo.
echo Dang tao (neu chua co) va mo Brave cho profile: %ACC_NAME%...
python ".agents\skills\gemini-web-vision\scripts\brave_gemini.py" profile create %ACC_NAME% --label "Gemini %ACC_NAME%" >nul 2>&1
python ".agents\skills\gemini-web-vision\scripts\brave_gemini.py" login --profile %ACC_NAME% --wait
echo.
echo Da dong cua so Brave cho %ACC_NAME%. Phien dang nhap da duoc luu!
echo Ban co the chay lai file nay de them acc3, acc4, acc5... tuy y.
pause
