@echo off
:: Removes the "DemonCam Portrait" virtual camera (needs admin)
net session >nul 2>&1 || (powershell -Command "Start-Process '%~f0' -Verb RunAs" & exit /b)
cd /d "%~dp0"
regsvr32 /u /s "%~dp0softcam.dll"
if exist "%~dp0x86\softcam.dll" %SystemRoot%\SysWOW64\regsvr32.exe /u /s "%~dp0x86\softcam.dll"
echo DemonCam Portrait camera removed.
pause
