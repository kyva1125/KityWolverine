# KityWolverine

**5 December 2026, RTX 4060 8 GB.** At 640 × 360 internal resolution, two runs with the same executable averaged 17.28 and 15.09 real FPS across the same five-minute input sequence. The campaign target remains 30 FPS with frame generation disabled. [Measurements and saved experiments](docs/progreso-4060.md)

Marvel’s Wolverine reaches the save menu and responds to combat input on our RTX 4060 8 GB test PC. In the “Shred” tutorial it averaged **2.66 FPS at 1080p**. Horizontal dark bands remain visible across the scene. The first target is to improve the time per game frame while preserving the menu, controls and image. **30 FPS is a target.**

Proyecto abierto a colaboraciones en español o inglés. Si tienes una GPU de 8 GB, puedes ayudar repitiendo una de las escenas y compartiendo los fotogramas y el tiempo medidos.

This repository preserves the public KytyPS5-Frank v0.5.1 source and history. It adds two resolution profiles, a Windows launcher, a frame counter and the benchmark intervals below. The emulator code used for these results is Frank’s v0.5.1. Credit for the 1080p game patch goes to paulohenriquesn. [Upstream version](https://github.com/mn3ema/KytyPS5-Frank/tree/dea8213a080cb9b3e0cf3ffc1a66577a4440b3a4) · [Original patch](https://github.com/mn3ema/KytyPS5-Frank/pull/5) · [License](LICENSE)

## Results on the RTX 4060

Windows PC with an Intel Core i5-14600KF, 32 GB RAM, a desktop RTX 4060 with 8 GB VRAM, and title PPSA03671 version 01.001.005. All measurements used dynamic resolution and frame generation off.

| Scene | Setting | Game frames | Timed seconds | Mean FPS |
|---|---|---:|---:|---:|
| Shred tutorial | 1080p output | 512 | 192.343 | 2.66 |
| Shred tutorial | 720p output | 431 | 194.391 | 2.22 |
| Trask Outpost, Sprint prompt | 1080p, Windows default CPU sets | 282 | 120.001 | 2.35 |
| Trask Outpost, Sprint prompt | 1080p, P-core preference | 272 | 120.001 | 2.27 |

In Shred, the character remained at the tutorial prompt. Each output profile was measured in a separate launch with four pairs of intervals. Each pair had one interval with the experimental `exactrange` memory-read option on and one with it off. The 720p run also showed more pronounced banding. In Sprint, combat continued around the stationary player. One pair coincided with a death and checkpoint reload and is marked as excluded in the CSV. The P-core preference won three of the five remaining pairs. The launcher keeps the Windows default.

Recalculate the table with Python 3.8 or later. The summary uses total frames divided by total elapsed time. [Measured intervals](docs/rtx4060-intervals.csv)

```console
python tools/benchmark.py summary docs/rtx4060-intervals.csv
```

## Try the profiles on Windows

Use your own local dump of **PPSA03671 01.001.005** and a complete KytyPS5-Frank v0.5.1 runtime. Extract the full Windows runtime package and download or clone this repository separately. Set the two paths below to the directory containing `kyty_emulator.exe` and the game directory containing `eboot.bin`. Run the launcher from this checkout. [Upstream Windows release](https://github.com/mn3ema/KytyPS5-Frank/releases/tag/v0.5.1)

```powershell
.\tools\Start-Wolverine.ps1 -EmulatorDir 'C:\Emulators\Kyty' -GameDir 'D:\Games\Wolverine'
```

The launcher checks the game version, runs from the runtime directory so Kyty finds its existing saves and caches, and uses the 1080p output patch. Add `-Profile 720p` to compare. Both profiles advertise 1080p to the emulated TV and keep the same dynamic resolution table. Shader preparation and the transition after the logos can take several minutes. In our control run, the title and save menu appeared after a black interval.

For repeated tests with an existing disk cache, add `-FastStartup` to load shaders and pipelines as the game asks for them. First visits to a scene can stall while Kyty prepares a missing pipeline. Use the same startup mode for both sides of a comparison and let the scene settle before counting frames.

To try the experimental RTX 4060 profile, pass the path to an emulator built from this fork with `-Rtx4060Build`. The launcher uses your existing runtime directory for saves and caches. It enables the fixed buffer pool, skips clearing scratch memory before image uploads, and loads shaders on demand.

```powershell
.\tools\Start-Wolverine.ps1 -EmulatorDir 'C:\Emulators\Kyty' -GameDir 'D:\Games\Wolverine' -Rtx4060Build '.\_Build\local-rel\kyty_emulator.exe'
```

To measure a stable scene, leave the character at the same prompt with frame generation off. The capture command samples the game-frame counter in the window title twice and writes a CSV for one timed interval. Pick a fresh output filename for each run. Keep captures containing a death, loading screen or pause identified separately.

```powershell
$gameProcess = Get-Process kyty_emulator
python tools/benchmark.py capture --pid $gameProcess.Id --scene Shred --profile 1080p --seconds 60 --output shred-1080p.csv
python tools/benchmark.py summary shred-1080p.csv
```

To reproduce the memory-read alternation used in the Shred table, set `$env:KYTY_SYNC_TOGGLE = '24'` and `$env:KYTY_SYNC_TOGGLE_MODE = 'exactrange'` in a fresh PowerShell session before launching. For a 1080p versus 720p comparison, keep the same memory settings and count equal time at the same prompt.

The live sampler uses Python’s standard library and a visible Kyty window. The historical Shred intervals use Kyty’s internal flip counter. A separate window-title sample in the same runs yielded 2.65 and 2.21 FPS respectively.

## Help wanted

A repeat of “Shred” on another 8 GB card would tell us whether the resolution result holds across machines. Include the game and emulator versions, GPU and driver, CPU, output profile, frame-generation setting, measured frame count and elapsed seconds. A cropped screenshot of the scene can also help track the horizontal bands. For a code change, include a before-and-after run at the same prompt. Please share CSVs or small relevant log excerpts and keep game files, shader caches and saves on your machine. [Open an issue](https://github.com/kyva1125/KityWolverine/issues) · [Upstream build instructions](https://github.com/mn3ema/KytyPS5-Frank/tree/dea8213a080cb9b3e0cf3ffc1a66577a4440b3a4#building-from-source)
