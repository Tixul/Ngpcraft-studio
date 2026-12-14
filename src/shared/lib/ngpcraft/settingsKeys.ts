/*
 * NgpCraft: application settings (electron-settings keys) for the tools a
 * ROM build needs. Shared by Preferences (renderer) and lib/ngpcraft/v3Paths
 * (main process). An empty or missing value means "use the default".
 */
export const NGPCRAFT_SETTINGS = {
  v3Path: "ngpcraftV3Path",
  pythonPath: "ngpcraftPythonPath",
  toolchainPath: "ngpcraftToolchainPath",
  winePath: "ngpcraftWinePath",
  // Which toolchain builds the ROM: "ngpcraft" (included, the default) or
  // "toshiba" (the official cc900, at toolchainPath).
  toolchainKind: "ngpcraftToolchainKind",
} as const;

export type NgpcToolchainKind = "ngpcraft" | "toshiba";

export const NGPC_TOOLCHAIN_KINDS: NgpcToolchainKind[] = ["ngpcraft", "toshiba"];

export const isNgpcToolchainKind = (
  value: unknown,
): value is NgpcToolchainKind =>
  value === "ngpcraft" || value === "toshiba";
