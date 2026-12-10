@echo off
rem usdview with usdRig and Studio Library.
rem
rem Usage: launch_usdview.bat [stage.usda] [usdview flags...]
rem
rem Adds the Studio Library plugin (RigExec > Animation Editors > Studio
rem Library) to usdRig's usdview. usdRig is found at %USDRIG_ROOT%, else
rem beside this studiolibrary checkout.
rem
rem usdRig's bin\_env.bat replaces PYTHONPATH rather than extending it, so
rem this cannot just wrap bin\launch_usdview.bat the way usdview.sh wraps
rem bin/usdview.sh. It runs the same environment scripts, registers the
rem same TouchPose and Shape Editor plugins, then adds Studio Library.
setlocal EnableDelayedExpansion
set "HERE=%~dp0"
set "HERE=%HERE:~0,-1%"
for %%I in ("%HERE%\..\..") do set "SL_SRC=%%~fI"
if not defined USDRIG_ROOT for %%I in ("%SL_SRC%\..\..\usdRig") do set "USDRIG_ROOT=%%~fI"
if not exist "%USDRIG_ROOT%\bin\_env.bat" (
    >&2 echo ERROR: usdRig not found at %USDRIG_ROOT%; set USDRIG_ROOT.
    exit /b 1
)

call "%USDRIG_ROOT%\bin\_vcvars.bat"
call "%USDRIG_ROOT%\bin\_env.bat"
call "%USDRIG_ROOT%\bin\_require_python.bat"
if errorlevel 1 exit /b 1

set "PXR_PLUGINPATH_NAME=%PXR_PLUGINPATH_NAME%;%RIG%\plugin\touchPose;%RIG%\plugin\shapeEditor"
set "PYTHONPATH=%RIG%\plugin\touchPose;%RIG%\plugin\shapeEditor;%PYTHONPATH%"
set "TOUCHPOSE_PLUGIN_DIR=%RIG%\plugin\touchPose"
if exist "%_RIGEXEC_BUILD%\python\UsdNoodles\plugInfo.json" (
    set "PXR_PLUGINPATH_NAME=!PXR_PLUGINPATH_NAME!;%_RIGEXEC_BUILD%\python\UsdNoodles"
)

set "PXR_PLUGINPATH_NAME=%HERE%;!PXR_PLUGINPATH_NAME!"
set "PYTHONPATH=%SL_SRC%;%HERE%;!PYTHONPATH!"

set "USDVIEW=%USD%\bin\usdview"
if not exist "%USDVIEW%" (
    >&2 echo ERROR: %USDVIEW% not found ^(USD=%USD%^)
    exit /b 1
)

set "STAGE=%~1"
if not defined STAGE (
    set "STAGE=%TEMP%\rigexec-blank.usda"
    > "!STAGE!" echo #usda 1.0
    >>"!STAGE!" echo def Xform "World" {
    >>"!STAGE!" echo }
    "%PY%" "%USDVIEW%" "!STAGE!"
    exit /b !errorlevel!
)
"%PY%" "%USDVIEW%" %*
exit /b %errorlevel%
