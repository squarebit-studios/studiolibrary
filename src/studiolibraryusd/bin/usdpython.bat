@echo off
rem usdRig's Python, with Studio Library importable.
rem
rem Usage: usdpython.bat [python arguments...]
rem
rem Studio Library in Maya runs the USD conversion through this when Maya's
rem own USD cannot write usdRig's splines (studiolibraryusd.export).
rem usdRig is found at %USDRIG_ROOT%, else beside this studiolibrary checkout.
setlocal
set "HERE=%~dp0"
set "HERE=%HERE:~0,-1%"
for %%I in ("%HERE%\..\..") do set "SL_SRC=%%~fI"
if not defined USDRIG_ROOT for %%I in ("%SL_SRC%\..\..\usdRig") do set "USDRIG_ROOT=%%~fI"
if not exist "%USDRIG_ROOT%\bin\_env.bat" (
    >&2 echo ERROR: usdRig not found at %USDRIG_ROOT%; set USDRIG_ROOT.
    exit /b 1
)
call "%USDRIG_ROOT%\bin\_env.bat"
call "%USDRIG_ROOT%\bin\_require_python.bat"
if errorlevel 1 exit /b 1
set "PYTHONPATH=%SL_SRC%;%PYTHONPATH%"
"%PY%" %*
exit /b %errorlevel%
