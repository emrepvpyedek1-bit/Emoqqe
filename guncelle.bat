@echo off
cd /d "%~dp0"
if not exist content\mods goto :nocontent

echo [1/3] Manifest yenileniyor...
python make_manifest.py --base https://raw.githubusercontent.com/emrepvpyedek1-bit/Emoqqe/main/content
if errorlevel 1 goto :hata

echo [2/3] Degisiklikler hazirlaniyor...
git config http.postBuffer 524288000
git add -A
git commit -m "guncelleme"

echo [3/3] GitHub'a yukleniyor. Giris penceresi acilirsa tarayicidan onayla...
git fetch origin
git push
if not errorlevel 1 goto :pushok

echo.
echo GitHub'da bilgisayarinda olmayan bir degisiklik var (muhtemelen siteden elle yaptigin bir islem).
echo Bilgisayardaki klasor esas alinacak, GitHub ona gore guncellenecek...
git push --force origin main
if errorlevel 1 goto :hata

:pushok
echo.
echo BITTI. Arkadaslarin launcher'i actiginda yeni modlar otomatik inecek.
echo (GitHub linkleri birkac dakika gec guncellenebilir, hemen test edersen 5 dk bekle.)
pause
exit /b 0

:nocontent
echo content\mods klasoru bulunamadi. Bu dosyayi HordeLauncher klasorune koy.
pause
exit /b 1
:hata
echo.
echo HATA OLUSTU, yukaridaki mesaji kontrol et.
pause
exit /b 1
