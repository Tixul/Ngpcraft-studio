/**
 * @jest-environment node
 */
/*
 * NgpCraft: the settings of a FIGHTING scene are those the V3 reads
 * (ngpcraft-v3/ngpcraft/fighting.py): same fields, events, values and bars.
 */
import Path from "path";
import {
  mkdtemp,
  outputFile,
  readFileSync,
  readJSONSync,
  remove,
} from "fs-extra";
import { tmpdir } from "os";
import { listFighters } from "lib/ngpcraft/fighters";
import {
  DEFAULT_HUD,
  FightingSetting,
  FLOOR_DEFAULT,
  FLOOR_MARGIN,
  HUD_NAME_WIDTH,
  HUD_ROWS,
  HudKey,
  hudRows,
  isFightingSetting,
  nextFighter,
  NGPC_FIGHTERS_MAX,
  STAGE_MIN,
  withHudElement,
  withHudValue,
} from "shared/lib/ngpcraft/fighting";

const root = Path.join(__dirname, "../..");
const v3 = readFileSync(
  Path.join(root, "ngpcraft-v3/ngpcraft/fighting.py"),
  "utf8",
);
const engine = readJSONSync(Path.join(root, "appData/engine/engine.json"));
const event = (name: string) =>
  readFileSync(Path.join(root, "src/lib/events", name), "utf8");
