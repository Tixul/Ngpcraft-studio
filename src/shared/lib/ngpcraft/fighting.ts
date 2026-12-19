/* eslint-disable camelcase */ // Keys of ngpcraft.json (V3 format).
/*
 * NgpCraft: the settings of a FIGHTING scene (versus fight), stored in
 * ngpcraft.json resources.<scene id>.fighting (V3 ngpcraft/fighting.py).
 * Who fights, who plays, the time and the rounds are engine fields
 * (engine.json, group GAMETYPE_FIGHTING): a menu can write them.
 */
export const NGPC_FIGHTING_KEY = "fighting";
export const NGPC_FIGHTING_TYPE = "FIGHTING";
// V3 fighting.ROSTER.
export const NGPC_FIGHTERS_MAX = 16;
// V3 fighting.ROWS / UPPER: the bars are outside the fight's window.
export const HUD_ROWS = [0, 1, 2, 17, 18];
export const HUD_COLUMNS = 20;
export const HUD_NAME_WIDTH = 6;
// V3 fighting.FLOOR, and the pixels a background needs below it.
export const FLOOR_DEFAULT = 132;
export const FLOOR_MARGIN = 28;
/** Smallest background of a fight, in pixels, both ways (fighting.py). */
export const STAGE_MIN = 160;

export interface HudPlace {
  x: number;
  y: number;
  // "rrggbb", as the V3 reads it.
  color?: string;
}

export interface HudBar extends HudPlace {
  w: number;
  // The side the bar is attached to: it empties from the other one.
  anchor: "left" | "right";
  full: string;
  empty: string;
}

export type HudPair<T> = [T, T];

export interface FightingHud {
  energy?: HudPair<HudBar>;
  gauge?: HudPair<HudBar>;
  time?: HudPlace;
  level?: HudPair<HudPlace>;
  marks?: HudPair<HudPlace>;
  names?: HudPair<HudPlace>;
  name_width?: number;
  portraits?: HudPair<HudPlace>;
}

export interface FightingSetting {
  // Fighter files of the project, in the order of the numbers 0, 1, 2...
  fighters: string[];
  // Sprite sheet of the messages (ROUND 1, FIGHT, K.O....).
  messages?: string;
  // Line of the background under the feet (V3 fighting.FLOOR when absent).
  floor?: number;
  hud?: FightingHud;
}

export type HudKey = Exclude<keyof FightingHud, "name_width">;

/** A fighter file of the project (fighters/*.json). */
export interface FighterFile {
  path: string;
  name: string;
}

// The usual places: energy and time at the top, gauges at the bottom.
export const DEFAULT_HUD: Required<FightingHud> = {
  energy: [
    { x: 3, y: 1, w: 6, anchor: "right", full: "ffff00", empty: "000000" },
    { x: 11, y: 1, w: 6, anchor: "left", full: "ffff00", empty: "000000" },
  ],
  gauge: [
    { x: 1, y: 18, w: 5, anchor: "right", full: "00ffff", empty: "000000" },
    { x: 14, y: 18, w: 5, anchor: "left", full: "00ffff", empty: "000000" },
  ],
  time: { x: 9, y: 1, color: "00ffff" },
  level: [
    { x: 7, y: 18, color: "00ffff" },
    { x: 12, y: 18, color: "00ffff" },
  ],
  marks: [
    { x: 3, y: 2, color: "ffff00" },
    { x: 16, y: 2, color: "ffff00" },
  ],
  names: [
    { x: 2, y: 0, color: "ffbb00" },
    { x: 12, y: 0, color: "ffbb00" },
  ],
  name_width: HUD_NAME_WIDTH,
  portraits: [
    { x: 0, y: 0 },
    { x: 18, y: 0 },
  ],
};

export const isFightingSetting = (value: unknown): value is FightingSetting =>
  typeof value === "object" &&
  value !== null &&
  Array.isArray((value as FightingSetting).fighters) &&
  (value as FightingSetting).fighters.every((f) => typeof f === "string");

/** The rows an element of the bars can be on. */
export const hudRows = (key: HudKey): number[] =>
  key === "portraits"
    ? [0, 1]
    : key === "marks" || key === "names"
      ? [0, 1, 2]
      : HUD_ROWS;

/** The settings with one element of the bars shown at its usual place, or hidden. */
export const withHudElement = (
  setting: FightingSetting,
  key: HudKey,
  shown: boolean,
): FightingSetting => {
  const hud: FightingHud = { ...setting.hud };
  if (shown) {
    Object.assign(hud, { [key]: DEFAULT_HUD[key] });
  } else {
    delete hud[key];
  }
  if (key === "names" && !shown) {
    delete hud.name_width;
  }
  return { ...setting, hud };
};

/** The settings with one value of one side (0, 1) of an element changed. */
export const withHudValue = (
  setting: FightingSetting,
  key: HudKey,
  side: 0 | 1,
  patch: Partial<HudBar>,
): FightingSetting => {
  const current = setting.hud?.[key];
  if (!current) {
    return setting;
  }
  const next = Array.isArray(current)
    ? current.map((place, i) => (i === side ? { ...place, ...patch } : place))
    : { ...current, ...patch };
  return { ...setting, hud: { ...setting.hud, [key]: next } };
};

/** The first fighter file not in the list yet. */
export const nextFighter = (
  setting: FightingSetting,
  files: readonly FighterFile[],
): string | undefined =>
  setting.fighters.length < NGPC_FIGHTERS_MAX
    ? files.find((f) => !setting.fighters.includes(f.path))?.path
    : undefined;
