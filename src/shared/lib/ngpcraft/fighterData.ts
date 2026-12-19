/* eslint-disable camelcase */ // Keys of the fighter files (V3 format).
/*
 * NgpCraft: a fighter of a FIGHTING scene, as the editor of fighters sees it:
 * fighters/<name>.json, format ngpc-fighter/1 (V3 ngpcraft/fighting.py,
 * ngpcraft-v3/docs/FIGHTING.md). The file is kept as the V3 reads it; this
 * module names its numbers, splits its packed fields and writes it back in
 * the V3's own layout (one animation, one move, one script a line).
 */

export const FIGHTER_FORMAT = "ngpc-fighter/1";
export const FIGHTERS_FOLDER = "fighters";
// V3 fighting.SHOT_ANIM: animations from this one on draw the effects sheet.
export const EFFECT_ANIMATION = 512;
// fighting.py fighter_source: scripts 0..63, poses 0..15.
export const SCRIPTS_MAX = 64;
export const POSES_MAX = 16;

export type FighterStep = number[];

export interface FighterAnimation {
  loop?: boolean;
  frames: FighterStep[];
}

export type FighterRecord = Record<string, number>;

export interface FighterCommandTable {
  mask?: number;
  specials?: FighterRecord[];
  normals?: FighterRecord[];
}

export interface FighterData {
  format: string;
  name?: string;
  id?: number;
  sprite?: string;
  effects?: string;
  portrait?: string;
  second_colors?: Record<string, string>;
  grab_box?: number[][];
  detect?: number[];
  animations: FighterAnimation[];
  moves: FighterRecord[];
  commands: FighterCommandTable[];
  scripts?: Record<string, string[]>;
  poses?: Record<string, string[]>;
  shots?: FighterRecord[];
  ai?: FighterRecord[];
  [key: string]: unknown;
}

// ---- what the main process reads and writes (lib/ngpcraft/fighters) ----
export interface LoadedFighter {
  path: string;
  data: FighterData;
}

export interface UnreadFighter {
  path: string;
  error: string;
}

export interface NgpcFightersFolder {
  fighters: LoadedFighter[];
  // .json files of the folder that are not fighters the editor can open.
  unread: UnreadFighter[];
  // Pictures of the folder: the portraits.
  pictures: string[];
}

export interface NgpcFightersChanges {
  write: { path: string; text: string }[];
  remove: string[];
}

export const isFighterData = (value: unknown): value is FighterData =>
  typeof value === "object" &&
  value !== null &&
  (value as FighterData).format === FIGHTER_FORMAT;

// ---- the numbers of one step of an animation (V3 fighting.STEP) ----
export const STEP_FIELDS = [
  "dur",
  "image",
  "flags",
  "pad",
  "ox",
  "oy",
  "bx",
  "by",
  "bw",
  "bh",
  "ax",
  "ay",
  "aw",
  "ah",
] as const;
export type StepField = (typeof STEP_FIELDS)[number];
export const stepIndex = (field: StepField) => STEP_FIELDS.indexOf(field);
// fight.h STEP_BODY, STEP_ATK.
export const STEP_BODY = 1;
export const STEP_ATTACK = 2;

// A new step: shown 8 ticks, view 0, no box.
export const emptyStep = (): FighterStep =>
  STEP_FIELDS.map((field) => (field === "dur" ? 8 : 0));

// ---- ranges, as fight.h declares the fields (checked by a test) ----
export type NumberKind = "u8" | "s8" | "u16" | "s16";
export const KIND_RANGES: Record<NumberKind, [number, number]> = {
  u8: [0, 255],
  s8: [-128, 127],
  u16: [0, 65535],
  s16: [-32768, 32767],
};

export const STEP_KINDS: Record<StepField, NumberKind> = {
  dur: "u8",
  image: "u8",
  flags: "u8",
  pad: "u8",
  bx: "s8",
  by: "s8",
  bw: "u8",
  bh: "u8",
  ax: "s8",
  ay: "s8",
  aw: "u8",
  ah: "u8",
  ox: "s8",
  oy: "s8",
};

// FightChar numbers (V3 fighting.NUMBERS).
export const FIGHTER_NUMBER_KINDS: Record<string, NumberKind> = {
  wall_jump: "u8",
  id: "u8",
  form_fx: "u8",
  roll_hop: "s16",
  walk_f: "s16",
  walk_b: "s16",
  jump_vy: "s16",
  jump_g: "s16",
  hop_vy: "s16",
  hop_g: "s16",
  jump_f: "s16",
  jump_b: "s16",
  rjump_f: "s16",
  rjump_b: "s16",
  dash: "s16",
  back_vx: "s16",
  back_vy: "s16",
  back_g: "s16",
  defense: "u16",
};

