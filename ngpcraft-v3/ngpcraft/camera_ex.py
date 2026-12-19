"""Translated Camera Ex engine plugin (Mico27, MIT): docs/M8_PLUGINS_TRADUITS.md § 3 quater.

The plugin patches GBVM camera.c: camera_update() delegates to camera_ex_update()
(camera_ex.c), which follows a list of actors (one, or the midpoint / average of
up to 8) instead of the player, and eases the camera towards the position the
stock camera would snap to (camera_step_towards, 4 paths). Its VM entry points
(vm_camera_ex.c) are four VM_CALL_NATIVE natives and one VM_INVOKE native.

Translation, on the V3 scene engine (scene_actors.c, ngc_camera_update):
- the follow state and camera_step_towards live in scene_actors.c, beside the
  stock camera; ngc_camera_update gets camera_ex_update's body (same order of
  operations, same 16-bit unsigned arithmetic, PX_TO_SUBPX = << 5);
- the natives (gbvm.c) pop their arguments and call the public ngc_camx_*
  functions of scene_actors.c; camera_move_to_frames calls ngc_camx_move;
- camera_reset (every scene load) = ngc_actors_load's camera reset, plus
  camera_ex_reset;
- only what the project uses is emitted: without a Camera Ex native in the
  reachable scripts and with a default smoothing speed of 0, the camera is the
  stock one (byte for byte: camera_ex_update then reduces to camera_update).

Not delivered (refused where used): the wide world (world.py, 32-bit camera),
scripts writing the plugin's engine fields (Engine Field Update / GBVM).
"""
from .compiler import CompileError

ID = "camera_ex"
# vm_camera_ex.c entry points called with VM_CALL_NATIVE (platform_callbacks.CALL_NATIVES).
CALL = ("vm_camera_targets_begin", "vm_camera_target_add", "vm_camera_set_smooth", "vm_camera_set_lock")
# vm_camera_ex.c VM_INVOKE handler (assembler.NATIVES).
INVOKE = "camera_move_to_frames"
MAX_TARGETS = 8                     # camera_ex.h CAMERA_EX_MAX_TARGETS
FIELDS = ("camera_default_smooth_speed", "camera_default_smooth_mode")


def active(project):
    return ID in getattr(project, "translated", {})


def support(project, text):
    """None (stock camera), or what the export needs: natives called, invoke used,
    the plugin's two defines and its two engine fields (constants)."""
    natives = tuple(n for n in CALL if f"b_{n}" in text)
    invoke = f"b_{INVOKE}" in text
    if not active(project):
        if natives or invoke:
            raise CompileError("Camera Ex natives called without the Camera Ex engine plugin")
        return None
    from .gbvm.emit import engine_field
    from .translated import _writers
    refused = [f"{where} writes {key}: not delivered on the NGPC yet (the plugin's default is a constant here)"
               for key in FIELDS for where in _writers(project, key)]
    if refused:
        raise CompileError("translated Camera Ex: " + "\n  ".join(refused))
    speed, mode = (int(engine_field(project, key)) for key in FIELDS)
    if not 0 <= speed <= 255 or not 0 <= mode <= 3:
        raise CompileError(f"translated Camera Ex: camera_default_smooth_speed {speed} / mode {mode} out of range")
    if not natives and not invoke and speed == 0:
        return None                 # camera_ex_update == camera_update: the stock camera
    from .world import wide
    if wide():
        raise CompileError("translated Camera Ex: a scene over 255 tiles (wide world, 32-bit camera) "
                           "is not delivered with this plugin yet")
    return {"natives": natives, "invoke": invoke, "speed": speed, "mode": mode,
            "smooth": bool(int(engine_field(project, "CAMERA_EX_SMOOTH"))),
            "multi": bool(int(engine_field(project, "CAMERA_EX_MULTI_TARGET")))}


# ---------------------------------------------------------------- scene_actors.c

_STOCK_UPDATE_HEAD = "void ngc_camera_update(void)\n{\n"


