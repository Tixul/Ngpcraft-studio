/*
 * NgpCraft: the fighter files of a project (fighters/*.json, format
 * ngpc-fighter/1, V3 ngpcraft/fighting.py), for the list of a FIGHTING scene.
 */
import Path from "path";
import { pathExists, readdir, readFile } from "fs-extra";
import type { FighterFile } from "shared/lib/ngpcraft/fighting";

export const NGPC_FIGHTERS_FOLDER = "fighters";
export const NGPC_FIGHTER_FORMAT = "ngpc-fighter/1";

export const listFighters = async (
  projectRoot: string,
): Promise<FighterFile[]> => {
  const folder = Path.join(projectRoot, NGPC_FIGHTERS_FOLDER);
  if (!(await pathExists(folder))) {
    return [];
  }
  const found: FighterFile[] = [];
  for (const file of (await readdir(folder)).sort()) {
    if (!file.endsWith(".json")) {
      continue;
    }
    try {
      const data = JSON.parse(await readFile(Path.join(folder, file), "utf8"));
      if (data?.format === NGPC_FIGHTER_FORMAT) {
        found.push({
          path: `${NGPC_FIGHTERS_FOLDER}/${file}`,
          name: String(data.name || file.replace(/\.json$/, "")),
        });
      }
    } catch {
      // Not a fighter file: the build names the problem when it is used.
    }
  }
  return found;
};