export const MOVE_KINDS: Record<string, NumberKind> = {
  cls: "u16",
  react: "u16",
  damage: "u8",
  decay: "u8",
  stun: "u8",
  wear: "u8",
  max_hits: "u8",
  rehit: "u8",
  cancel: "u8",
  gauge_use: "u8",
  gauge_hit: "u8",
  stop_hit: "u8",
  stop_guard: "u8",
  flags25: "u8",
  grab_who: "u8",
  grab_x: "s8",
  grab_w: "u8",
  grab_y: "s8",
  grab_h: "u8",
  pad: "u8",
};

export const SPECIAL_KINDS: Record<string, NumberKind> = {
  cmd: "u16",
  flags: "u8",
  cancel: "u8",
  height: "u8",
  move: "u8",
  state: "u8",
  max_air: "u8",
  anim: "u16",
};

export const NORMAL_KINDS: Record<string, NumberKind> = {
  dirs: "u16",
  buttons: "u16",
  flags: "u8",
  cancel: "u8",
  height: "u8",
  move: "u8",
  state: "u8",
  far_on: "u8",
  anim: "u16",
  far_move: "u8",
  far_state: "u8",
  far_anim: "u16",
};

export const SHOT_KINDS: Record<string, NumberKind> = {
  anim: "u16",
  anim_end: "u16",
  move: "u8",
  power: "u8",
  flags: "u8",
  pad: "u8",
  x: "s16",
  y: "s16",
  vx: "s16",
  ax: "s16",
  vy: "s16",
  ay: "s16",
  life: "s16",
};

export const AI_KINDS: Record<string, NumberKind> = {
  when: "u8",
  near: "u8",
  far: "u8",
  weight: "u8",
  keys: "u8",
  time: "u8",
  cmd: "u8",
  var: "u8",
};

export const clampToKind = (value: number, kind: NumberKind) => {
  const [low, high] = KIND_RANGES[kind];
  return Math.max(low, Math.min(high, Math.round(Number(value) || 0)));
};

// ---- animations the engine plays by itself (docs/FIGHTING.md) ----
// [first, last, name]: a range is numbered from 1 in the editor.
export const ENGINE_ANIMATIONS: [number, number, string][] = [
  [0x00, 0x00, "IDLE"],
  [0x01, 0x01, "WALK_FORWARD"],
  [0x02, 0x02, "WALK_BACK"],
  [0x03, 0x03, "JUMP_START"],
  [0x04, 0x04, "LANDING"],
  [0x05, 0x10, "JUMP"],
  [0x11, 0x11, "CROUCH_DOWN"],
  [0x12, 0x12, "STAND_UP"],
  [0x13, 0x13, "CROUCHING"],
  [0x14, 0x14, "TURN"],
  [0x15, 0x15, "TURN_CROUCHED"],
  [0x16, 0x18, "GUARD"],
  [0x19, 0x1b, "GUARD_CROUCHED"],
  [0x1c, 0x1e, "GUARD_AIR"],
  [0x1f, 0x22, "RUN"],
  [0x23, 0x24, "BACK_DASH"],
  [0x25, 0x25, "ROLL"],
  [0x26, 0x26, "TAUNT"],
  [0x27, 0x27, "DIZZY"],
  [0x28, 0x30, "RISE_DODGE"],
  [0x33, 0x33, "GUARD_COUNTER"],
  [0x4f, 0x4f, "WALL_BOUNCE"],
  [0x50, 0x55, "RISE"],
  [0x64, 0x6a, "HURT"],
  [0x6d, 0x80, "THROWN"],
  [0x81, 0x81, "AIR_RECOVERY"],
  [0x84, 0x84, "BOUNCE"],
  [0x86, 0x86, "LYING"],
  [0x89, 0x89, "HIT_DOWN"],
  [0x96, 0x96, "HOLDING"],
];

/** [l10n suffix, number within its range from 1, or 0 alone] of an animation the engine plays. */
export const engineAnimation = (
  index: number,
): [string, number] | undefined => {
  const found = ENGINE_ANIMATIONS.find(
    ([first, last]) => first <= index && index <= last,
  );
  if (!found) {
    return undefined;
  }
  const [first, last, name] = found;
  return [name, first === last ? 0 : index - first + 1];
};

export const hexNumber = (n: number) =>
  `0x${n.toString(16).toUpperCase().padStart(2, "0")}`;

