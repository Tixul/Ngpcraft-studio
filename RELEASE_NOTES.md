# NgpCraft Studio - what's new since v4.1

## Play window

- **The built-in player is updated** to the latest NgpCraft emulator core, from new measurements
  made on a real console. A game tested in the Studio now shows more of what the console shows:
  - sprites disappear when a program uses video RAM too much while the picture is drawn;
  - a colour changed in the middle of a line splits that line;
  - video RAM accesses, code running from RAM and micro-DMA transfers take the time they take
    on the console.
- If sprites now vanish or flicker in your own C or assembly code, move its video RAM copies to the
  vertical blank. The console does the same thing.
