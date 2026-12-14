@echo off
cd /d "%~dp0"
set ICON=
if exist assets\icon.ico set ICON=--icon assets\icon.ico
python -m pip install customtkinter minecraft-launcher-lib pyinstaller pillow || goto :hata
python -m PyInstaller --noconfirm --onedir --windowed %ICON% --name HordeSMP --collect-all customtkinter launcher.py || goto :hata
if not exist dist\HordeSMP\HordeSMP.exe goto :hata
xcopy /E /I /Y assets dist\HordeSMP\assets
copy /Y config.json dist\HordeSMP\config.json
powershell Compress-Archive -Force dist\HordeSMP HordeSMP_Launcher.zip
echo.
echo Bitti: HordeSMP_Launcher.zip arkadaslarina gonder.
echo (Modlar ve texturepackler zipte yok, launcher internetten indirir.)
pause
exit /b 0
:hata
echo.
echo HATA OLUSTU, yukaridaki mesaji kontrol et. Zip olusturulmadi.
pause
exit /b 1
