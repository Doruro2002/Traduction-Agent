@echo off
REM Builds a double-click program (no Python needed on the client PC).
REM Run install.bat first. Result: dist\TraductionApp\TraductionApp.exe
cd /d "%~dp0"
call venv\Scripts\activate.bat
pip install pyinstaller

pyinstaller --noconfirm --clean --windowed --name TraductionApp ^
  --collect-all docxtpl --collect-all docx --collect-all pypdfium2 --collect-all jinja2 ^
  app.py

REM editable folders go NEXT TO the .exe so the translator can change them
xcopy /E /I /Y config dist\TraductionApp\config
xcopy /E /I /Y templates dist\TraductionApp\templates

echo.
echo Termine : dist\TraductionApp\TraductionApp.exe
echo Copiez TOUT le dossier dist\TraductionApp sur l'ordinateur du client.
echo Tesseract doit aussi etre installe sur cet ordinateur (README etape 2),
echo ou copiez le dossier Tesseract-OCR complet dans dist\TraductionApp\tesseract
pause
