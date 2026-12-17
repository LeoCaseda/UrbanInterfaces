@echo off
setlocal
cd /d "%~dp0.."

echo ================================================================
echo  UrbanInterfaces - compilacion onefile para Windows
echo  (Python 3.11 + Nuitka 4.4.2, licencia y catalogo incorporados)
echo ================================================================
echo.

py -3.11 -c "import nuitka, PyQt5, shapely, reportlab, cryptography, pyqtgraph, OpenGL, matplotlib" || goto :error
py -3.11 -m nuitka --version
if not exist "urban_interfaces\resources\license.json" (
  echo ERROR: falta urban_interfaces\resources\license.json
  goto :error
)

py -3.11 -m nuitka ^
  --mode=onefile ^
  --python-flag=-m ^
  --enable-plugin=pyqt5 ^
  --include-package=urban_interfaces ^
  --include-package=pyqtgraph ^
  --include-package=OpenGL ^
  --include-package-data=pyqtgraph ^
  --include-data-dir=urban_interfaces\resources=urban_interfaces\resources ^
  --onefile-tempdir-spec="{CACHE_DIR}/UrbanInterfaces/build_2026-12-17" ^
  --windows-console-mode=disable ^
  --windows-icon-from-ico=urban_interfaces\resources\images\logo_interfases.ico ^
  --company-name="Proyecto de Investigacion" ^
  --product-name="UrbanInterfaces" ^
  --file-description="UrbanInterfaces - version de evaluacion" ^
  --output-dir=build_windows_final ^
  --output-filename=UrbanInterfaces.exe ^
  --assume-yes-for-downloads ^
  urban_interfaces
if errorlevel 1 goto :error
if not exist "build_windows_final\UrbanInterfaces.exe" goto :error

echo.
certutil -hashfile "build_windows_final\UrbanInterfaces.exe" SHA256
echo.
echo [OK] Ejecutable generado en build_windows_final\UrbanInterfaces.exe
echo Probalo antes de reemplazar el de la carpeta de distribucion.
pause
exit /b 0

:error
echo.
echo ERROR: la compilacion no se completo. No reemplaces el ejecutable distribuido.
pause
exit /b 1
