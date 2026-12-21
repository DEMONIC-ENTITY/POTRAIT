@echo off
:: Registers the "DemonCam Portrait" virtual camera (needs admin)
net session >nul 2>&1 || (powershell -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
regsvr32 /s "%~dp0softcam.dll" || (echo 64-bit registration failed & pause & exit /b 1)
if exist "%~dp0x86\softcam.dll" %SystemRoot%\SysWOW64\regsvr32.exe /s "%~dp0x86\softcam.dll"
echo.
echo DemonCam Portrait camera installed.
echo Keep this folder where it is - the camera runs from here.
echo Now open DemonCamPortrait.exe and press Start.
pause
