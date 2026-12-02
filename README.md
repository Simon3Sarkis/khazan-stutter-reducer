# The First Berserker: Khazan - Stutter Reducer

**Based on [Ishimura Patch](https://github.com/lukeman3000/ishimura-patch) by lukeman3000.**
This is a separate fork (its engine is called Glidepath), not Ishimura Patch and not an
official version of it. See [LICENSE](LICENSE) - Ishimura Patch's license, included
unchanged as it requires.

Unofficial fan-made fix. Not affiliated with or endorsed by NEXON, Neople or Epic Games.

Reduces the stutter in The First Berserker: Khazan (PC, **DirectX 12**, Unreal Engine 4),
from the very first launch: the shader compile hitches while playing, and the hitches
when the game creates or re-creates a lot of GPU memory in one frame.

It reduces stutter; it does not remove every last hitch. See "Known limits".

## Results (RTX 4090, Ryzen 9 9950X3D, one PC)

Cold boots - no shader cache anywhere (driver cache emptied, no recording) - loading
the same save and playing the same route:

| | DirectX 12, earlier builds without building ahead | This release |
|---|---|---|
| Stalls as the level comes in | 870-1,200 ms | under 125 ms |
| Shader compiles landing on a frame, while playing | 130-830 ms each | none over 50 ms |
| Worst frame per 30 s of steady play (average 6-7 ms) | - | 11-25 ms |

Tested on one PC so far. Reports from other hardware are welcome - attach `glidepath.log`.

## Install

1. **Switch the game to DirectX 12** (it starts in DirectX 11, where this fix does
   nothing). Open
   `%LOCALAPPDATA%\BBQ\Saved\Config\WindowsNoEditor\GameUserSettings.ini` and set

   ```
   [D3DRHIPreference]
   bUseD3D12InGame=True
   ```

2. Download the latest release.
3. Copy `winmm.dll`, `glidepath.ini` and `glidepath_recipes.bin` into
   `The First Berserker Khazan\BBQ\Binaries\Win64\` (the folder with
   `BBQ-Win64-Shipping.exe`).
4. Play. `glidepath.log` in the same folder shows what was applied.

The first loading screen is CPU-heavy: thousands of shader pipelines are built there
instead of while you play.

**Uninstall:** delete `winmm.dll`, `glidepath.ini`, `glidepath_recipes.bin` and
`glidepath_pipelines.bin` from that folder. If
`%LOCALAPPDATA%\BBQ\Saved\Config\WindowsNoEditor\Engine.ini` has a block ending in
`; --- end of Glidepath's settings ---`, delete that block. Set `bUseD3D12InGame` back
to `False` if you want DirectX 11 again.

Remove other stutter fixes first: SCSKiller installs a `d3d12.dll` in the same folder
and also holds pipelines - two tools doing that at once isn't tested.

## How it works

On DirectX 11 a tool like DXVK-gplasync sees every shader as the game loads it. On
DirectX 12 the game only says which shaders go together (a "pipeline") at the moment
it first draws with them, and the driver compiles right then - the hitch. This fix
gets ahead of that in four ways:

- **Building ahead from a recipe file.** `glidepath_recipes.bin` lists the pipelines
  the game is known to ask for: their settings and the hashes of their shaders. It
  holds none of the game's shader code. While the game loads a level, the fix finds
  those shaders in the game's own memory - including the copies Unreal keeps
  compressed until first use - and builds each pipeline in the background before the
  game asks for it.
- **Guessing compute pipelines nobody recorded.** In this game a compute pipeline is
  fully determined by its shader, so every compute shader that shows up in memory gets
  its pipeline built ahead, listed or not. This covers areas nobody played while the
  recipe file was made.
- **Stand-ins for graphics pipelines.** A graphics pipeline that still isn't ready
  gets a stand-in at once and the real one compiles in the background; what it draws
  appears a few frames late the first time, instead of the frame stalling. Compute
  pipelines are never stood in for - in this game that hung the GPU or left lasting
  glitches.
- **Recording and preloading.** Every pipeline the game builds on your PC is recorded
  in `glidepath_pipelines.bin` (beside the DLL, around 60-100 MB, never shared) and
  preloaded at the next launch.

And for the memory side:

- **GPU memory suballocation** (from Ishimura Patch): the game's GPU memory requests
  are carved out of a few large blocks made ahead of time, instead of each one being a
  slow round trip to Windows and the driver. The blocks may take up to 40% of the
  graphics memory Windows gives the game, and none is added once the card is at 90% of
  its budget.
- **Render targets in the pool.** Khazan re-creates about 1 GB of render targets in one
  frame at times (pairs of ~50 ms hitches). They come from the pool too, and the fix
  initializes each one before the game uses it.
- **Engine settings at every launch**: a few settings are written into the game's
  `Engine.ini` before the engine reads it: NVIDIA Aftermath crash tracking off,
  smoother streaming, shaders created at level load.
- Logs every hitch to `glidepath.log`, with what caused it, and saves a report if the
  GPU crashes.

Nothing in the game's files or code is modified. The fix hooks only Direct3D 12.

## Known limits

- **Game updates.** `glidepath_recipes.bin` was made with the game's
  `BBQ-Win64-Shipping.exe` of 332,750,768 bytes. With another version of the game the
  file is not used (the log says so) and building ahead is off until a new file is
  released; stand-ins, recording, preloading and the memory fixes keep working.
- **Coverage.** The recipe file comes from the areas played while making it (the
  early game). Further in, graphics pipelines fall to the stand-ins (brief pop-in the
  first time) and compute pipelines to the guessing. A compute shader the game uses
  within a second or two of loading it can still cost one hitch, once.
- **Other settings and hardware.** Pipelines can differ with graphics settings; the
  ones the file doesn't match are handled like unrecorded ones.
- A few frames of 40-120 ms remain while a level comes in after a loading screen.
- Holding the pipelines costs about 1-1.5 GB of RAM. While playing, a light background
  scan of the game's memory runs every few seconds.
- The game's protection module replaces DXGI's present function; frame times in the log
  are then measured from the kernel's present calls instead. This needs nothing from
  you.

## Settings

Everything is in `glidepath.ini`. **F9** switches the memory fix on and off while
playing (rising chime = on), **F8** marks a stutter in the log.

- `[Shaders] Async = 0` turns the stand-ins off (if you see flicker or missing objects
  for more than a moment).
- `[Shaders] Ahead = 0` turns building ahead off; `AheadCompute = 0` only the guessing.
- `[Fix] SuballocateRenderTargets = 0` leaves render targets to the game.

## Building

`build.bat` (Visual Studio or Build Tools 2022, "Desktop development with C++").
Output: `dist\winmm.dll` (and the same file as `dist\version.dll`).

Making a recipe file from your own play: `python tools/make_recipes.py
glidepath_pipelines.bin glidepath_recipes.bin` (and `tools/merge_recordings.py` to
combine several recordings first). Recipe files with wider coverage are welcome.

## Changes from Ishimura Patch

Marked `GLIDEPATH` in the source.

- Loads as `winmm.dll` or `version.dll` (`proxy.cpp`; export list generated by
  `tools/gen_proxy.py` from Windows' own DLLs) and passes their functions through.
- `ue5.cpp`: writes the game's `Engine.ini` at launch from `[UE.SystemSettings]`, as
  one block that is replaced whole each time.
- `pso.cpp`: records the game's pipelines, preloads them at the next launch, hands
  back pipelines that already exist; stand-in pipelines (`[Shaders] Async`).
- Extra memory pools for zero-filled requests and an automatic pool cap.
- `sampler.cpp`, `uecon.cpp`, `input.cpp`: a hitch recorder, an experimental
  console-variable setter and a controller recorder for test runs, all off in this
  profile.
- Dead Space / Frostbite-only parts left out: engine settings in memory
  (`frostbite.h`), the texture pool cap, the data read throttle, the development
  probe. Reflex is left to the game.
- This game's profile: `profiles/Khazan.ini`.
- 0.5.0 (this game):
  - `[Shaders] Ahead`: pipelines built ahead of the game from a recipe file
    (`tools/make_recipes.py`), with the shaders found by scanning the game's working
    set for DXBC containers - plain or LZ4-compressed the way Unreal Engine 4 keeps
    them - and checked by CRC or by the container's own checksum.
  - `[Shaders] AheadCompute`: compute pipelines built for compute shaders no recipe
    names (root signature chosen by the shader's constant-buffer count, a rule the
    recipe file carries).
  - `[Fix] SuballocateRenderTargets`: render targets and depth buffers placed in the
    pool and initialized (`DiscardResource`) at the front of the game's own queue.
  - Frame timing from the kernel's present calls when something else takes over
    DXGI's Present.

## Credits

- Ishimura Patch by lukeman3000 - the D3D12 suballocation, logging and crash report
  this is built on: https://github.com/lukeman3000/ishimura-patch
- MinHook by Tsuda Kageyu (`third_party/minhook`, its own license).
