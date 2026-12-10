@echo off
chcp 65001 >nul
echo ========================================
echo Graphik АРМ - Установка и настройка
echo ========================================
echo.
echo Доступные браузеры:
echo   1. Яндекс.Браузер
echo   2. Google Chrome
echo   3. Mozilla Firefox
echo   4. Microsoft Edge
echo   5. Opera
echo.
set /p choice="Выберите браузер (1-5): "
if "%choice%"=="1" python deploy_graphik.py --browser yandex
if "%choice%"=="2" python deploy_graphik.py --browser chrome
if "%choice%"=="3" python deploy_graphik.py --browser firefox
if "%choice%"=="4" python deploy_graphik.py --browser edge
if "%choice%"=="5" python deploy_graphik.py --browser opera
pause
