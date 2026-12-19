/**
 * @jest-environment node
 */
/*
 * NgpCraft: the Fighters section's data: changes, undo, what saving writes,
 * and the files of the fighters folder.
 */
import Path from "path";
import { mkdtemp, outputFile, readFile, pathExists, remove } from "fs-extra";
import { tmpdir } from "os";
import { combineReducers } from "redux";
import undoable from "redux-undo";
import fightersDoc, {
  fightersActions,
  fightersViewReducer,
  undoableFighters,
} from "store/features/fighters/fightersState";
import {
  fightersChanges,
  markFightersSaved,
} from "store/features/fighters/fightersSaveActions";
import {
  isFighterFilePath,
  readFightersFolder,
  writeFightersChanges,
} from "lib/ngpcraft/fighters";
import { encodeFighter, FighterData } from "shared/lib/ngpcraft/fighterData";
import { FIGHTERS_REDO, FIGHTERS_UNDO } from "consts";

const fighter = (name: string): FighterData => ({
  format: "ngpc-fighter/1",
  name,
  id: 0,
  animations: [{ frames: [[8, 0, 1, 0, 0, 0, 0, -20, 8, 20, 0, 0, 0, 0]] }],
  moves: [{ damage: 4 }],
  commands: Array.from({ length: 10 }, () => ({})),
});

describe("fighters in the editor", () => {
  const reducer = combineReducers({
    doc: undoable(fightersDoc, {
      undoType: FIGHTERS_UNDO,
      redoType: FIGHTERS_REDO,
      filter: (action) => action.type.startsWith("ngpcraft/fighters/"),
    }),
    view: fightersViewReducer,
  });

  test("a change is undone and redone", () => {
    let state = reducer(undefined, { type: "@@INIT" });
    state = reducer(
      state,
      fightersActions.addFighter({
        path: "fighters/a.json",
        data: fighter("A"),
      }),
    );
    state = reducer(
      state,
      fightersActions.setFighterValue({
        path: "fighters/a.json",
        at: ["walk_f"],
        value: 700,
      }),
    );
    expect(state.doc.present.fighters[0].data.walk_f).toBe(700);
    state = reducer(state, { type: FIGHTERS_UNDO });
    expect(state.doc.present.fighters[0].data.walk_f).toBeUndefined();
    state = reducer(state, { type: FIGHTERS_REDO });
    expect(state.doc.present.fighters[0].data.walk_f).toBe(700);
  });

  test("loading is not undone, a drag is undone at once", () => {
    const now = jest.spyOn(Date, "now");
    let clock = 10000;
    now.mockImplementation(() => clock);
    let state = undoableFighters(undefined, { type: "@@INIT" });
    state = undoableFighters(state, {
      type: "project/loadProject/fulfilled",
      payload: {
        ngpcraftFighters: {
          fighters: [{ path: "fighters/a.json", data: fighter("A") }],
          unread: [],
          pictures: [],
        },
      },
    });
    for (const x of [1, 2, 3]) {
      clock += 16;
      state = undoableFighters(
        state,
        fightersActions.setFighterValue({
          path: "fighters/a.json",
          at: ["walk_f"],
          value: x,
        }),
      );
    }
    expect(state.present.fighters[0].data.walk_f).toBe(3);
    state = undoableFighters(state, { type: FIGHTERS_UNDO });
    expect(state.present.fighters.length).toBe(1);
    expect(state.present.fighters[0].data.walk_f).toBeUndefined();
    state = undoableFighters(state, { type: FIGHTERS_UNDO });
    expect(state.present.fighters.length).toBe(1);
    now.mockRestore();
  });

  test("values are set deep, animations made up to their number, deleted with undefined", () => {
    let state = reducer(undefined, { type: "@@INIT" });
    state = reducer(
      state,
      fightersActions.addFighter({
        path: "fighters/a.json",
        data: fighter("A"),
      }),
    );
    const set = (at: (string | number)[], value: unknown) => {
      state = reducer(
        state,
        fightersActions.setFighterValue({ path: "fighters/a.json", at, value }),
      );
    };
    set(["animations", 3, "loop"], true);
    set(["scripts", "2"], ["END"]);
    set(["moves", 0, "damage"], undefined);
    const data = state.doc.present.fighters[0].data;
    expect(data.animations.length).toBe(4);
    expect(data.animations[2]).toEqual({ frames: [] });
    expect(data.animations[3]).toEqual({ frames: [], loop: true });
    expect(data.scripts).toEqual({ "2": ["END"] });
    expect(data.moves[0]).toEqual({});
  });

  test("saving writes the changed fighters and deletes the removed ones", () => {
    let state = reducer(undefined, { type: "@@INIT" });
    const a = fighter("A");
    const b = fighter("B");
    for (const [path, data] of [
      ["fighters/a.json", a],
      ["fighters/b.json", b],
    ] as const) {
      state = reducer(state, fightersActions.addFighter({ path, data }));
    }
    state = reducer(state, markFightersSaved(state.doc.present.fighters));
    expect(
      fightersChanges(state.doc.present.fighters, state.view.saved),
    ).toEqual({ write: [], remove: [] });
    state = reducer(
      state,
      fightersActions.setFighterValue({
        path: "fighters/a.json",
        at: ["name"],
        value: "AA",
      }),
    );
    state = reducer(
      state,
      fightersActions.removeFighter({ path: "fighters/b.json" }),
    );
    const changes = fightersChanges(
      state.doc.present.fighters,
      state.view.saved,
    );
    expect(changes.write.map((w) => w.path)).toEqual(["fighters/a.json"]);
    expect(JSON.parse(changes.write[0].text).name).toBe("AA");
    expect(changes.remove).toEqual(["fighters/b.json"]);
  });
});

describe("fighter files", () => {
  test("only fighters/<name>.json is written", () => {
    expect(isFighterFilePath("fighters/kai.json")).toBe(true);
    expect(isFighterFilePath("fighters/../project.gbsproj")).toBe(false);
    expect(isFighterFilePath("fighters/a/b.json")).toBe(false);
    expect(isFighterFilePath("assets/kai.json")).toBe(false);
  });

  test("the folder is read, written and cleaned", async () => {
    const root = await mkdtemp(Path.join(tmpdir(), "ngpc-fighters-"));
    try {
      await outputFile(Path.join(root, "fighters/broken.json"), "{");
      await outputFile(Path.join(root, "fighters/face.png"), "png");
      await writeFightersChanges(root, {
        write: [{ path: "fighters/a.json", text: encodeFighter(fighter("A")) }],
        remove: [],
      });
      const read = await readFightersFolder(root);
      expect(read.fighters.map((f) => f.path)).toEqual(["fighters/a.json"]);
      expect(read.unread.map((f) => f.path)).toEqual(["fighters/broken.json"]);
      expect(read.pictures).toEqual(["fighters/face.png"]);
      expect(await readFile(Path.join(root, "fighters/a.json"), "utf8")).toBe(
        encodeFighter(fighter("A")),
      );
      await writeFightersChanges(root, {
        write: [],
        remove: ["fighters/a.json"],
      });
      expect(await pathExists(Path.join(root, "fighters/a.json"))).toBe(false);
      await expect(
        writeFightersChanges(root, {
          write: [{ path: "project.gbsproj", text: "" }],
          remove: [],
        }),
      ).rejects.toThrow();
    } finally {
      await remove(root);
    }
  });
});
