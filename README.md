# POOL CORE (Unreal Engine 5.9 Poolrooms)

Photorealistic *POOLS*-inspired indoor poolrooms built in **Unreal Engine 5.9** with Hardware Ray-Traced Lumen, `SingleLayerWater` optical refraction, interactive ripples, dynamic 24-hour time & weather, handheld flashlight, photo mode, and realistic CC0 natatorium acoustics.

這是一個使用 **Unreal Engine 5.9** 製作的 Poolrooms 場景專案，包含 **7 個相連空間**、即時互動與分區隔離水波紋、24 小時時間與四種天氣系統、手持手電筒、水底動態焦散、拍照模式、極簡設定選單與真實錄製的 CC0 室內泳池音效。

## Features / 特色

- **7 Interconnected Poolrooms (`Lvl_PoolCore`)**:
  1. **R1 Central Hub** — Spiral column staircase, ceiling well, and 4 tile-aligned dark arches.
  2. **R2 Ocean Sanctuary** — Circular ocean horizon window and spatialized sea breeze.
  3. **R3 Barrel-Vault Dark Tunnel** — Deep unlit flooded tunnel & turnaround corridor with tightened entrance light.
  4. **R4 Slanted Skylights** — Pitched-roof skylight pool with walkways, stairs, and peninsula.
  5. **R5 Plaster Arch Hall** — Warm matte plaster sunken pool with arched windows.
  6. **R6 Upper Sky Pool** — Elevated rooftop terrace overlooking a 3D volumetric cloud sea, plus 2F fall respawn.
  7. **R7 Echo Dome Rotunda** *(New in v1.1.0)* — Tall 8-column pool rotunda with an open circular oculus drum (`SM_EchoDomeCeiling`), central dry dais, and `5.8s` cathedral reverb (`RV_PoolHall_EchoDome`).
- **24-Hour Time-of-Day & 4-Weather System**: Smooth presets (`DAWN 06:00` / `NOON 13:30` / `SUNSET 18:00` / `NIGHT 23:30`), free time scrubbing, auto day-night cycle, and `CLEAR` / `OVERCAST` / `RAIN` / `STORM` with volumetric cloud coverage, lightning flashes, boosted rain/thunder audio, and exterior-only rain curtains (no indoor roof leak).
- **Interactive Water & Physics (`M_PoolWater` + `BP_PoolWaterController`)**:
  - `SingleLayerWater` optical depth turbidity and reflection.
  - **5-Basin Isolation & Wall Occlusion**: Ripples and Kelvin wakes never bleed across separated pools or through solid walls/peninsulas.
  - Smooth asymmetric Kelvin V-wake & **10-slot** time-propagating expanding ripple ring buffer (`Ripple0..9`) for short taps, footsteps, braking settles, entry/exit splashes, and landings.
  - **Interactive Floating Balls (×4)** & **Ambient Ceiling Drippers (×3)** that emit live ripples and spatialized water sounds.
- **Atmosphere & Exploration *(New in v1.1.0)***:
  - **Handheld Flashlight (`[F]`)** with smooth inertia tracking and click sound — ideal for exploring the darkened R3 barrel tunnel.
  - **Animated Underwater Caustics** on porcelain and plaster pools driven dynamically by sun angle, clouds, and rain.
  - **Minimalist Architectural Props**: Stainless steel pool ladders, white plastic poolside chairs, industrial sluice valve wheel, and flush drain grates.
  - **Tile-Aligned Curved Arches, Tunnel & Circular Window**: Exact `0 mm` grout-line alignment across all curved jambs and springing lines.
- **Controls, Photo Mode & Settings Menu *(New in v1.1.0)***:
  - **Slow Walk (`[Shift]`)** & **Crouch (`[Ctrl]`)** for quiet exploration and low-angle water reflections.
  - **Photo Mode (`[C]`)** with smooth FOV zoom (`[Q]/[E]`, `35°–110°`), cinematic Depth of Field (`[Z]`), and clean screenshot toggle (`[H]`).
  - **Minimalist Settings & Teleport Menu (`[Esc]` / `[Tab]`)**: Live adjustment for Time, Weather, Master Volume, Mouse Sensitivity, Camera Bob, Scalability Quality, 7-Room Teleport, Resume, and Quit.
