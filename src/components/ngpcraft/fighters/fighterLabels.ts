/*
 * NgpCraft: the names the Fighters section shows for the numbers of a fighter
 * file (en.json / fr.json "FIGHTER_*").
 */
import l10n, { L10NKey } from "shared/lib/lang/l10n";
import {
  AnimationUse,
  animationUses,
  COMMAND_HIGH_JUMP,
  COMMAND_TABLES,
  commandArrows,
  EFFECT_ANIMATION,
  engineAnimation,
  FighterData,
  hexNumber,
  NORMAL_BUTTONS,
} from "shared/lib/ngpcraft/fighterData";

const key = (text: string) => text as L10NKey;

export const tableLabel = (table: number) =>
  l10n(key(`FIGHTER_TABLE_${COMMAND_TABLES[table] ?? "OTHER"}`));

export const buttonsLabel = (buttons: number) =>
  NORMAL_BUTTONS.filter(([bit]) => buttons & bit)
    .map(([, name]) => l10n(key(`FIGHTER_BUTTON_${name}`)))
    .join(" / ");

/** A command of `detect`: arrows, or its name when arrows say little. */
export const commandLabel = (command: number) => {
  if (command === COMMAND_HIGH_JUMP) {
    return l10n("FIGHTER_COMMAND_HIGH_JUMP");
  }
  if (command === 0) {
    return `⇒ ⇒ (${l10n("FIGHTER_COMMAND_RUN")})`;
  }
  if (command === 32) {
    return l10n("FIGHTER_COMMAND_A_REPEATED");
  }
  return commandArrows(command);
};

/** The command of `detect` a special's cmd bit stands for. */
export const specialCommand = (data: FighterData, bit: number) => {
  const rank = Math.log2(bit);
  return Number.isInteger(rank) ? data.detect?.[rank] : undefined;
};

/** Who plays an animation, in words. */
export const animationUseLabel = (data: FighterData, use: AnimationUse) => {
  switch (use.kind) {
    case "special": {
      const special = data.commands[use.table ?? 0]?.specials?.[use.n];
      const command = special && specialCommand(data, special.cmd ?? 0);
      return `${tableLabel(use.table ?? 0)} · ${
        command !== undefined ? commandLabel(command) : l10n("FIGHTER_SPECIAL")
      }`;
    }
    case "normal":
    case "far": {
      const normal = data.commands[use.table ?? 0]?.normals?.[use.n];
      return `${tableLabel(use.table ?? 0)} · ${
        buttonsLabel(normal?.buttons ?? 0) || "—"
      }${use.kind === "far" ? ` (${l10n("FIGHTER_FAR")})` : ""}`;
    }
    case "shot":
      return l10n("FIGHTER_ANIM_SHOT", { n: use.n });
    case "script":
      return l10n("FIGHTER_STATE_SCRIPT", { n: use.n });
    case "pose":
      return l10n("FIGHTER_POSE_N", { n: use.n });
  }
};

/** What an animation is: the engine's name, else what plays it first. */
export const animationLabel = (data: FighterData, index: number) => {
  const engine = engineAnimation(index);
  if (engine) {
    const [name, n] = engine;
    return `${l10n(key(`FIGHTER_ANIM_${name}`))}${n ? ` ${n}` : ""}`;
  }
  const [use] = animationUses(data, index);
  if (use) {
    return animationUseLabel(data, use);
  }
  return index >= EFFECT_ANIMATION
    ? l10n("FIGHTER_ANIM_EFFECT")
    : l10n("FIGHTER_ANIM_FREE");
};

export const animationTitle = (data: FighterData, index: number) =>
  `${hexNumber(index)} ${animationLabel(data, index)}`;