// ---- commands the fighter recognizes (detect), drawn as arrows ----
// Numpad notation for a fighter facing right; [n] = held. A/B: the buttons.
export const COMMANDS: string[] = [
  "6 6",
  "",
  "2 2 + AB",
  "2 3 6 + A",
  "2 1 4 + B",
  "4 1 2 3 6 + B",
  "2 1 4 + A",
  "[2] 8 + A",
  "2 4 2 6 + B",
  "6 2 3 + A",
  "2 3 6 2 3 6 + A",
  "2 3 6 + B",
  "6 2 3 + B",
  "2 3 6 2 3 6 + B",
  "6 2 4 6 + A",
  "4 2 + A",
  "4 2 + B",
  "6 4 6 + A",
  "4 6 2 + B",
  "2 6 2 4 + B",
  "6 2 4 6 + B",
  "6 4 2 6 + A",
  "4 2 1 + A",
  "4 1 2 3 6 + A",
  "2 1 4 2 1 4 + A",
  "2 8 + B",
  "2 8 + A",
  "6 2 3 + A/B",
  "6 2 4 + A",
  "6 2 4 + B",
  "2 4 1 6 + A",
  "2 1 4 2 1 4 + B",
  "A A A",
  "[4] 6 + A",
  "[4] 6 + B",
  "2 6 2 4 + A",
  "6 4 2 6 + B",
  "6 2 4 6 + A/B",
  "2 4 2 6 + A",
  "6 4 6 + B",
  "4 1 2 3 6 4 1 2 3 6 + A",
  "4 6 2 + A",
  "6 4 6 + A/B",
];
// Command 1 is the high jump: its notation alone says little.
export const COMMAND_HIGH_JUMP = 1;

const ARROWS: Record<string, string> = {
  // Double arrows: never drawn as emojis.
  "1": "⇙",
  "2": "⇓",
  "3": "⇘",
  "4": "⇐",
  "6": "⇒",
  "7": "⇖",
  "8": "⇑",
  "9": "⇗",
};

export const commandArrows = (command: number) =>
  (COMMANDS[command] ?? `#${command}`).replace(
    /[1-9]/g,
    (digit) => ARROWS[digit] ?? digit,
  );

// ---- the 10 tables of commands: in which situation ----
export const COMMAND_TABLES = [
  "STANDING",
  "CROUCHED",
  "JUMP_UP",
  "JUMP_FORWARD",
  "JUMP_BACK",
  "HOP_UP",
  "HOP_FORWARD",
  "HOP_BACK",
  "RUNNING",
  "OTHER",
] as const;

// FightNormal.buttons.
export const NORMAL_BUTTONS: [number, string][] = [
  [0x2000, "A_SHORT"],
  [0x4000, "B_SHORT"],
  [0x0400, "A_LONG"],
  [0x0800, "B_LONG"],
];

// FightNormal.state, FightSpecial.state: 44 + n plays script n.
export const STATE_SCRIPT = 44;
export const NORMAL_STATES: [number, string][] = [
  [41, "STANDING"],
  [42, "CROUCHED"],
  [43, "AIR"],
];

// FightSpecial.flags (docs: 0x10 ; + 0x20 projectile ; + 0x40 costs a level).
export const SPECIAL_ALWAYS = 0x10;
export const SPECIAL_SHOT = 0x20;
export const SPECIAL_GAUGE = 0x40;

// ---- a move (FightMove.cls, .react) ----
export const CLS_STANCE = 0x0003;
export const CLS_GUARD: [number, string][] = [
  [0x04, "STANDING"],
  [0x08, "CROUCHED"],
  [0x10, "AIR"],
];
export const CLS_STRENGTH_MASK = 0x01e0;
export const CLS_STRENGTHS: [number, string][] = [
  [0x020, "WEAK"],
  [0x040, "STRONG"],
  [0x0a0, "THROW"],
  [0x0c0, "SPECIAL"],
  [0x100, "SUPER"],
];
export const CLS_FLAGS: [number, string][] = [
  [0x1000, "THROW"],
  [0x0800, "BY_SHOT"],
  [0x8000, "HITS_AIR"],
];
export const REACT_KINDS: [number, string][] = [
  [0x001, "LIGHT"],
  [0x100, "STRONG"],
  [0x120, "SWEEP"],
  [0x141, "LAUNCH"],
];
export const REACT_CHIP = 0x2000;

// FightShotKind.flags (fight.h SK_*), without SK_LIST2.
export const SHOT_FLAGS: [number, string][] = [
  [2, "FLOOR"],
  [4, "PIERCE"],
  [8, "MIRROR"],
  [16, "BODY"],
];

// FightAiRule.when (fight.h AW_*), .keys (AK_*).
export const AI_WHEN = [
  "NONE",
  "FREE",
  "SHOT",
  "ATTACK",
  "JUMP",
  "TOUCH",
  "DOWN",
];
export const AI_KEYS: [number, string][] = [
  [1, "UP"],
  [2, "DOWN"],
  [4, "BACK"],
  [8, "FORWARD"],
  [16, "A"],
  [32, "B"],
];

/** Sets or clears bits of a number. */
export const withBits = (value: number, bits: number, on: boolean) =>
  on ? value | bits : value & ~bits;

