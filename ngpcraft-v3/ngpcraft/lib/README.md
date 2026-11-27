# ngpcraft/lib — NgpCraft free library

`ngpcraft.lib` (vendor `.lib` format) replaces the original kit's proprietary `system.lib` and
`c900ml.lib`: BIOS helpers, 32-bit multiply/divide helpers (`C9H_*`), `float`/`double` helpers and
the C library. Written from scratch, MIT licensed. Sources, tests and notes:
https://github.com/Tixul/NgpCraft_Toolchain (`toolchain/lib`).

`build-rom` links it LAST: the linker only takes the modules whose symbols the game still needs,
so a game that needs none of them gets exactly the same ROM, and the link audit accepts only the
modules actually pulled (they are listed in `build-report.json`, `library.modules`).

Choosing the library (`build-rom --lib`, or the `NGPCRAFT_LIB` environment variable):

| Value | Linked |
|---|---|
| `ngpcraft` (default) | this file |
| `official` | `c900ml.lib` (required) and `system.lib` (if present) from your Toshiba toolchain folder or its `LIB` folder |
| `none` | no library |
