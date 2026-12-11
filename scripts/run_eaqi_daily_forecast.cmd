@echo off
setlocal
cd /d "D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2"
"D:\Anaconda\python.exe" "D:\Projects\egypt_air_quality\Egypt-Air-Quality-Intelligence-Platform-v2\scripts\publish_daily_eaqi_five_day_forecast.py"
exit /b %ERRORLEVEL%