def _update_source(cfg):
    """camera_ex.c camera_get_target_pos + camera_ex_update on the V3 names."""
    target = ["static void camx_target_pos(unsigned short *out_x, unsigned short *out_y)", "{",
              "    unsigned char a;",
              *(["    unsigned char count;", "    unsigned char i;",
                 "    unsigned short min_x;", "    unsigned short max_x;",
                 "    unsigned short min_y;", "    unsigned short max_y;",
                 "    unsigned short acc_x;", "    unsigned short acc_y;"] if cfg["multi"] else []),
              "    if (camx_count == 0u) {", "        *out_x = act_x[0];", "        *out_y = act_y[0];",
              "        return;", "    }"]
    if cfg["multi"]:
        target += ["    if (camx_count > 1u) {", "        count = camx_count;",
                   "        a = camx_targets[0];",
                   "        min_x = max_x = act_x[a];", "        min_y = max_y = act_y[a];",
                   "        for (i = 1u; i != count; i++) {", "            a = camx_targets[i];",
                   "            if (act_x[a] < min_x) min_x = act_x[a];",
                   "            else if (act_x[a] > max_x) max_x = act_x[a];",
                   "            if (act_y[a] < min_y) min_y = act_y[a];",
                   "            else if (act_y[a] > max_y) max_y = act_y[a];", "        }",
                   "        if (camx_median == 1u) {           /* CAMERA_MEDIAN_AVERAGE */",
                   "            acc_x = 0u;", "            acc_y = 0u;",
                   "            for (i = 0u; i != count; i++) {", "                a = camx_targets[i];",
                   "                acc_x += (unsigned short)((unsigned short)(act_x[a] - min_x) >> 3);",
                   "                acc_y += (unsigned short)((unsigned short)(act_y[a] - min_y) >> 3);",
                   "            }",
                   "            *out_x = (unsigned short)(min_x + (unsigned short)((unsigned short)(acc_x / (unsigned short)count) << 3));",
                   "            *out_y = (unsigned short)(min_y + (unsigned short)((unsigned short)(acc_y / (unsigned short)count) << 3));",
                   "        } else {",
                   "            *out_x = (unsigned short)(min_x + (unsigned short)((unsigned short)(max_x - min_x) >> 1));",
                   "            *out_y = (unsigned short)(min_y + (unsigned short)((unsigned short)(max_y - min_y) >> 1));",
                   "        }", "        return;", "    }"]
    target += ["    a = camx_targets[0];", "    *out_x = act_x[a];", "    *out_y = act_y[a];", "}", ""]

    def axis(c, flag, lo_flag, hi_flag):
        return [f"    if (cam_settings & {flag}) {{",
                f"        target = (unsigned short)(t{c} + 256u - (unsigned short)((short)cam_offset_{c} << 5));",
                f"        tolerance = (short)((short)cam_deadzone_{c} << 5);",
                "        lo = ((unsigned short)tolerance > target) ? 0u : (unsigned short)(target - tolerance);",
                "        hi = (unsigned short)(target + tolerance);",
                f"        cam = ngc_camera_{c};",
                f"        if (cam < lo) {{ cam = lo; if ((cam_settings & {hi_flag}) && cam > cam_clamp_{c}) cam = cam_clamp_{c}; }}",
                f"        else if (cam > hi) {{ cam = hi; if ((cam_settings & {lo_flag}) && cam < cam_clamp_{c}) cam = cam_clamp_{c}; }}",
                f"        cam_clamp_{c} = cam;", f"        desired_{c} = cam;", "    }"]
    update = ["/* Camera Ex camera_ex.c camera_ex_update (replaces camera.c camera_update). */",
              "void ngc_camera_update(void)", "{",
              "    unsigned short tx;", "    unsigned short ty;", "    unsigned short target;", "    short tolerance;",
              "    unsigned short lo;", "    unsigned short hi;", "    unsigned short cam;",
              "    unsigned short desired_x = ngc_camera_x;", "    unsigned short desired_y = ngc_camera_y;",
              "    camx_target_pos(&tx, &ty);",
              *axis("x", "0x01u", "0x04u", "0x08u"), *axis("y", "0x02u", "0x10u", "0x20u")]
    if cfg["smooth"]:
        update += ["    if (camx_speed != 0u) {",
                   "        camx_step(desired_x, desired_y, camx_speed, camx_mode);", "        return;", "    }"]
    update += ["    ngc_camera_x = desired_x;", "    ngc_camera_y = desired_y;", "}", ""]
    return target, update


