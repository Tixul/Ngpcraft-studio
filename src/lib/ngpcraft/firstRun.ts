/*
 * NgpCraft: at the first start, ask once which toolchain builds the ROMs.
 * The NgpCraft toolchain is bundled and used by default; the user may point
 * to the official Toshiba toolchain instead (not distributed). The answer is
 * remembered (toolchainKind); Preferences > NgpCraft changes it at any time.
 *
 * Asked again once to installs made before the choice existed: a Toshiba
 * toolchain already set, or found at the default place, is then proposed
 * first, so an existing setup keeps building the same ROMs.
 */
import Path from "path";
import { BrowserWindow, dialog, MessageBoxOptions } from "electron";
import { readdir } from "fs-extra";
import settings from "electron-settings";
import l10n from "shared/lib/lang/l10n";
import {
  NGPCRAFT_SETTINGS,
  isNgpcToolchainKind,
} from "shared/lib/ngpcraft/settingsKeys";
import { getToolchainPath } from "lib/ngpcraft/v3Paths";

// Entry of `folder` named `name`, ignoring case like the V3 (ngpcraft/
// toolchain.py _entry): Linux and macOS file systems are case sensitive.
const entry = async (
  folder: string,
  name: string,
): Promise<string | undefined> => {
  try {
    const found = (await readdir(folder)).find(
      (item) => item.toLowerCase() === name.toLowerCase(),
    );
    return found ? Path.join(folder, found) : undefined;
  } catch (e) {
    return undefined;
  }
};

// cc900 in the folder itself or in its BIN folder (V3 locate).
export const hasToshibaCompiler = async (folder: string) => {
  if (!folder) {
    return false;
  }
  if (await entry(folder, "cc900.exe")) {
    return true;
  }
  const bin = await entry(folder, "BIN");
  return Boolean(bin && (await entry(bin, "cc900.exe")));
};

const showBox = async (
  parent: BrowserWindow | null,
  options: MessageBoxOptions,
) =>
  parent
    ? dialog.showMessageBox(parent, options)
    : dialog.showMessageBox(options);

const pickFolder = async (
  parent: BrowserWindow | null,
): Promise<string | undefined> => {
  const options = { properties: ["openDirectory" as const] };
  const picked = parent
    ? await dialog.showOpenDialog(parent, options)
    : await dialog.showOpenDialog(options);
  return !picked.canceled && picked.filePaths[0]
    ? picked.filePaths[0]
    : undefined;
};

export const askToolchainOnFirstRun = async (
  parent: BrowserWindow | null,
): Promise<void> => {
  if (isNgpcToolchainKind(settings.get(NGPCRAFT_SETTINGS.toolchainKind))) {
    return;
  }
  const current = getToolchainPath();
  const found = await hasToshibaCompiler(current);
  const { response } = await showBox(parent, {
    type: "question",
    buttons: [
      l10n("DIALOG_NGPC_TOOLCHAIN_USE_NGPCRAFT"),
      found
        ? l10n("DIALOG_NGPC_TOOLCHAIN_USE_FOUND", { folder: current })
        : l10n("DIALOG_NGPC_TOOLCHAIN_CHOOSE"),
    ],
    defaultId: found ? 1 : 0,
    cancelId: 0,
    title: l10n("DIALOG_NGPC_TOOLCHAIN_TITLE"),
    message: l10n("DIALOG_NGPC_TOOLCHAIN_MESSAGE"),
    detail: l10n("DIALOG_NGPC_TOOLCHAIN_DETAIL"),
  });
  if (response !== 1) {
    settings.set(NGPCRAFT_SETTINGS.toolchainKind, "ngpcraft");
    return;
  }
  if (found) {
    settings.set(NGPCRAFT_SETTINGS.toolchainKind, "toshiba");
    return;
  }
  const folder = await pickFolder(parent);
  if (folder && (await hasToshibaCompiler(folder))) {
    settings.set(NGPCRAFT_SETTINGS.toolchainPath, folder);
    settings.set(NGPCRAFT_SETTINGS.toolchainKind, "toshiba");
    return;
  }
  // No folder, or no cc900 in it: the NgpCraft toolchain builds, and the
  // user is told where to change it.
  settings.set(NGPCRAFT_SETTINGS.toolchainKind, "ngpcraft");
  await showBox(parent, {
    type: "info",
    buttons: ["OK"],
    title: l10n("DIALOG_NGPC_TOOLCHAIN_TITLE"),
    message: folder
      ? l10n("DIALOG_NGPC_TOOLCHAIN_NO_CC900", { folder })
      : l10n("DIALOG_NGPC_TOOLCHAIN_KEEP_NGPCRAFT"),
    detail: l10n("DIALOG_NGPC_TOOLCHAIN_CHANGE_LATER"),
  });
};
