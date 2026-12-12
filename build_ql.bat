@echo off
call "%~dp0src_ql\build.bat" %*
exit /b %errorlevel%
