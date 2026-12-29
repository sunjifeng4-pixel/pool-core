# POOL CORE (Unreal Engine 5.9 Poolrooms)

Photorealistic *POOLS*-inspired indoor poolrooms built in **Unreal Engine 5.9** with Hardware Ray-Traced Lumen, `SingleLayerWater` optical refraction, interactive ripples, and realistic CC0 natatorium acoustics.

這是一個使用 **Unreal Engine 5.9** 製作的 Poolrooms 場景專案，包含 6 個相連空間、即時互動水波紋與真實錄製的 CC0 室內泳池音效。

## Features / 特色

- **6 Interconnected Poolrooms (`Lvl_PoolCore`)**: Main pool hall, side column gallery, dark flooded barrel-vault tunnel, plaster hall, and open-air upper sky pool.
- **Interactive Water (`M_PoolWater` + `BP_PoolWaterController`)**:
  - `SingleLayerWater` optical depth turbidity and reflection.
  - Smooth asymmetric Kelvin V-wake & bow wave (`WakeAlpha` + `SmoothVelX/Y`) that builds gradually during sustained walking and settles cleanly on stop.
  - **10-slot** time-propagating expanding ripple ring buffer (`Ripple0..9`) for short movement key taps, footsteps, braking settles, entry/exit splashes, and landings.
- **Realistic CC0 Water Acoustics & Live 4-Zone Reverb**:
  - Real-recorded CC0 1.0 Universal shallow/deep wading footsteps, splashes, and wading loop mastered with glazed-ceramic early reflections.
  - Dynamic 4-zone live UE5 `ReverbEffect` switching: `RV_PoolHall_Main`, `RV_BarrelTunnel`, `RV_PlasterHall`, and `RV_SkyPool_Open`.
  - Explicit `SoundAttenuation` wiring (`SA_PoolFootstep`, `SA_PoolSplash`, `SA_SpatialAmbience_Window`, `SA_SpatialAmbience_Tunnel`).

## Direct Play (No UE5 Required) / 免裝引擎直接遊玩

Download the standalone **Windows 64-bit Shipping** build from **[GitHub Releases (Latest)](https://github.com/sunjifeng4-pixel/pool-core/releases/latest)**:

1. Download `PoolCore-v1.0.0-Win64.zip` and **extract all files** to a folder.
2. Double-click `PoolCoreUE5.exe` to play (no Unreal Engine 5.9 installation required; requires Windows 10/11 64-bit + DX12 GPU).
3. If Windows asks for missing Visual C++ runtime DLLs, run `Engine\Extras\Redist\en-us\vc_redist.x64.exe`.

**Controls / 操作方式**：`WASD` 移動 · `滑鼠` 轉向 · `Space` 跳躍 · `F11` / `Alt+Enter` 切換全螢幕 · `Alt+F4` 離開。

## Open Source Project in UE 5.9 / 開發者開啟專案

1. Install **Unreal Engine 5.9**.
2. Open `UE5_PoolCore/PoolCoreUE5.uproject` directly in the editor (compiled `Content/` assets are already included in this repository).
3. Optional Windows launchers (edit `UE_EXE` path if UE 5.9 is not installed at `D:\UE_5.9`):
   - `啟動_UE5_極致寫實遊玩版.bat` — Launch standalone fullscreen game.
   - `開啟_UE5_編輯器.bat` — Open `Lvl_PoolCore` in the UE 5.9 Editor.

## Optional: Rebuild from Source Scripts / 從腳本重建資產

```powershell
# 1. Generate textures, meshes, tile footsteps, and room ambiences
node tools/generate_ue5_assets.mjs

# 2. Fetch, decode, and master CC0 real-recorded water audio (requires network + WinRT)
pwsh tools/fetch_cc0_water.ps1
pwsh tools/fetch_cc0_extra.ps1
pwsh tools/fetch_cc0_pool_extra.ps1
pwsh tools/decode_audio_to_wav.ps1
node tools/process_cc0_water_audio.mjs

# 3. Headless UE 5.9 rebuild (imports assets, compiles Blueprints & level)
& "D:\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD/UE5_PoolCore/PoolCoreUE5.uproject" `
  -unattended -nop4 -nosplash -nosound -stdout -FullStdOutLogOutput `
  -ExecutePythonScript="$PWD/UE5_PoolCore/Scripts/build_poolcore.py"
```

## Audio Attribution / 音效授權

All real-recorded water sound effects are licensed under **CC0 1.0 Universal** (Public Domain). See [LICENSES_CC0.txt](UE5_PoolCore/RawAssets/Audio/Sources_CC0/LICENSES_CC0.txt) for individual authors and Freesound URLs.