STEP = ["/* Camera Ex camera_ex.c camera_step_towards: at most `speed` subpixels towards",
        " * (target_x, target_y) along `mode`, never past it; speed 0 snaps. */",
        "static void camx_step(unsigned short target_x, unsigned short target_y, unsigned char speed, unsigned char mode)",
        "{",
        "    unsigned short cur_x = ngc_camera_x;", "    unsigned short cur_y = ngc_camera_y;",
        "    unsigned char neg_x;", "    unsigned char neg_y;",
        "    unsigned short adx;", "    unsigned short ady;", "    unsigned short step_x;", "    unsigned short step_y;",
        "    unsigned short major;", "    unsigned short minor;", "    unsigned short minor_step;",
        "    unsigned char m;", "    unsigned char n;", "    unsigned char shift;",
        "    if (speed == 0u) {", "        ngc_camera_x = target_x;", "        ngc_camera_y = target_y;",
        "        return;", "    }",
        "    neg_x = (unsigned char)(target_x < cur_x);", "    neg_y = (unsigned char)(target_y < cur_y);",
        "    adx = neg_x ? (unsigned short)(cur_x - target_x) : (unsigned short)(target_x - cur_x);",
        "    ady = neg_y ? (unsigned short)(cur_y - target_y) : (unsigned short)(target_y - cur_y);",
        "    if ((adx == 0u) && (ady == 0u)) return;",
        "    if ((mode == 1u) && (adx != 0u)) {          /* CAMERA_PATH_HORIZONTAL */",
        "        ady = 0u;",
        "    } else if ((mode == 2u) && (ady != 0u)) {   /* CAMERA_PATH_VERTICAL */",
        "        adx = 0u;", "    }",
        "    step_x = adx;", "    step_y = ady;",
        "    if (mode == 3u) {                           /* CAMERA_PATH_LINE */",
        "        major = (adx > ady) ? adx : ady;",
        "        if (major > (unsigned short)speed) {",
        "            minor = (adx > ady) ? ady : adx;", "            shift = 0u;",
        "            while ((unsigned short)(major >> shift) > 127u) shift++;",
        "            m = (unsigned char)(major >> shift);", "            n = (unsigned char)(minor >> shift);",
        "            minor_step = (unsigned short)((unsigned short)((unsigned short)speed * (unsigned short)n) / (unsigned short)m);",
        "            if (adx > ady) {", "                step_x = speed;", "                step_y = minor_step;",
        "            } else {", "                step_y = speed;", "                step_x = minor_step;", "            }",
        "        }",
        "    } else {",
        "        if (step_x > (unsigned short)speed) step_x = speed;",
        "        if (step_y > (unsigned short)speed) step_y = speed;", "    }",
        "    if (step_x > adx) step_x = adx;", "    if (step_y > ady) step_y = ady;",
        "    ngc_camera_x = neg_x ? (unsigned short)(cur_x - step_x) : (unsigned short)(cur_x + step_x);",
        "    ngc_camera_y = neg_y ? (unsigned short)(cur_y - step_y) : (unsigned short)(cur_y + step_y);",
        "}", ""]


def _public(cfg, actor_count):
    """vm_camera_ex.c bodies, as functions of scene_actors.c (the VM natives call them)."""
    out = []
    if "vm_camera_targets_begin" in cfg["natives"]:
        out += ["void ngc_camx_targets_begin(unsigned char median)", "{",
                "    camx_count = 0u;", "    camx_median = median;", "}", ""]
    if "vm_camera_target_add" in cfg["natives"]:
        # MAX_ACTORS: GB Studio's bound; here an index past the scene's actors is refused the same way.
        out += ["void ngc_camx_target_add(unsigned char idx)", "{",
                f"    if (camx_count >= {MAX_TARGETS}u) return;",
                f"    if (idx >= {actor_count}u) return;",
                "    camx_targets[camx_count] = idx;", "    camx_count++;", "}", ""]
    if "vm_camera_set_smooth" in cfg["natives"]:
        out += ["void ngc_camx_set_smooth(unsigned char speed, unsigned char mode)", "{",
                "    camx_speed = speed;", "    camx_mode = mode;", "}", ""]
    if "vm_camera_set_lock" in cfg["natives"]:
        out += ["void ngc_camx_set_lock(unsigned char settings)", "{",
                "    cam_settings = settings;", "    cam_clamp_x = ngc_camera_x;", "    cam_clamp_y = ngc_camera_y;",
                "}", ""]
    if cfg["invoke"]:
        out += ["/* vm_camera_ex.c camera_move_to_frames: 1 when the move is over. */",
                "unsigned char ngc_camx_move(unsigned short tx, unsigned short ty, unsigned char speed,"
                " unsigned char mode, unsigned char settings)", "{",
                "    cam_settings &= (unsigned char)~0x03u;     /* ~CAMERA_LOCK_FLAG */",
                "    if (speed == 0u) {",
                "        ngc_camera_x = tx;", "        ngc_camera_y = ty;", "        cam_settings = settings;",
                "        cam_clamp_x = ngc_camera_x;", "        cam_clamp_y = ngc_camera_y;",
                "        ngc_actors_scroll((short)(ngc_camera_x >> 5), (short)(ngc_camera_y >> 5));  /* scroll_update */",
                "        return 1u;", "    }",
                "    if ((ngc_camera_x == tx) && (ngc_camera_y == ty)) {",
                "        cam_settings = settings;", "        cam_clamp_x = ngc_camera_x;", "        cam_clamp_y = ngc_camera_y;",
                "        return 1u;", "    }",
                "    camx_step(tx, ty, speed, mode);", "    return 0u;", "}", ""]
    return out


def needs_step(cfg):
    return cfg["invoke"] or cfg["smooth"]


