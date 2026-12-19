"""Translated Fade Street engine plugin (Mico27 / Gearfo, MIT, 4.3.4): docs/M8_PLUGINS_TRADUITS.md § 3 sexies.

The plugin moves every colour change of GB Studio's engine into scripts:
- data_manager.c: load_scene no longer loads the scene's palettes (the buffers
  keep what they held);
- fade_manager.c: fade_init sets the 64 colours of both buffers to white
  (0xFFFF) and waits a VBlank; fade_in, fade_out, fade_update and their modal
  forms do nothing (the plugin's events fade by loading palettes in steps);
- vm_palette.c: VM_LOAD_PALETTE always fills the buffer of its type
  (.PALETTE_BKG, otherwise the sprite buffer), commit or not, and flags it;
- interrupts.c: the VBlank interrupt copies a flagged buffer to the CGB
  palette RAM;
- fade_street.c: three VM_CALL_NATIVE functions, one colour of one palette
  now (set_single_bkg_colour, set_single_sprite_colour) and every colour of
  both buffers (set_all_palettes).

NGPC translation (gbvm.c):
- the two GB buffers are kept as such (ngc_fs_bkg, ngc_fs_spr, RGB555); each
  write also converts what it changed into the K2GE shadow through the
  scene's palette map (palette_load: every background slot is compiled by
  identity when the plugin is present), so the VBlank only copies words;
- the copy runs at the end of the frame, after its VBlank wait
  (ngc_vm_frame_end), where the scene engine ends every picture;
- a scene load converts both buffers through the new scene's map before
  publishing (ngc_fs_scene), the scene's own colours are not shown;
- fade_init and the fade functions are the plugin's; the scene engine's fade
  state stays at "faded in", never running.

Not delivered (refused where used): a mono project (DMG path); the NGPC
colour variants and recycled palettes (they write scene colours the buffers do
not hold); the Fade Street volume event (NR50 has no counterpart in the Z80
music driver).
"""
from .compiler import CompileError

ID = "fade_street"
# fade_street.c VM_CALL_NATIVE entry points (platform_callbacks.CALL_NATIVES).
CALL = ("set_single_sprite_colour", "set_single_bkg_colour", "set_all_palettes")
# GBVM DMG_palette: written by the plugin's events in a mixed-mode project,
# in the branch is_CGB skips (assembler.ENGINE_MEMORY, emit.MEMORY_POINTER).
DMG_MEMORY = "DMG_palette"


def active(project):
    return ID in getattr(project, "translated", {})


def support(project, text):
    """None (GB Studio's palettes and fades), or the natives the scripts call."""
    if not active(project):
        return None
    refused = []
    if project.settings.get("colorMode") == "mono":
        refused.append("a mono project (Fade Street's DMG path) is not delivered")
    if "_NR50_REG" in text:
        refused.append("the Fade Street volume event writes NR50_REG: no counterpart in the NGPC music driver")
    from .native_color import is_native
    backgrounds = {res["id"]: res for _, res in project.by_type.get("background", ())}
    for scene in project.scenes:
        bg = backgrounds.get(scene.get("backgroundId")) or {}
        if scene.get("type") == "FIGHTING" or bg.get("autoColor") or (bg and is_native(project, bg["id"])):
            refused.append(f"scene {scene.get('name')}: its background is drawn in its own colours (automatic or "
                           "native colour, or a fight), not in the GB palette slots Fade Street's buffers hold")
    if refused:
        raise CompileError("translated Fade Street: " + "\n  ".join(refused))
    return {"natives": [name for name in CALL if f"b_{name}" in text]}


def check_scene(where, color_variants, recycled):
    refused = []
    if color_variants:
        refused.append("NGPC background colour variants")
    if recycled:
        refused.append("recycled palettes (more K2GE palettes than the planes hold)")
    if refused:
        raise CompileError(f"{where}: translated Fade Street with " + ", ".join(refused) +
                           ": they write the scene's colours, which Fade Street's buffers do not hold")