const optionKeys = (source: string) =>
  Array.from(source.matchAll(/^ {2}\["(\w+)", l10n/gm), (m) => m[1]);

describe("FIGHTING scenes", () => {
  test("scene type and engine fields are those of the V3", () => {
    expect(
      engine.sceneTypes.some((t: { key: string }) => t.key === "FIGHTING"),
    ).toBe(true);
    const block = v3.slice(
      v3.indexOf("FIELDS ="),
      v3.indexOf("# What a script"),
    );
    const expected = Array.from(
      block.matchAll(/\("(fight_\w+)", "(\w+)", (\d+), (\d+), (\d+)\)/g),
      (m) => [m[1], m[2], Number(m[3]), Number(m[4]), Number(m[5])],
    );
    expect(expected).toHaveLength(9);
    const fields = engine.fields.filter(
      (f: { sceneType: string }) => f.sceneType === "FIGHTING",
    );
    expect(
      fields.map(
        (f: {
          key: string;
          label: string;
          defaultValue: number;
          min: number;
          max: number;
        }) => [f.key, f.label, f.defaultValue, f.min, f.max],
      ),
    ).toEqual(expected);
  });

  test("texts of the fields in English and French", () => {
    for (const name of ["en", "fr"]) {
      const lang = readJSONSync(Path.join(root, `src/lang/${name}.json`));
      for (const f of engine.fields.filter(
        (f: { sceneType: string }) => f.sceneType === "FIGHTING",
      )) {
        expect([name, f.label, f.label in lang]).toEqual([name, f.label, true]);
        expect(f.description in lang).toBe(true);
      }
      expect("GAMETYPE_FIGHTING" in lang).toBe(true);
    }
  });

  test("the events offer what the V3 knows", () => {
    const events = v3.slice(v3.indexOf("EVENTS ="), v3.indexOf("ROSTER ="));
    const names = Array.from(events.matchAll(/"(\w+)": \(/g), (m) => m[1]);
    expect(names).toHaveLength(15);
    expect(optionKeys(event("eventNgpcFightScript.js"))).toEqual(names);
    expect(optionKeys(event("eventNgpcFightScriptRemove.js"))).toEqual(names);
    const info = v3.slice(
      v3.indexOf("INFO ="),
      v3.indexOf("# What a script can change"),
    );
    const settable = v3.slice(
      v3.indexOf("SETTABLE ="),
      v3.indexOf("OPERATIONS ="),
    );
    expect(optionKeys(event("eventNgpcFightSet.js"))).toEqual(
      Array.from(settable.matchAll(/"(fight_\w+)"/g), (m) => m[1]),
    );
    const winners = v3.slice(
      v3.indexOf("WINNERS ="),
      v3.indexOf("# Event of a"),
    );
    expect(optionKeys(event("eventNgpcFightEndRound.js"))).toEqual(
      Array.from(winners.matchAll(/"(\w+)": \d/g), (m) => m[1]),
    );
    expect(optionKeys(event("eventNgpcFightRead.js"))).toEqual(
      Array.from(info.matchAll(/"(fight_\w+)"/g), (m) => m[1]),
    );
  });

  test("the limits are those of the V3", () => {
    expect(v3).toContain(`ROSTER = ${NGPC_FIGHTERS_MAX} `);
    expect(v3).toContain(`NAME_W = ${HUD_NAME_WIDTH} `);
    // the background of a fight, and how low its floor may go
    expect(v3).toContain(`FLOOR = ${FLOOR_DEFAULT} `);
    expect(v3).toContain(`if wide < ${STAGE_MIN} or high < ${STAGE_MIN}:`);
    expect(v3).toContain(`FLOOR + min(255, high - ${FLOOR_DEFAULT + FLOOR_MARGIN})`);
    expect(v3).toContain(`(${HUD_ROWS.join(", ")})`);
    const keys = (v3.match(/HUD_KEYS = \{([^}]*)\}/) ?? [])[1] ?? "";
    expect(new Set(keys.match(/\w+/g))).toEqual(
      new Set(Object.keys(DEFAULT_HUD)),
    );
  });

  test("the usual bars are on rows the V3 accepts", () => {
    for (const [key, value] of Object.entries(DEFAULT_HUD)) {
      if (typeof value === "number") {
        continue;
      }
      for (const place of Array.isArray(value) ? value : [value]) {
        expect(hudRows(key as HudKey)).toContain(place.y);
      }
    }
  });

  test("showing, changing and hiding an element", () => {
    const start: FightingSetting = { fighters: ["fighters/a.json"] };
    const shown = withHudElement(start, "energy", true);
    expect(shown.hud?.energy).toEqual(DEFAULT_HUD.energy);
    const moved = withHudValue(shown, "energy", 1, { x: 12, w: 5 });
    expect(moved.hud?.energy?.[0]).toEqual(DEFAULT_HUD.energy[0]);
    expect(moved.hud?.energy?.[1]).toMatchObject({ x: 12, w: 5, y: 1 });
    expect(withHudElement(moved, "energy", false).hud).toEqual({});
    // The defaults and the first setting are untouched.
    expect(DEFAULT_HUD.energy[1].x).toBe(11);
    expect(start).toEqual({ fighters: ["fighters/a.json"] });
    expect(isFightingSetting(moved)).toBe(true);
    expect(isFightingSetting({ fighters: [1] })).toBe(false);
  });

  test("fighter files of the project", async () => {
    const folder = await mkdtemp(Path.join(tmpdir(), "ngpc-fighters-"));
    try {
      expect(await listFighters(folder)).toEqual([]);
      const write = (name: string, text: string) =>
        outputFile(Path.join(folder, "fighters", name), text);
      await write("b.json", '{"format": "ngpc-fighter/1", "name": "BLUE"}');
      await write("a.json", '{"format": "ngpc-fighter/1"}');
      await write("other.json", '{"format": "something"}');
      await write("broken.json", "{");
      await write("a.png", "");
      const files = await listFighters(folder);
      expect(files).toEqual([
        { path: "fighters/a.json", name: "a" },
        { path: "fighters/b.json", name: "BLUE" },
      ]);
      expect(nextFighter({ fighters: ["fighters/a.json"] }, files)).toBe(
        "fighters/b.json",
      );
      expect(
        nextFighter({ fighters: files.map((f) => f.path) }, files),
      ).toBeUndefined();
    } finally {
      await remove(folder);
    }
  });
});
