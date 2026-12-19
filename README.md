# NgpCraft Studio

NgpCraft Studio makes **Neo Geo Pocket Color** games with the
[GB Studio](https://www.gbstudio.dev) editor. It is a fork of GB Studio
4.3.2: you build scenes, actors and scripts exactly as in GB Studio, and the
project is compiled into an NGPC ROM by the **NgpCraft V3 compiler**
(`ngpcraft-v3/`), which turns each game into C code made only of what that
game uses, then builds it with the included NgpCraft toolchain (or, if you
choose it, the official Toshiba TLCS-900 toolchain).

> Work in progress. Not affiliated with GB Studio, Chris Maltby or SNK.
>
> Join us on Discord. https://discord.gg/Xm82EVDbgj

## What works

- **GB Studio 4.3.2 compatibility**: projects open and save in the GB Studio
  format. All 151 events of GB Studio 4.3.2 are classified: 95 behave
  identically, 52 are adapted to the NGPC, 4 are refused (printer, Super
  Game Boy colours, *Weapon Attack*). The 128 engine fields are supported.
  GB Studio event plugins are compiled, and nine engine plugins are supported
  (see [Plugins](#plugins) below). *Help → NGPC differences from GB Studio*
  lists every adaptation.
- **NGPC screen and hardware**: 160 × 152 scenes (144 px GB Studio scenes
  are shown between thin bands), 4-bit colours, a native colour mode with up
  to 16 palettes taken from the PNG, a per-scene NGPC budget (tiles,
  palettes, actors).
- **NGPC planes (advanced mode)**: an optional second background on the
  front plane, with its own scroll speed (fixed, fractions or a percentage
  of the camera) and looping, previewed in the scene view through a movable
  camera window.
- **Audio**: GB Studio songs (`.uge`, `.mod`) and sound effects (FX Hammer
  `.sav`, `.vgm`) are converted for the NGPC sound chip from the editor,
  with a report of what could not be kept; NGPCraft Sound Creator songs
  (`.ngps`) can be linked directly. *Listen* builds a ROM that only plays a
  song.
- **Play and debug**: the Play window runs the ROM in a built-in NGPC
  emulator (WebAssembly), with the GB Studio debugger (breakpoints on
  events, variables, script contexts).
- **Fighting games**: a *Fighting* scene type for one-on-one fights (energy
  bars, super gauge, a person or the console at 8 levels on each side, rounds,
  training options) with its own events, and a *Fighters* editor (View menu,
  Ctrl+9) for each fighter's moves, hit boxes, projectiles and commands.
- **Templates**: *NGPC Starter* (a first 160 × 152 scene with the player),
  *NGPC Demo: Ninja Run* (a complete runner), *NGPC Demo: Versus Fight* (a
  complete versus game with two original fighters) and the two GB Studio
  samples, converted (audio and 152 px backgrounds), which build and run as
  they are.

## Plugins

GB Studio has two kinds of plugins, and NgpCraft Studio treats them differently.

- **Event plugins** add events written in JavaScript (the plugin has an
  `events` folder and no `engine` folder). They are compiled for the NGPC like
  GB Studio's own events: install them as in GB Studio. An event that uses
  something the NGPC does not have is refused at build time, with its name and
  where it is used.
- **Engine plugins** change GB Studio's engine, written in C for the Game Boy
  (the plugin has an `engine` folder). That code cannot run on the NGPC, so an
  engine plugin works only if NgpCraft has a version of it for the NGPC. The
  nine below are supported.

### How to use a supported engine plugin

1. Download the plugin **in the exact version listed below** (the editor's
   Plugin Manager does not list GB Studio's plugin repository: most of its
   engine plugins would not build).
2. Copy its folder, unmodified, into the `plugins` folder of your project, as
   in GB Studio.
3. Use its events and settings as in GB Studio, then build or play.

At build time NgpCraft recognises the plugin by the exact content of its
engine files and uses its NGPC version instead; your project is not changed.
A modified plugin, another version, or an engine plugin missing from the list
is refused, and the message names the file that differs.

### Supported engine plugins

| Plugin | Author | Version | Where to get it | Limits on the NGPC |
|---|---|---|---|---|
| Platformer+ | becomingplural | commit `eb7488b` | [GBS_PlatformerPlus](https://github.com/becomingplural/GBS_PlatformerPlus) | its state scripts are refused; a game with a scene wider or taller than 255 tiles is refused |
| Shmup Reloaded | Shin | v1.2 (for GB Studio 4.1.2) | [Shin's GB Studio lab](https://gbstudiolab.neocities.org/) | a game with a scene over 255 tiles is refused |
| Actors Pass Through Actors | Shin | 3.0 (for GB Studio 4.1.2) | [Shin's GB Studio lab](https://gbstudiolab.neocities.org/) | only the value 0 is accepted (another value, or a script that writes it, is refused) |
| CustomProjectile | | 1.3.1 (archive "4.1.2 and above") | | settings without a projectile are refused; a game with a scene over 255 tiles is refused |
| Camera Ex | Mico27 | 1.0.2 | [gbs-CameraExPlugin](https://github.com/Mico27/gbs-CameraExPlugin), GB Studio plugin repository | a game with a scene over 255 tiles is refused; scripts that write its engine fields are refused |
| Collision Ex | Mico27 | 4.3.10 | GB Studio plugin repository | *Tile Enter* and *Get Tile Collision* are refused in Point & Click scenes; a game with a scene over 255 tiles is refused |
| Fade Street | Mico27 | 4.3.4 | [gbs-fadestreet](https://github.com/Mico27/gbs-fadestreet), GB Studio plugin repository | monochrome mode, the volume event and automatic colours are refused |
| Menu Scene Type | Zone Booth (kinostl) | 1.0.0 | [GBS-Plugin---Menu-With-States](https://github.com/kinostl/GBS-Plugin---Menu-With-States), GB Studio plugin repository | text areas (*Prepare / Define Text Area*) are not supported yet; a game with a scene over 255 tiles is refused |
| Continuous Scene | Mico27 | 4.3.9 | [gbs-ContinuousScenePlugin](https://github.com/Mico27/gbs-ContinuousScenePlugin), GB Studio plugin repository | see below |

**Continuous Scene** links scenes so that the Game Boy scrolls from one into
the next. On the NGPC one scene can be up to 4095 tiles wide or tall, so the
connected scenes are **joined into one scene when the game is built**: their
pictures, collisions, actors and triggers are put side by side, and the
positions used by their scripts are moved to match. Differences: all the
actors of the joined area are loaded at once, and its tiles count as one
scene's. Refused: worlds that loop, *Remove Continuous Scene*,
*Get Scroll Offset*, and connected scenes of different types or palettes.

**Not supported**: the `engineAlt` variants that some plugins ship for
working alongside Continuous Scene, MetaTile, DynamicActor, ScreenScroll or
SceneStackEx, and every engine plugin not in the table. If you would like a
plugin to be supported, ask on Discord.

## Requirements

- **Toolchain**: the free **NgpCraft toolchain** is included and used by
  default, nothing to install. It is still in alpha: its ROMs can differ
  slightly from the Toshiba ones, a compiler bug remains possible, and the
  first build is longer (the engine is compiled once and cached). Known
  problems: the "Known issues" of its
  [CHANGELOG](https://github.com/Tixul/NgpCraft_Toolchain/blob/main/CHANGELOG.md).
- **Toshiba TLCS-900 toolchain** (`cc900`, `asm900`, `tulink`, `tuconv`),
  optional and not distributed: choose it at first start or in
  *Preferences → NgpCraft → Toolchain*, and set its folder. Linux and macOS
  run it with Wine.
- **C library**: none needed. ROMs are linked with NgpCraft's free library
  (`ngpcraft-v3/ngpcraft/lib/`, replaces the kit's `system.lib` and
  `c900ml.lib`; only the routines a game calls are pulled in). To use the
  kit's own libraries instead, set the environment variable
  `NGPCRAFT_LIB=official` (or `none`) before starting the editor.
- **Python 3.10 or later** to run the compiler from source (standard library
  only). The Windows package embeds Python.
- To work on the editor: **Node 21.7.1** (see `.nvmrc`) with Corepack
  (Yarn 4.4.1).

## Running from source

```bash
corepack enable
yarn install
yarn start
```

The editor finds the compiler in `ngpcraft-v3/`. Packages:
`yarn make:win`, `yarn make:linux`, `yarn make:mac`, `yarn make:mac-intel`
(the packaging step embeds the compiler, and Python on Windows).

## Tests

- Editor: `yarn test` (Jest). The NgpCraft tests are in `test/ngpcraft/`;
  those that build ROMs need the compiler and the Toshiba toolchain
  (`NGPC_TOSHIBA_HOME`, default `C:\t900`) and are skipped otherwise. They
  build with the Toshiba toolchain; `NGPCRAFT_TOOLCHAIN=ngpcraft` runs them
  with the NgpCraft toolchain.
- Compiler: `cd ngpcraft-v3 && python -m unittest discover -s tests`. Tests
  that build and run ROMs need `NGC_TEST_TOSHIBA`, `NGC_TEST_EMULATOR`
  (NgpCraft emulator checkout) and `NGC_TEST_BIOS` (your own BIOS dump, not
  distributed); tests that compare with GB Studio need the released GB
  Studio 4.3.2 sources (`NGPCRAFT_GBSTUDIO_REFERENCE`, see
  `ngpcraft-v3/tools/locations.py`). Without them, those tests are skipped.

## Repository layout

| Path | Content |
|---|---|
| `src/`, `test/`, `appData/` | the editor (GB Studio 4.3.2 with the NgpCraft changes); NgpCraft code is mostly under `src/**/ngpcraft/` |
| `ngpcraft-v3/` | the NgpCraft V3 compiler (Python), its tests and labs |
| `ngpcraft-player/` | sources of the Play window emulator build (`appData/wasm/ngpcraft-web` is the built copy) |
| `appData/templates/` | the starter projects: `ngpc` (*NGPC Starter*), `ngpc_ninja_run`, `ngpc_fight`, and the converted GB Studio samples `gbs2`, `gbhtml` |

Branches: `ngpcraft` is NgpCraft Studio, based on the GB Studio 4.3.2
release; `develop` follows GB Studio's own development (future 5.0, new
project format) and is not used by NgpCraft.



## License and credits

MIT. GB Studio is Copyright (c) 2019-2026 Chris Maltby and its contributors
(`LICENSE`); the NgpCraft additions are released under the same license
(`ngpcraft-v3/LICENSE`). Third-party notices: `ngpcraft-v3/ngpcraft/*LICENSE*.txt`,
`ngpcraft-v3/ngpcraft/MUSIC_NOTICE.txt`,
`appData/wasm/ngpcraft-web/THIRD_PARTY_NOTICES.txt`.

GB Studio: [gbstudio.dev](https://www.gbstudio.dev) ·
[source](https://github.com/chrismaltby/gb-studio).
