@echo off
cd /d "%~dp0"
set "UE_EXE=D:\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe"
if not exist "%UE_EXE%" (
  echo UnrealEditor.exe not found at %UE_EXE%
  pause
  exit /b 1
)
start "" "%UE_EXE%" "%~dp0UE5_PoolCore\PoolCoreUE5.uproject" /Game/PoolCore/Maps/Lvl_PoolCore -game -FULLSCREEN -nosplash
