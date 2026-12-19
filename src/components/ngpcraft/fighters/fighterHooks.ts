/*
 * NgpCraft: the fighter shown in the Fighters section, and how a form
 * changes it (one undoable action a change, as GB Studio's own editors do).
 */
import { useCallback } from "react";
import { useAppDispatch, useAppSelector } from "store/hooks";
import {
  fightersActions,
  FighterValuePath,
} from "store/features/fighters/fightersState";
import type {
  FighterData,
  LoadedFighter,
} from "shared/lib/ngpcraft/fighterData";

/** The fighter selected in the navigator, or the first one. */
export const useSelectedFighter = (): LoadedFighter | undefined =>
  useAppSelector((state) => {
    const { fighters } = state.fightersDoc.present;
    return (
      fighters.find((f) => f.path === state.fightersView.selected) ??
      fighters[0]
    );
  });

/** set(["walk_f"], 640), set(["animations", 3, "frames"], [...]) ; undefined deletes. */
export const useFighterSetter = (path: string | undefined) => {
  const dispatch = useAppDispatch();
  return useCallback(
    (at: FighterValuePath, value: unknown) => {
      if (path) {
        dispatch(fightersActions.setFighterValue({ path, at, value }));
      }
    },
    [dispatch, path],
  );
};

export type FighterSetter = ReturnType<typeof useFighterSetter>;

export interface FighterTabProps {
  data: FighterData;
  set: FighterSetter;
}
