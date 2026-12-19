/*
 * NgpCraft: the fighters of the project (fighters/*.json), edited in the
 * "Fighters" section. Two slices:
 * - the files ("ngpcraft/fighters/" actions): undoable on their own, and they
 *   mark the project modified, as GB Studio does for its own resources;
 * - what the editor shows ("fightersView/" actions): selection, the files as
 *   last saved, the pictures of the folder.
 * The files are written with the project (projectActions.saveProject) and
 * sent to "Play" before (buildGameMiddleware).
 */
import { createSlice, PayloadAction } from "@reduxjs/toolkit";
import undoable from "redux-undo";
import { FIGHTERS_REDO, FIGHTERS_UNDO } from "consts";
import projectActions from "store/features/project/projectActions";
import {
  FighterData,
  LoadedFighter,
  UnreadFighter,
} from "shared/lib/ngpcraft/fighterData";
import { markFightersSaved } from "./fightersSaveActions";

export type FighterValuePath = (string | number)[];

export interface FightersState {
  fighters: LoadedFighter[];
}

export const initialState: FightersState = { fighters: [] };

// Sets (undefined: deletes) a value inside a fighter; missing lists and
// objects on the way are made, animations missing before an index too.
const setIn = (
  data: FighterData,
  at: FighterValuePath,
  value: unknown,
): void => {
  if (at.length === 0) {
    return;
  }
  if (at[0] === "animations" && at.length >= 2) {
    const index = Number(at[1]);
    while (data.animations.length < index) {
      data.animations.push({ frames: [] });
    }
    if (at.length > 2 && !data.animations[index]) {
      data.animations[index] = { frames: [] };
    }
  }
  let node: Record<string | number, unknown> = data;
  for (let n = 0; n < at.length - 1; n++) {
    const key = at[n];
    if (node[key] === undefined || node[key] === null) {
      node[key] = typeof at[n + 1] === "number" ? [] : {};
    }
    node = node[key] as Record<string | number, unknown>;
  }
  const last = at[at.length - 1];
  if (value === undefined) {
    if (Array.isArray(node) && typeof last === "number") {
      node.splice(last, 1);
    } else {
      delete node[last];
    }
  } else {
    node[last] = value;
  }
};

const fightersSlice = createSlice({
  name: "ngpcraft/fighters",
  initialState,
  reducers: {
    addFighter: (state, action: PayloadAction<LoadedFighter>) => {
      if (!state.fighters.some((f) => f.path === action.payload.path)) {
        state.fighters.push(action.payload);
        state.fighters.sort((a, b) => a.path.localeCompare(b.path));
      }
    },
    removeFighter: (state, action: PayloadAction<{ path: string }>) => {
      state.fighters = state.fighters.filter(
        (f) => f.path !== action.payload.path,
      );
    },
    setFighterValue: (
      state,
      action: PayloadAction<{
        path: string;
        at: FighterValuePath;
        value: unknown;
      }>,
    ) => {
      const fighter = state.fighters.find(
        (f) => f.path === action.payload.path,
      );
      if (fighter) {
        setIn(fighter.data, action.payload.at, action.payload.value);
      }
    },
  },
  extraReducers: (builder) =>
    builder.addCase(projectActions.loadProject.fulfilled, (state, action) => {
      state.fighters = action.payload.ngpcraftFighters?.fighters ?? [];
    }),
});

export const fightersActions = fightersSlice.actions;
export default fightersSlice.reducer;

// Undone apart from the project, as the tracker: one step a change, a drag
// being one change (300 ms without change ends it). The project loads once a
// window: loading is not a step, and a step starts from the latest state
// (syncFilter).
const UNDO_THROTTLE = 300;
let lastUndoStateTime = 0;

export const undoableFighters = undoable(fightersSlice.reducer, {
  limit: 50,
  syncFilter: true,
  filter: (action, currentState, previousHistory) => {
    if (
      currentState === previousHistory.present ||
      !action.type.startsWith("ngpcraft/fighters/")
    ) {
      return false;
    }
    const store = Date.now() > lastUndoStateTime + UNDO_THROTTLE;
    lastUndoStateTime = Date.now();
    return store;
  },
  undoType: FIGHTERS_UNDO,
  redoType: FIGHTERS_REDO,
});

// ---- the view ----

export type FighterTab =
  | "fighter"
  | "animation"
  | "moves"
  | "commands"
  | "scripts"
  | "shots"
  | "ai";

export interface FightersViewState {
  // The files as on disk: a fighter whose data is still this object is not written.
  saved: Record<string, FighterData>;
  unread: UnreadFighter[];
  pictures: string[];
  selected: string;
  animation: number;
  step: number;
  tab: FighterTab;
}

export const initialView: FightersViewState = {
  saved: {},
  unread: [],
  pictures: [],
  selected: "",
  animation: 0,
  step: 0,
  tab: "fighter",
};

const fightersViewSlice = createSlice({
  name: "fightersView",
  initialState: initialView,
  reducers: {
    select: (state, action: PayloadAction<string>) => {
      state.selected = action.payload;
      state.step = 0;
    },
    selectAnimation: (state, action: PayloadAction<number>) => {
      state.animation = action.payload;
      state.step = 0;
    },
    selectStep: (state, action: PayloadAction<number>) => {
      state.step = action.payload;
    },
    setTab: (state, action: PayloadAction<FighterTab>) => {
      state.tab = action.payload;
    },
  },
  extraReducers: (builder) =>
    builder
      .addCase(markFightersSaved, (state, action) => {
        state.saved = Object.fromEntries(
          action.payload.map(({ path, data }) => [path, data]),
        );
      })
      .addCase(projectActions.loadProject.fulfilled, (state, action) => {
        const folder = action.payload.ngpcraftFighters;
        state.saved = Object.fromEntries(
          (folder?.fighters ?? []).map(({ path, data }) => [path, data]),
        );
        state.unread = folder?.unread ?? [];
        state.pictures = folder?.pictures ?? [];
        state.selected = folder?.fighters[0]?.path ?? "";
        state.animation = 0;
        state.step = 0;
      }),
});

export const fightersViewActions = fightersViewSlice.actions;
export const fightersViewReducer = fightersViewSlice.reducer;
