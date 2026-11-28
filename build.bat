@echo off
cd /d "%~dp0"
python -m pip install customtkinter minecraft-launcher-lib pyinstaller pillow || goto :hata
python -m PyInstaller --noconfirm --onedir --windowed --name HordeSMP --collect-all customtkinter launcher.py || goto :hata
if not exist dist\HordeSMP\HordeSMP.exe goto :hata
xcopy /E /I /Y content dist\HordeSMP\content
xcopy /E /I /Y assets dist\HordeSMP\assets
copy /Y config.json dist\HordeSMP\config.json
del /Q dist\HordeSMP\content\*\BURAYA_AT.txt
powershell Compress-Archive -Force dist\HordeSMP HordeSMP_Launcher.zip
echo.
echo Bitti: HordeSMP_Launcher.zip arkadaslarina gonder.
pause
exit /b 0
:hata
echo.
echo HATA OLUSTU, yukaridaki mesaji kontrol et. Zip olusturulmadi.
pause
exit /b 1