@echo off
cd /d "%~dp0"
git --version >nul 2>&1
if errorlevel 1 goto :nogit
if not exist content\mods goto :nocontent
if not exist make_manifest.py goto :nomm

echo [1/4] Manifest uretiliyor...
python make_manifest.py --base https://raw.githubusercontent.com/emrepvpyedek1-bit/Emoqqe/main/content
if errorlevel 1 goto :hata

echo [2/4] Hazirlaniyor...
(echo /dist/& echo /build/& echo __pycache__/& echo /*.zip) > .gitignore
if not exist .git git init

set GE=
for /f "delims=" %%i in ('git config --global user.email') do set GE=%%i
if defined GE goto :kimlikok
set /p GE=GitHub e-posta adresin: 
git config --global user.email "%GE%"
git config --global user.name "emrepvpyedek1-bit"
:kimlikok

echo [3/4] Dosyalar ekleniyor (biraz surebilir)...
git add .
git commit -m "HordeSMP icerik ve manifest"
git branch -M main
git remote remove origin >nul 2>&1
git remote add origin https://github.com/emrepvpyedek1-bit/Emoqqe.git

echo [4/4] GitHub'a yukleniyor. Giris penceresi acilirsa giris yap. Yaklasik 300 MB, sabirla bekle...
git push -u origin main
if errorlevel 1 goto :hata

echo.
echo BITTI. GitHub sayfasini yenile: content klasoru ve manifest.json gorunmeli.
pause
exit /b 0

:nogit
echo Git yuklu degil. https://git-scm.com/download/win adresinden kur, sonra tekrar calistir.
pause
exit /b 1
:nocontent
echo content\mods klasoru bulunamadi. Bu dosyayi HordeLauncher klasorune koy.
pause
exit /b 1
:nomm
echo make_manifest.py bu klasorde yok. Yanina koy ve tekrar calistir.
pause
exit /b 1
:hata
echo.
echo HATA OLUSTU, yukaridaki mesaji kontrol et.
pause
exit /b 1
