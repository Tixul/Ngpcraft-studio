# NgpCraft Studio - update

## New: engine plugins from the GB Studio community

Engine plugins carry Game Boy C code, so they cannot run as they are on the Neo Geo Pocket.
NgpCraft Studio now supports **nine** of them. Install a plugin as in GB Studio (its folder,
unmodified, in the project's `plugins` folder): the build recognises it and uses its NGPC version.
Your events, settings and scripts stay the same.

- **Camera Ex** (Mico27, 1.0.2): the camera locks onto any actor or the middle of several actors,
  with smooth transitions and straight-line moves.
- **Collision Ex** (Mico27, 4.3.10): a player collision mask, a Get Tile Collision event and the
  spare collision tile values.
- **Fade Street** (Mico27, 4.3.4): palette animation and custom fades.
- **Menu Scene Type** (Zone Booth, 1.0.0): a scene type that turns a scene into a menu, with its
  events. Text areas are not supported yet.
- **Continuous Scene** (Mico27, 4.3.9): scenes connected for a large overworld. On the NGPC one scene
  can span up to 4095 tiles, so the connected scenes are **joined into one scene when the game is
  built**. Your project in the editor does not change.

They join Platformer+, Shmup Reloaded, CustomProjectile and Actors Pass Through Actors.
How to install them, the exact versions and what each one cannot do on the NGPC: the
[Plugins](https://github.com/Tixul/Ngpcraft-studio#plugins) section of the README, and
**Help > NGPC differences from GB Studio, section 28** in the Studio. A modified plugin or another version is refused with a message that says why.

## Fighting games

- **A fighter editor**: a new "Fighters" section (View menu, Ctrl+9), shown when the project has a
  fighting scene. Edit each fighter's moves, hit boxes, projectiles and commands, with a preview of
  the fighter as in the game, undo, and saving with the project.
- **Fights in any project**: a fighting scene can be added to a project made from another starter, or
  imported from GB Studio in GB Studio colours. Several fixes came from these tests: fighters and
  energy bars now always show in the picture's own colours, a project without a player sprite can
  still build a fight, and large games with a save no longer refuse to build.

## NgpCraft toolchain

- The free NgpCraft toolchain shipped with the Studio is updated (0.1.0-alpha+2026-12-19). It fixes
  several wrong builds: a projectile's removal script that never ran, a platform game stuck at start,
  the music of the GB Studio 2 demo that did not compile, and the debug build. The starters and the
  plugins above now give the same screen as with the Toshiba toolchain.
- The Toshiba toolchain stays available in Preferences > NgpCraft.
