@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Kisa yol: uzun klasor yollarinda Whisper'in DLL'leri yuklenmiyor.
set "ORTAM=%USERPROFILE%\.micup-muzik"
if not exist "%ORTAM%\hazir" (
  echo Ilk kurulum yapiliyor, birkac dakika surebilir...
  python -m venv "%ORTAM%" || goto hata
  "%ORTAM%\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto hata
  echo tamam> "%ORTAM%\hazir"
)
rem YouTube sik degisiyor; yt-dlp guncel kalsin.
"%ORTAM%\Scripts\python.exe" -m pip install -q --disable-pip-version-check -U "yt-dlp[default]"
"%ORTAM%\Scripts\python.exe" bot.py
pause
exit /b
:hata
echo Kurulum basarisiz. Python 3.11 veya ustu kurulu mu?
pause
