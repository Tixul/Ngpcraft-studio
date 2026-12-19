/**
 * @jest-environment node
 */
/*
 * NgpCraft: the editor of fighters reads and writes fighters/*.json as the V3
 * does (ngpcraft-v3/ngpcraft/fighting.py, tools/make_fight_template.py).
 */
import Path from "path";
import { readFileSync } from "fs-extra";
import {
  AI_KINDS,
  COMMANDS,
  FIGHTER_NUMBER_KINDS,
  FighterData,
  MOVE_KINDS,
  NORMAL_KINDS,
  SHOT_KINDS,
  SPECIAL_KINDS,
  STEP_FIELDS,
  STEP_KINDS,
  animationUses,
  clampToKind,
  commandArrows,
  encodeFighter,
  engineAnimation,
  fighterPath,
  freeFighterId,
  isFighterData,
  listedAnimations,
  pythonJSON,
} from "shared/lib/ngpcraft/fighterData";

const root = Path.join(__dirname, "../..");
const kaiPath = Path.join(
  root,
  "appData/templates/ngpc_fight/fighters/kai.json",
);
const fightH = readFileSync(
  Path.join(root, "ngpcraft-v3/ngpcraft/runtime/fighting/fight.h"),
  "utf8",
);

// The fields of a struct of fight.h, with their C types.
const structFields = (name: string): Record<string, string> => {
  const body = new RegExp(`typedef struct \\{([^}]*)\\} ${name};`).exec(fightH);
  if (!body) {
    throw new Error(`no ${name} in fight.h`);
  }
  const fields: Record<string, string> = {};
  for (const declaration of body[1]
    .replace(/\/\*[\s\S]*?\*\//g, "")
    .split(";")) {
    const match = /^\s*(u8|s8|u16|s16)\s+(.+)$/.exec(declaration);
    if (match) {
      for (const field of match[2].split(",")) {
        fields[field.trim()] = match[1];
      }
    }
  }
  return fields;
};

describe("fighter files", () => {
  test("kai.json is written back byte for byte", () => {
    const text = readFileSync(kaiPath, "utf8");
    const data = JSON.parse(text);
    expect(isFighterData(data)).toBe(true);
    expect(encodeFighter(data)).toBe(text);
  });

  test("text is written as python's json.dumps writes it", () => {
    expect(pythonJSON({ a: [1, -2], b: 'é"' })).toBe(
      '{"a": [1, -2], "b": "\\u00e9\\""}',
    );
  });

  test("the numbers have the types fight.h declares", () => {
    expect(structFields("FightStep")).toEqual(STEP_KINDS);
    expect(Object.keys(STEP_KINDS).sort()).toEqual([...STEP_FIELDS].sort());
    expect(structFields("FightMove")).toEqual(MOVE_KINDS);
    expect(structFields("FightSpecial")).toEqual(SPECIAL_KINDS);
    expect(structFields("FightNormal")).toEqual(NORMAL_KINDS);
    expect(structFields("FightShotKind")).toEqual(SHOT_KINDS);
    expect(structFields("FightAiRule")).toEqual(AI_KINDS);
    const fighter = structFields("FightChar");
    for (const [key, kind] of Object.entries(FIGHTER_NUMBER_KINDS)) {
      expect([key, fighter[key]]).toEqual([key, kind]);
    }
  });

  test("numbers are kept within their type", () => {
    expect(clampToKind(300, "u8")).toBe(255);
    expect(clampToKind(-200, "s8")).toBe(-128);
    expect(clampToKind(2.6, "s16")).toBe(3);
  });

  test("commands are drawn as arrows", () => {
    expect(COMMANDS.length).toBe(43);
    expect(commandArrows(3)).toBe("⇓ ⇘ ⇒ + A");
    expect(commandArrows(33)).toBe("[⇐] ⇒ + A");
  });

  test("the engine's animations are named", () => {
    expect(engineAnimation(0)).toEqual(["IDLE", 0]);
    expect(engineAnimation(0x17)).toEqual(["GUARD", 2]);
    expect(engineAnimation(0x40)).toBeUndefined();
  });

  test("animations listed and their uses", () => {
    const kai = JSON.parse(readFileSync(kaiPath, "utf8")) as FighterData;
    const listed = listedAnimations(kai);
    expect(listed).toContain(0x96);
    expect(listed).toContain(512);
    expect(animationUses(kai, 512)).toEqual([
      { kind: "shot", n: 0 },
      { kind: "shot", n: 1 },
    ]);
    // ANIM 0x61 in a script; V.ANIM is the victim's.
    expect(animationUses(kai, 0x61).map((u) => u.kind)).toContain("script");
    expect(animationUses(kai, 0x64)).toEqual([]);
  });

  test("a new fighter gets a free file and a free id", () => {
    expect(fighterPath("Rémi", [])).toBe("fighters/remi.json");
    expect(fighterPath("Kai", ["fighters/kai.json"])).toBe(
      "fighters/kai_2.json",
    );
    const fighter = (id: number) =>
      ({ format: "ngpc-fighter/1", id }) as FighterData;
    expect(freeFighterId([fighter(0), fighter(2)])).toBe(1);
  });
});