- **Realistic CC0 Water Acoustics & Live 5-Zone Reverb**:
  - Real-recorded CC0 1.0 Universal shallow/deep wading footsteps, splashes, and wading loop mastered with glazed-ceramic early reflections.
  - Dynamic 5-zone live UE5 `ReverbEffect` switching (`RV_PoolHall_Main`, `RV_BarrelTunnel`, `RV_PlasterHall`, `RV_SkyPool_Open`, `RV_PoolHall_EchoDome`) and explicit `SoundAttenuation`.

## Direct Play (No UE5 Required) / 免裝引擎直接遊玩

Download the standalone **Windows 64-bit Shipping** build from **[GitHub Releases (Latest)](https://github.com/sunjifeng4-pixel/pool-core/releases/latest)**:

1. Download `PoolCore-v1.1.0-Win64.zip` and **extract all files** to a folder.
2. Double-click `PoolCoreUE5.exe` to play (no Unreal Engine 5.9 installation required; requires Windows 10/11 64-bit + DX12 GPU).
3. If Windows asks for missing Visual C++ runtime DLLs, run `Engine\Extras\Redist\en-us\vc_redist.x64.exe`.

### Controls / 操作方式

| Key | Action / 功能 |
| :--- | :--- |
| `WASD` / `Mouse` | Move & Look / 移動與轉向 |
| `Space` | Jump / 跳躍 |
| `Shift` / `Ctrl` | Slow Walk / Crouch / 慢走與蹲下 |
| `F` | Handheld Flashlight / 手電筒開關 |
| `T` / `[` `]` / `P` | Time Preset / Scrub Time / Auto Cycle / 時間切換、拖曳、自動循環 |
| `Y` | Weather (`CLEAR` / `OVERCAST` / `RAIN` / `STORM`) / 天氣切換 |
| `C` (`Q`/`E`, `Z`, `H`) | Photo Mode (Zoom FOV, DoF, Hide Hint) / 拍照模式 |
| `H` | Hide HUD / 隱藏介面 |
| `Esc` / `Tab` | Settings & 7-Room Teleport Menu (`W/S` Move, `A/D` Adjust, `Enter` Select) / 設定與傳送選單 |
| `F11` / `Alt+Enter` | Toggle Fullscreen / 全螢幕切換 |

## Open Source Project in UE 5.9 / 開發者開啟專案

1. Install **Unreal Engine 5.9**.
2. Open `UE5_PoolCore/PoolCoreUE5.uproject` directly in the editor (compiled `Content/` assets are already included in this repository).
3. Optional Windows launchers (edit `UE_EXE` path if UE 5.9 is not installed at `D:\UE_5.9`):
   - `啟動_UE5_極致寫實遊玩版.bat` — Launch standalone fullscreen game.
   - `開啟_UE5_編輯器.bat` — Open `Lvl_PoolCore` in the UE 5.9 Editor.

## Optional: Rebuild from Source Scripts / 從腳本重建資產

```powershell
# 1. Generate textures, meshes, tile footsteps, and room ambiences (use --meshes-only to keep textures & audio)
node tools/generate_ue5_assets.mjs

# 2. Fetch, decode, and master CC0 real-recorded water audio (requires network + WinRT)
pwsh tools/fetch_cc0_water.ps1
pwsh tools/fetch_cc0_extra.ps1
pwsh tools/fetch_cc0_pool_extra.ps1
pwsh tools/decode_audio_to_wav.ps1
node tools/process_cc0_water_audio.mjs

# 3. Headless UE 5.9 rebuild (imports assets, compiles 7 Blueprints & 7-room level)
& "D:\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe" "$PWD/UE5_PoolCore/PoolCoreUE5.uproject" `
  -unattended -nop4 -nosplash -nosound -stdout -FullStdOutLogOutput `
  -ExecutePythonScript="$PWD/UE5_PoolCore/Scripts/build_poolcore.py"
```

## Audio Attribution / 音效授權

All real-recorded water sound effects are licensed under **CC0 1.0 Universal** (Public Domain). See [LICENSES_CC0.txt](UE5_PoolCore/RawAssets/Audio/Sources_CC0/LICENSES_CC0.txt) for individual authors and Freesound URLs.
