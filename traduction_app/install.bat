@echo off
cd /d "%~dp0"
echo === Installation de Traduction Assistee ===

set PY=python
where py >nul 2>nul && set PY=py -3

%PY% --version >nul 2>nul
if errorlevel 1 (
  echo.
  echo Python est introuvable. Installez Python 3.11 ou plus recent depuis python.org
  echo en cochant "Add python.exe to PATH", puis relancez ce fichier.
  pause
  exit /b 1
)

%PY% -m venv venv
if errorlevel 1 ( echo Echec de creation de l'environnement. & pause & exit /b 1 )

call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 ( echo Echec de l'installation des paquets ^(internet requis une seule fois^). & pause & exit /b 1 )

python make_templates.py

where tesseract >nul 2>nul
if errorlevel 1 if not exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
  echo.
  echo ATTENTION : Tesseract n'est pas installe. Voir README, etape 2.
)

echo.
echo Installation terminee. Double-cliquez sur lancer.bat pour ouvrir le programme.
pause
