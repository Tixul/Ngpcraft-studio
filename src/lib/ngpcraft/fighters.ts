/*
 * NgpCraft: the fighter files of a project (fighters/*.json, format
 * ngpc-fighter/1, V3 ngpcraft/fighting.py): the list of a FIGHTING scene,
 * and the files the editor of fighters reads and writes.
 */
import Path from "path";
import {
  ensureDir,
  pathExists,
  readdir,
  readFile,
  remove,
  rename,
  writeFile,
} from "fs-extra";
import type { FighterFile } from "shared/lib/ngpcraft/fighting";
import {
  FIGHTERS_FOLDER,
  FIGHTER_FORMAT,
  FighterData,
  NgpcFightersChanges,
  NgpcFightersFolder,
  isFighterData,
} from "shared/lib/ngpcraft/fighterData";

export const NGPC_FIGHTERS_FOLDER = FIGHTERS_FOLDER;
export const NGPC_FIGHTER_FORMAT = FIGHTER_FORMAT;

/** Only fighters/<name>.json: nothing the renderer sends is written elsewhere. */
export const isFighterFilePath = (path: string) =>
  /^fighters\/[^/\\:*?"<>|]+\.json$/.test(path) && !path.includes("..");

export const readFightersFolder = async (
  projectRoot: string,
): Promise<NgpcFightersFolder> => {
  const result: NgpcFightersFolder = { fighters: [], unread: [], pictures: [] };
  const folder = Path.join(projectRoot, FIGHTERS_FOLDER);
  if (!(await pathExists(folder))) {
    return result;
  }
  for (const file of (await readdir(folder)).sort()) {
    const path = `${FIGHTERS_FOLDER}/${file}`;
    if (/\.png$/i.test(file)) {
      result.pictures.push(path);
    }
    if (!file.endsWith(".json")) {
      continue;
    }
    try {
      const data = JSON.parse(await readFile(Path.join(folder, file), "utf8"));
      if (isFighterData(data)) {
        result.fighters.push({ path, data });
      } else {
        result.unread.push({ path, error: `format ≠ ${FIGHTER_FORMAT}` });
      }
    } catch (e) {
      result.unread.push({ path, error: String((e as Error).message ?? e) });
    }
  }
  return result;
};

export const listFighters = async (
  projectRoot: string,
): Promise<FighterFile[]> =>
  (await readFightersFolder(projectRoot)).fighters.map(({ path, data }) => ({
    path,
    name: String(data.name || Path.basename(path, ".json")),
  }));

/** Writes the changed fighters (whole file at once) and deletes the removed ones. */
export const writeFightersChanges = async (
  projectRoot: string,
  changes: NgpcFightersChanges,
) => {
  for (const path of [
    ...changes.write.map((change) => change.path),
    ...changes.remove,
  ]) {
    if (!isFighterFilePath(path)) {
      throw new Error(`Not a fighter file: ${path}`);
    }
  }
  if (changes.write.length > 0) {
    await ensureDir(Path.join(projectRoot, FIGHTERS_FOLDER));
  }
  for (const { path, text } of changes.write) {
    const target = Path.join(projectRoot, path);
    const temporary = `${target}.tmp`;
    await writeFile(temporary, text, "utf8");
    await rename(temporary, target);
  }
  for (const path of changes.remove) {
    if (changes.write.some((change) => change.path === path)) {
      continue;
    }
    await remove(Path.join(projectRoot, path));
  }
};

/** The fighter a new one starts from: the demonstration's, without its pictures. */
export const readFighterTemplate = async (
  templatesRoot: string,
): Promise<FighterData> => {
  const data = JSON.parse(
    await readFile(
      Path.join(templatesRoot, "ngpc_fight", FIGHTERS_FOLDER, "kai.json"),
      "utf8",
    ),
  );
  if (!isFighterData(data)) {
    throw new Error("The template fighter is not a fighter");
  }
  delete data.sprite;
  delete data.effects;
  delete data.portrait;
  return data;
};
