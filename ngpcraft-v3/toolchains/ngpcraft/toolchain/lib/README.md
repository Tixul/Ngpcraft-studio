# NgpCraft library (`ngpcraft.t9lib`)

A free replacement for the two proprietary libraries of the original Neo Geo Pocket
development kit, so that a game can be built from source with no vendor file at all:

| Original | Replaced by | Contents |
|---|---|---|
| `system.lib` | `src/system/` | `SYSTEM_CALL`, `SYS_PATCH`, `WRITE_FLASH_RAM`, `CLR_FLASH_RAM`, `FLASH_M_READ`, `INT_LV_SET`, `INT_LV_CLR`, `WAVE_OUT` |
| C runtime (32-bit) | `src/runtime/` | `C9H_mullu` `C9H_mulls` `C9H_divlu` `C9H_divls` `C9H_remlu` `C9H_remls` |
| floating point | `src/float/` | every helper the compiler calls for `float`, `double` and `long double` (arithmetic, negation, comparisons, conversions) |
| C library | `src/libc/` | `string.h`, `ctype.h`, `stdlib.h` (incl. `malloc`, `qsort`, `strtol`, `strtod`...), `stdio.h` (`sprintf`, `vsprintf`, `sscanf`), `math.h`, `errno`, `assert` |

Headers are in `include/`. `ngpcraft build` links the library automatically, LAST: a module is
pulled in only when a symbol is still missing, so a project that defines a function itself
keeps its own. A makefile that asks for `system.lib` or `c900ml.lib` needs nothing more.

Rebuild it with `python construire.py` (in the release package it rewrites `ngpcraft.t9lib`
next to this file; it uses the compiler and assembler of `toolchain/v2`).

## With the original Toshiba tools (`ngpcraft.lib`)

`ngpcraft.lib` is the same library in the format of the original kit (the format of
`system.lib` and `c900ml.lib`), for projects still built with `cc900` + `tulink`: link it in
their place. It is assembled from the very same code as `ngpcraft.t9lib`; every test gives the
same results and the same cycle counts with either file. `python deployer_projet.py PROJECT`
puts it in a project made from the NgpCraft base template (`lib/ngpcraft.lib`, the headers in
`lib/include/`, and a makefile variable `NGPC_LIB` — `ngpcraft` (default), `official` (the kit's
`c900ml.lib` and `system.lib`) or `none` — also set by a `SET NGPC_LIB=` line in `build.bat`): a
project that calls none of its routines gets exactly the same ROM. `ngpcraft build --lib
official|none` gives the same choice with the NgpCraft toolchain. `python construire_toshiba.py` rebuilds
it (needs the original kit's `asm900` and `tulib`, `THOME`).

## Written from scratch

Only the INTERFACES come from the original kit: symbol names, calling conventions and
parameter sizes, from its documentation (`SysLib`, `SysCall`, `FlashMem` manuals) and from the
code its compiler emits. Behaviour was measured from outside, by calling the original routines
in an emulator and recording what they return and write. No line of the original sources or
binaries was read or copied.

## Calling conventions (same as the original kit)

- C functions: arguments on the stack, result in `HL` (int) / `XHL` (long, pointer, 4-byte
  struct); a `double` result (and a struct larger than 4 bytes) goes through a hidden pointer
  passed FIRST. As with the original compiler ("all registers except XIZ is destroyed"), a C
  function keeps only `XIZ`; the library's C functions written in assembly follow the same
  rule.
- 32-bit helpers: `XWA` = a, `XBC` = b, result in `XHL`; `XIX XIY XIZ` kept (`XBC` too for the
  multiplications), like the original ones (the compiler calls them implicitly).
- Floating helpers: pointers in `XWA` (destination), `XBC`, `XDE`; `XIX XIY XIZ` kept.
- `system.lib` routines: parameters in register bank 3 (see `include/ngpc_system.h`).
- As in the original kit, these counts are 32 bits (`unsigned long`), not `size_t` (16 bits):
  `strncpy` `strncat` `strnset` `memicmp` `strnicmp`, `count`/`size` of `qsort` `bsearch`
  `lfind` `lsearch`, the sizes of `malloc` `calloc` `realloc`.

## Behaviour

The original behaviour is kept where a program could depend on it: `rand()` gives the same
sequence, `stricmp` compares in upper case, `memccpy` returns a pointer into the source, the
end pointer of `strtol` follows the original rules, `%p` prints an `unsigned int`, and floating
point has no special values (exponent 0 = zero, all-ones exponent = ordinary, overflow =
+/- largest number, underflow = +0, round to nearest with ties away from zero for `float` /
`double`, to even for `long double`).

Where the original is wrong, this library is correct instead:
- `float`/`double` addition is exactly rounded (the original loses precision in about 3 % of
  additions, and often for `long double`);
- `printf` floating conversions are exact (`%.2f` of 0.125, `%f` of 9.9995, numbers above
  10^17...); `strtod`, `atof` and `scanf("%f")` read the decimal part (the original stops at the
  point) and are correctly rounded;
- `sscanf("%i")` returns 1 for one conversion (the original returns 2);
- `fmod` is exact; `pow`, `log10`, `atan`, `asin`, `acos`, `atan2` are computed in extended
  precision with a single final rounding; every `math.h` function measured is within one unit
  in the last place (two for `cosh`), and never less accurate than the original.
- Programs compiled by the original compiler with the original headers link too: the
  `ctype.h` macros' table `__ctype` (same layout, same results) and the "far" memory
  functions (`_fmemcpy`...) are provided.

Known differences and limits:
- `long double` results near the ends of its exponent range (beyond 10^+-4900) differ: the
  original wraps its 16-bit exponent there.
- Speed: on average every routine measured is as fast as the original or faster (`double`
  arithmetic 1.4 to 2.6 times faster, `sprintf` about 8 times, `math.h` 1.5 to 3 times, string
  functions 1.2 to 4 times). A few rare corners take a few cycles more: `is*()` on a negative
  value, `isalnum`/`isxdigit` on a lowercase letter, `strchr` when the character is the first
  one, `memmove` of a single byte to an odd address or onto itself.
- Stack: every routine uses as much stack as the original or less, except `long double`
  add/mul/div given an unnormalized operand (never produced by C code) and the unsigned 32-bit
  division helper (4 bytes).
- `bsearch`: the original steps through the array two elements at a time from the start; this
  one does the same for its first probes, then a binary search (same results).
- `sprintf`, `sscanf`, `strtod` and the `math.h` functions keep their work in static
  variables: do not call them from an interrupt while the main program uses them.
- Domain errors set `errno` (`EDOM`) but return a different value than the original:
  `pow(-2, 0.5)` gives 0 and `pow(0, -1)` the largest double (the original gives 1).
- `FLASH_M_READ` uses the standard flash identification sequence (debug-only routine).
- `malloc` places its heap after the program's data and refuses to come within 512 bytes of
  the stack.
