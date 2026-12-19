/*
 * NgpCraft: what saving the project does with the fighters, in a module of
 * its own (projectActions and fightersState import each other otherwise).
 * "fightersView/" actions do not mark the project modified.
 */
import { createAction } from "@reduxjs/toolkit";
import {
  encodeFighter,
  FighterData,
  LoadedFighter,
  NgpcFightersChanges,
} from "shared/lib/ngpcraft/fighterData";

// The fighters were written: they are the files on disk now.
export const markFightersSaved = createAction<LoadedFighter[]>(
  "fightersView/markSaved",
);

/** What saving writes: fighters changed since the last save, files deleted. */
export const fightersChanges = (
  fighters: LoadedFighter[],
  saved: Record<string, FighterData>,
): NgpcFightersChanges => ({
  write: fighters
    .filter(({ path, data }) => saved[path] !== data)
    .map(({ path, data }) => ({ path, text: encodeFighter(data) })),
  remove: Object.keys(saved).filter(
    (path) => !fighters.some((f) => f.path === path),
  ),
});