def functions():
    """fade_manager.c as the plugin patches it (fade_init, then empty bodies)."""
    return {
        "fade_init": ("static void fade_init(void) {\n"
                      "    /* reset all palettes to white */\n"
                      "    ngc_fs_boot();\n"
                      "}\n"),
        "fade_in": "static void fade_in(void) {\n}\n",
        "fade_out": "static void fade_out(void) {\n}\n",
        "fade_update": "static void fade_update(void) {\n}\n",
        "fade_in_modal": "static void fade_in_modal(void) {\n}\n",
        "fade_out_modal": "static void fade_out_modal(void) {\n}\n",
    }


# The scene engine's fade state, as emit.FADE_SUPPORT_TEMPLATE declares it, for
# the code that reads it (boot, ngc_palette_show, ngc_palette_hidden): never
# running, always faded in. ApplyPaletteChangeColor publishes the shadow.
FADE_STATE = r"""/* fade_manager.c globals: Fade Street keeps fade_frames_per_step and
 * fade_style; the rest stands still (never fading, faded in). */
static UBYTE fade_running;
static UBYTE fade_frames_per_step;
static UBYTE fade_timer;
static UBYTE fade_style;
static UBYTE fade_frame;
static FADE_DIRECTION fade_direction;
#define fade_isfading() (fade_running)
static UWORD ngc_palette_shadow[193];
static UBYTE ngc_staged_step;
static UBYTE ngc_staged_style;
static void ngc_fs_publish(void);
static void ApplyPaletteChangeColor(UBYTE index)
{
    (void)index;
    ngc_fs_publish();
}
"""


def fade_state(public):
    text = FADE_STATE
    if public:
        text = text.replace("static UWORD ngc_palette_shadow[193];", "UWORD ngc_palette_shadow[193];")
    return text


def frame_end(source):
    """emit.FRAME_WAIT_SUPPORT with interrupts.c's palette copy after the frame's
    last VBlank wait (the scene engine ends every picture there)."""
    tail = "    ngc_tick_frame = ngc_frame;\n#endif\n}\n"
    if source.count(tail) != 1:
        raise CompileError("Fade Street: ngc_vm_frame_end changed")
    return ("static void ngc_fs_push(void);\n" +
            source.replace(tail, "    ngc_tick_frame = ngc_frame;\n#endif\n"
                                 "    ngc_fs_push();  /* interrupts.c VBL_isr: Fade Street's palette copy */\n}\n"))


