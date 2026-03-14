@echo off
echo NUQK Calculator - Iniciando...
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python no encontrado.
    echo Descargalo en: https://www.python.org/downloads/
    echo Marca "Add Python to PATH" durante la instalacion.
    pause
    exit /b 1
)

pip install MetaTrader5 numpy --quiet
echo Listo. Abriendo calculadora...
echo Para cerrar, cierra esta ventana.
echo.
python nuqk_server.py
pause