// ---- the file, written as the V3 writes it (tools/make_fight_template.py readable) ----

// Python's json.dumps: ", " and ": ", non-ASCII written as \uXXXX.
export const pythonJSON = (value: unknown): string => {
  if (Array.isArray(value)) {
    return `[${value.map(pythonJSON).join(", ")}]`;
  }
  if (value && typeof value === "object") {
    return `{${Object.entries(value)
      .filter(([, v]) => v !== undefined)
      .map(([k, v]) => `${pythonJSON(k)}: ${pythonJSON(v)}`)
      .join(", ")}}`;
  }
  if (typeof value === "string") {
    return JSON.stringify(value).replace(
      /[\u007f-￿]/g,
      (c) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`,
    );
  }
  return JSON.stringify(value ?? null);
};

/** The file: one animation, one move, one script a line. */
export const encodeFighter = (data: FighterData): string => {
  const lines = Object.entries(data)
    .filter(([, v]) => v !== undefined)
    .map(([key, value]) => {
      let text: string;
      if (
        Array.isArray(value) &&
        value.length > 0 &&
        typeof value[0] === "object" &&
        value[0] !== null &&
        !Array.isArray(value[0])
      ) {
        text = `[\n    ${value.map(pythonJSON).join(",\n    ")}\n  ]`;
      } else if (
        (key === "scripts" || key === "poses") &&
        value &&
        typeof value === "object"
      ) {
        text = `{\n    ${Object.entries(value as Record<string, unknown>)
          .map(([k, v]) => `${pythonJSON(k)}: ${pythonJSON(v)}`)
          .join(",\n    ")}\n  }`;
      } else {
        text = pythonJSON(value);
      }
      return `  ${pythonJSON(key)}: ${text}`;
    });
  return `{\n${lines.join(",\n")}\n}\n`;
};

/** fighters/<name>.json for a new fighter: its name in lower case, not taken yet. */
export const fighterPath = (name: string, taken: readonly string[]) => {
  const stem =
    name
      .toLowerCase()
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "") || "fighter";
  for (let n = 1; ; n++) {
    const path = `${FIGHTERS_FOLDER}/${n === 1 ? stem : `${stem}_${n}`}.json`;
    if (!taken.includes(path)) {
      return path;
    }
  }
};

/** The id a new fighter gets: the first one no other fighter has. */
export const freeFighterId = (fighters: readonly FighterData[]) => {
  const used = new Set(fighters.map((f) => f.id ?? 0));
  let id = 0;
  while (used.has(id)) {
    id++;
  }
  return id;
};

/** Animations shown in the list: those the engine plays, and every other one that has steps. */
export const listedAnimations = (data: FighterData): number[] => {
  const listed = new Set<number>();
  for (const [first, last] of ENGINE_ANIMATIONS) {
    for (let n = first; n <= last; n++) {
      listed.add(n);
    }
  }
  data.animations.forEach((anim, n) => {
    if (anim.frames.length > 0) {
      listed.add(n);
    }
  });
  return [...listed].sort((a, b) => a - b);
};

export interface AnimationUse {
  kind: "special" | "normal" | "far" | "shot" | "script" | "pose";
  table?: number;
  n: number;
}

// "ANIM n" of a script: the fighter's own animation (V.ANIM: the victim's).
const SCRIPT_ANIM = /^\s*ANIM\s+(0x[0-9a-f]+|\d+)\s*$/i;

/** The animations a script plays. */
export const scriptAnimations = (lines: readonly string[]) =>
  lines.flatMap((line) => {
    const match = SCRIPT_ANIM.exec(line);
    return match ? [Number(match[1])] : [];
  });

/** Where an animation is used, besides by the engine: commands, projectiles, scripts. */
export const animationUses = (
  data: FighterData,
  index: number,
): AnimationUse[] => {
  const uses: AnimationUse[] = [];
  data.commands.forEach((table, t) => {
    (table.specials ?? []).forEach((e, n) => {
      if (e.anim === index) uses.push({ kind: "special", table: t, n });
    });
    (table.normals ?? []).forEach((e, n) => {
      if (e.anim === index) uses.push({ kind: "normal", table: t, n });
      if (e.far_anim === index && e.far_on)
        uses.push({ kind: "far", table: t, n });
    });
  });
  (data.shots ?? []).forEach((s, n) => {
    if (s.anim === index || s.anim_end === index)
      uses.push({ kind: "shot", n });
  });
  for (const kind of ["script", "pose"] as const) {
    for (const [n, lines] of Object.entries(
      data[kind === "script" ? "scripts" : "poses"] ?? {},
    )) {
      if (scriptAnimations(lines).includes(index)) {
        uses.push({ kind, n: Number(n) });
      }
    }
  }
  return uses;
};