def source(maps, *, scenes, single_shadow, natives, dmg):
    """C89 for gbvm.c: the buffers, their conversion into the K2GE shadow, the
    VBlank copy, vm_load_palette and the natives. maps: per scene index, the
    (shadow index, slot, GB index) entries (palette_load.map_bytes)."""
    from .palette_load import map_bytes
    data, starts = [], []
    for entries in maps:
        starts.append(len(data))
        data += map_bytes(entries)
    if len(data) > 65535:
        raise CompileError("palette map: more than 64 KiB")
    scene = "ngc_scene" if scenes else "0u"
    c = ["/* Fade Street (Mico27 / Gearfo, MIT), docs/M8_PLUGINS_TRADUITS.md: GB Studio's",
         " * BkgPalette / SprPalette (RGB555), kept as such; each change is converted",
         " * into the K2GE shadow (RGB555 >> 1 per channel = rgb444) through the scene's",
         " * map (shadow index, slot << 2 | colour = the buffer index). */",
         *(["extern unsigned char ngc_scene;"] if scenes else []),
         *(["static UWORD ngc_palette_shadow[193];"] if single_shadow else []),
         *(["static UBYTE ngc_fs_dmg[3];  /* DMG_palette: the DMG branch is_CGB skips */"] if dmg else []),
         f"static const UBYTE ngc_palette_map[{len(data)}] = {{{', '.join(f'{v}u' for v in data)}}};",
         f"static const UWORD ngc_palette_map_at[{len(starts)}] = {{{', '.join(f'{v}u' for v in starts)}}};",
         "static UWORD ngc_fs_bkg[32];", "static UWORD ngc_fs_spr[32];",
         "static UBYTE ngc_fs_refresh;  /* refresh_bkg_palettes || refresh_obj_palettes */",
         "static UWORD ngc_fs_rgb(UWORD c)", "{",
         "    return (UWORD)(((c >> 1) & 0x000Fu) | (((c >> 6) & 0x000Fu) << 4) | (((c >> 11) & 0x000Fu) << 8));", "}",
         "/* The scene's K2GE words of the background slots in `mask`. */",
         "static void ngc_fs_bkg_words(UBYTE mask)", "{", "    const UBYTE * map;", "    UBYTE count;",
         f"    map = ngc_palette_map + ngc_palette_map_at[{scene}];",
         "    for (count = *map++; count != 0u; --count, map += 2) {",
         "        if (!(mask & (UBYTE)(1u << (map[1] >> 2)))) continue;",
         "        ngc_palette_shadow[map[0]] = ngc_fs_rgb(ngc_fs_bkg[map[1]]);",
         "    }", "}",
         "/* GB sprite slot k is K2GE sprite palette k, colours 1..3 (palette_load). */",
         "static void ngc_fs_spr_words(UBYTE mask)", "{", "    UBYTE i;", "    UBYTE j;",
         "    for (i = 0u; i < 8u; ++i) {",
         "        if (!(mask & (UBYTE)(1u << i))) continue;",
         "        for (j = 1u; j < 4u; ++j) ngc_palette_shadow[(i << 2) + j] = ngc_fs_rgb(ngc_fs_spr[(i << 2) + j]);",
         "    }", "}",
         "/* data_manager.c load_scene loads no palette: the new scene's words take",
         " * the buffers' colours (game.c, before the scene is published). */",
         "void ngc_fs_scene(void)", "{", "    ngc_fs_bkg_words(0xFFu);", "    ngc_fs_spr_words(0xFFu);", "}",
         "static void ngc_fs_publish(void)", "{", "    const UWORD * src;", "    volatile UWORD * dst;", "    UBYTE n;",
         "    src = ngc_palette_shadow;", "    dst = (volatile UWORD *)0x8200;",
         "    for (n = 192u; n != 0u; --n) *dst++ = *src++;", "    *(volatile UWORD *)0x83E0 = *src;", "}",
         "/* interrupts.c VBL_isr: a flagged buffer reaches the palette RAM. */",
         "static void ngc_fs_push(void)", "{",
         "    if (!ngc_fs_refresh) return;", "    ngc_fs_refresh = 0u;", "    ngc_fs_publish();", "}",
         "/* fade_manager.c fade_init: both buffers white (memset 0xFF), flagged, then",
         " * wait_vbl_done (the VBlank copies them). */",
         "static void ngc_fs_boot(void)", "{", "    UBYTE n;",
         "    for (n = 0u; n < 32u; ++n) { ngc_fs_bkg[n] = 0xFFFFu; ngc_fs_spr[n] = 0xFFFFu; }",
         *(["    /* The scene engine loaded the scene: its words outside the map stay. */",
            "    for (n = 0u; n < 192u; ++n) ngc_palette_shadow[n] = ((volatile UWORD *)0x8200)[n];",
            "    ngc_palette_shadow[192] = *(volatile UWORD *)0x83E0;",
            "    ngc_fs_scene();                 /* the map's words: white */"] if not scenes else
           ["    for (n = 0u; n < 193u; ++n) ngc_palette_shadow[n] = 0x0FFFu;  /* no scene yet */"]),
         "    ngc_fs_refresh = 1u;", "    wait_vbl_done();", "    ngc_fs_push();", "}",
         "/* vm_palette.c vm_load_palette as Fade Street patches it: the buffer of the",
         " * type (.PALETTE_BKG, otherwise sprites) takes each slot of the mask (CGB:",
         " * MemcpyBanked of one palette_entry_t), commit or not, and is flagged. */",
         "static void vm_load_palette(SCRIPT_CTX * THIS, UBYTE mask, UBYTE options)", "{",
         "    const UBYTE * src;", "    UWORD * dest;", "    UBYTE i;", "    UBYTE j;",
         "    src = THIS->PC;", "    dest = (options & 2u) ? ngc_fs_bkg : ngc_fs_spr;",
         "    for (i = 0u; i < 8u; ++i, dest += 4) {",
         "        if (!(mask & (UBYTE)(1u << i))) continue;",
         "        for (j = 0u; j < 4u; ++j, src += 2) dest[j] = (UWORD)((UWORD)src[0] | ((UWORD)src[1] << 8));",
         "    }",
         "    THIS->PC = (UBYTE *)src;",
         "    if (options & 2u) ngc_fs_bkg_words(mask); else ngc_fs_spr_words(mask);",
         "    ngc_fs_refresh = 1u;", "}"]
    if natives:
        c += ["#ifndef FN_ARG0", "#define FN_ARG0 (-1)", "#define FN_ARG1 (-2)", "#endif",
              "#ifndef FN_ARG2", "#define FN_ARG2 (-3)", "#endif",
              "#ifndef VM_REF_TO_PTR",
              "#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))",
              "#endif"]
    if "set_single_sprite_colour" in natives or "set_single_bkg_colour" in natives:
        c += ["/* fade_street.c set_single_*_colour: palette FN_ARG0, colour FN_ARG1 (their low",
              " * byte), RGB555 FN_ARG2; the palette RAM now, and the buffer. NGPC: palette and",
              " * colour wrapped to 0..7 and 0..3 (the GB writes past its 64-colour buffer). */"]
    if "set_single_bkg_colour" in natives:
        c += ["static void set_single_bkg_colour(SCRIPT_CTX * THIS)", "{",
              "    UBYTE at;", "    UWORD rgb;", "    const UBYTE * map;", "    UBYTE count;",
              "    at = (UBYTE)((((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG0) & 7u) << 2) | ((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1) & 3u));",
              "    ngc_fs_bkg[at] = *(UWORD *)VM_REF_TO_PTR(FN_ARG2);", "    rgb = ngc_fs_rgb(ngc_fs_bkg[at]);",
              f"    map = ngc_palette_map + ngc_palette_map_at[{scene}];",
              "    for (count = *map++; count != 0u; --count, map += 2) {",
              "        if (map[1] != at) continue;",
              "        ngc_palette_shadow[map[0]] = rgb;",
              "        if (map[0] == 192u) *(volatile UWORD *)0x83E0 = rgb;",
              "        else ((volatile UWORD *)0x8200)[map[0]] = rgb;",
              "    }", "}"]
    if "set_single_sprite_colour" in natives:
        c += ["static void set_single_sprite_colour(SCRIPT_CTX * THIS)", "{",
              "    UBYTE at;", "    UWORD rgb;",
              "    at = (UBYTE)((((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG0) & 7u) << 2) | ((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1) & 3u));",
              "    ngc_fs_spr[at] = *(UWORD *)VM_REF_TO_PTR(FN_ARG2);",
              "    if (!(at & 3u)) return;          /* colour 0: transparent on the K2GE */",
              "    rgb = ngc_fs_rgb(ngc_fs_spr[at]);",
              "    ngc_palette_shadow[at] = rgb;", "    ((volatile UWORD *)0x8200)[at] = rgb;", "}"]
    if "set_all_palettes" in natives:
        c += ["/* fade_street.c set_all_palettes: the 64 colours, both buffers flagged. */",
              "static void set_all_palettes(SCRIPT_CTX * THIS)", "{", "    UWORD c;", "    UBYTE n;",
              "    c = *(UWORD *)VM_REF_TO_PTR(FN_ARG0);",
              "    for (n = 0u; n < 32u; ++n) { ngc_fs_spr[n] = c; ngc_fs_bkg[n] = c; }",
              "    ngc_fs_scene();", "    ngc_fs_refresh = 1u;", "}"]
    return "\n".join(c) + "\n"


def public_symbols():
    return ["ngc_fs_scene"]