def patch_actors(source, cfg, actor_count, where):
    """scene_actors.c (scene_actors.actors_source) with Camera Ex's camera."""
    if cfg is None:
        return source
    start = source.find("/* GBVM camera.c: camera_init state")
    head = source.find(_STOCK_UPDATE_HEAD, start)
    end = source.find("\n}\n", head)
    if start < 0 or head < 0 or end < 0 or source.count(_STOCK_UPDATE_HEAD) != 1:
        raise CompileError(f"{where}: camera_update source changed (Camera Ex)")
    if "unsigned short ngc_camera_x;" not in source[start:head]:
        raise CompileError(f"{where}: Camera Ex needs the 16-bit camera (internal)")
    target, update = _update_source(cfg)
    state = ["/* Camera Ex (Mico27, MIT) camera_ex.c state; camera_ex_reset at each load. */",
             f"static unsigned char camx_targets[{MAX_TARGETS}];", "static unsigned char camx_count;",
             "static unsigned char camx_median;", "static unsigned char camx_speed;", "static unsigned char camx_mode;",
             ""]
    body = "\n".join(state + target + (STEP if needs_step(cfg) else []) + update + _public(cfg, actor_count))
    source = source[:head] + body + source[end + 3:]
    reset = "    cam_settings = 0x03u;\n"
    if source.count(reset) != 1:
        raise CompileError(f"{where}: camera reset changed (Camera Ex)")
    return source.replace(reset, reset + "    camx_count = 0u;               /* camera_ex_reset */\n"
                          "    camx_median = 0u;\n"
                          f"    camx_speed = {cfg['speed']}u;              /* camera_default_smooth_speed */\n"
                          f"    camx_mode = {cfg['mode']}u;                /* camera_default_smooth_mode */\n")


# ---------------------------------------------------------------- gbvm.c

def vm_source(cfg):
    """The natives' VM side (gbvm.c), before vm_call_native's dispatcher."""
    if cfg is None or not (cfg["natives"] or cfg["invoke"]):
        return []
    lines = ["/* Camera Ex (Mico27, MIT) vm_camera_ex.c: arguments popped here, bodies in scene_actors.c. */",
             "#ifndef FN_ARG0", "#define FN_ARG0 (-1)", "#define FN_ARG1 (-2)", "#endif",
             "#ifndef VM_REF_TO_PTR",
             "#define VM_REF_TO_PTR(idx) (void *)(((idx) < 0) ? THIS->stack_ptr + (idx) : script_memory + (idx))",
             "#endif"]
    one = {"vm_camera_targets_begin": "ngc_camx_targets_begin", "vm_camera_target_add": "ngc_camx_target_add",
           "vm_camera_set_lock": "ngc_camx_set_lock"}
    for name in cfg["natives"]:
        if name in one:
            lines += [f"void {one[name]}(unsigned char v);",
                      f"static void {name}(SCRIPT_CTX *THIS)", "{",
                      f"    {one[name]}((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG0));", "}"]
        else:
            lines += ["void ngc_camx_set_smooth(unsigned char speed, unsigned char mode);",
                      f"static void {name}(SCRIPT_CTX *THIS)", "{",
                      "    ngc_camx_set_smooth((UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG1),"
                      " (UBYTE)*(UWORD *)VM_REF_TO_PTR(FN_ARG0));", "}"]
    return lines


def invoke_source():
    """camera_move_to_frames, the VM_INVOKE handler (runtime functions table)."""
    return ("unsigned char ngc_camx_move(unsigned short tx, unsigned short ty, unsigned char speed,"
            " unsigned char mode, unsigned char settings);\n"
            "/* Camera Ex vm_camera_ex.c camera_move_to_frames; stack_frame: X, Y, speed, path, settings. */\n"
            "static UBYTE camera_move_to_frames(void * THIS, UBYTE start, UWORD * stack_frame) {\n"
            "    (void)start;\n"
            "    if (ngc_camx_move(stack_frame[0], stack_frame[1], (UBYTE)stack_frame[2], (UBYTE)stack_frame[3],"
            " (UBYTE)stack_frame[4])) return TRUE;\n"
            "    ((SCRIPT_CTX *)THIS)->waitable = TRUE;\n"
            "    return FALSE;\n"
            "}\n")


def public_symbols(cfg):
    if cfg is None:
        return ()
    names = {"vm_camera_targets_begin": "_ngc_camx_targets_begin", "vm_camera_target_add": "_ngc_camx_target_add",
             "vm_camera_set_smooth": "_ngc_camx_set_smooth", "vm_camera_set_lock": "_ngc_camx_set_lock"}
    return tuple(names[n] for n in cfg["natives"]) + (("_ngc_camx_move",) if cfg["invoke"] else ())
