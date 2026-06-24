@echo off
setlocal
title TD Analyzer - Tom DeMark
cd /d "%~dp0"

REM --- Cherche un interpreteur Python disponible ---
set "PY="
where py >nul 2>nul && set "PY=py"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)

if not defined PY (
  echo [ERREUR] Python est introuvable.
  echo Installe Python 3 depuis https://www.python.org/downloads/
  echo en cochant "Add Python to PATH", puis relance ce fichier.
  echo.
  pause
  exit /b 1
)

echo Demarrage de TD Analyzer avec "%PY%"...
echo Si le navigateur ne s'ouvre pas tout seul, ouvre : http://127.0.0.1:8765
echo.
"%PY%" server.py

echo.
echo Le serveur s'est arrete (ou une erreur est affichee ci-dessus).
pause
