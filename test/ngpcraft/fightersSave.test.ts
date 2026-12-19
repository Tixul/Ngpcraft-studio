/*
 * NgpCraft: saving the project writes the fighters changed in the Fighters
 * section, deletes the removed ones, and marks them saved.
 */
/* eslint-disable @typescript-eslint/no-explicit-any */
import projectActions from "store/features/project/projectActions";
import { RootState } from "store/storeTypes";
import { dummyRootState } from "../dummydata";
import type { FighterData } from "shared/lib/ngpcraft/fighterData";

const fighter = (name: string): FighterData => ({
  format: "ngpc-fighter/1",
  name,
  animations: [],
  moves: [],
  commands: [],
});

test("saving the project writes the fighters", async () => {
  const api = (global as any).API;
  const writeFighters = jest.fn(() => Promise.resolve());
  api.ngpcraft.writeFighters = writeFighters;
  api.project.getResourceChecksums = () => Promise.resolve({});
  api.project.saveProject = () => Promise.resolve();

  const kept = fighter("Kept");
  const edited = fighter("Edited");
  const state: RootState = {
    ...dummyRootState,
    document: { ...dummyRootState.document, loaded: true },
    fightersDoc: {
      ...dummyRootState.fightersDoc,
      present: {
        fighters: [
          { path: "fighters/edited.json", data: edited },
          { path: "fighters/kept.json", data: kept },
        ],
      },
    },
    fightersView: {
      ...dummyRootState.fightersView,
      saved: {
        "fighters/edited.json": fighter("Edited before"),
        "fighters/kept.json": kept,
        "fighters/gone.json": fighter("Gone"),
      },
    },
  };
  const dispatched: { type: string; payload?: unknown }[] = [];
  const dispatch = (action: any) => {
    dispatched.push(action);
    return action;
  };
  const result = await projectActions.saveProject()(
    dispatch as any,
    () => state,
    undefined,
  );
  expect(result.type).toBe("project/saveProject/fulfilled");
  expect(writeFighters).toHaveBeenCalledTimes(1);
  const changes = (writeFighters.mock.calls[0] as any[])[0];
  expect(changes.write.map((w: { path: string }) => w.path)).toEqual([
    "fighters/edited.json",
  ]);
  expect(changes.remove).toEqual(["fighters/gone.json"]);
  expect(dispatched.map((a) => a.type)).toContain("fightersView/markSaved");
});
